#include "robot_app.h"
#include "robot_protocol.h"
#include "main.h"
#include "adc.h"
#include "tim.h"
#include "spi.h"
#include "usart.h"
#include "iwdg.h"
#include "cmsis_os2.h"
#include <math.h>
#include <string.h>

#define ADC_SCANS 32u
#define ADC_CHANNELS 4u
#define UART_RX_BYTES 256u
#define MINIMUM_DUTY .08f

static RobotCore core;
static volatile RobotCore published;
static volatile RobotInput sensed;
static volatile RobotInput published_input;
static osMessageQueueId_t commands;
static _Alignas(4) volatile uint16_t adc_dma[ADC_SCANS * ADC_CHANNELS];
static volatile uint8_t uart_rx[UART_RX_BYTES];
static volatile uint32_t heartbeat[6];
static volatile uint32_t emergency_faults;
static volatile uint32_t fault_generation;
static volatile uint32_t rx_wraps;
static volatile bool ready;
static volatile bool fatal_error;
static volatile bool uart_recovery;
static volatile bool transmitting;
static volatile uint8_t sf_low[2];
static uint8_t direction[2];
static uint32_t reverse_until[2];
static bool reverse_waiting[2];
static volatile uint32_t applied_compare[2];
static uint8_t spi_status;

static uint32_t critical_enter(void)
{
    uint32_t saved = __get_PRIMASK();
    __disable_irq();
    return saved;
}
static void critical_leave(uint32_t saved) { __DMB(); __set_PRIMASK(saved); }
static void outputs_off(void)
{
    if (__HAL_RCC_GPIOB_IS_CLK_ENABLED()) HAL_GPIO_WritePin(En_GPIO_Port, En_Pin, GPIO_PIN_RESET);
    if (htim1.Instance == TIM1) {
        __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, 0);
        __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_2, 0);
    }
    applied_compare[0] = applied_compare[1] = 0;
}
void robot_app_emergency(uint32_t faults)
{
    uint32_t saved = critical_enter();
    emergency_faults |= faults;
    fault_generation++;
    outputs_off();
    critical_leave(saved);
}
void robot_app_fatal(void)
{
    fatal_error = true;
    robot_app_emergency(ROBOT_FAULT_TASK);
    __disable_irq();
    for (;;) { __NOP(); }
}
bool robot_app_create(void)
{
    if (osKernelGetTickFreq() != 1000u) return false;
    robot_core_init(&core, osKernelGetTickCount());
    published = core;
    commands = osMessageQueueNew(8, sizeof(RobotCommand), NULL);
    for (unsigned i = 0; i < 6; ++i) heartbeat[i] = osKernelGetTickCount();
    if (commands == NULL) { robot_app_emergency(ROBOT_FAULT_TASK); return false; }
    return true;
}
static void input_copy(RobotInput *out)
{
    uint32_t saved = critical_enter();
    *out = sensed;
    out->external_faults = emergency_faults;
    critical_leave(saved);
    out->encoder[0] = __HAL_TIM_GET_COUNTER(&htim2);
    out->encoder[1] = __HAL_TIM_GET_COUNTER(&htim4);
    out->encoder_bits[0] = 32; out->encoder_bits[1] = 16;
}
static bool hardware_start(void)
{
    outputs_off();
    if (HAL_ADC_Start_DMA(&hadc1, (uint32_t *)adc_dma, ADC_SCANS * ADC_CHANNELS) != HAL_OK ||
        HAL_TIM_Encoder_Start(&htim2, TIM_CHANNEL_ALL) != HAL_OK ||
        HAL_TIM_Encoder_Start(&htim4, TIM_CHANNEL_ALL) != HAL_OK ||
        HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1) != HAL_OK ||
        HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_2) != HAL_OK ||
        HAL_TIM_OC_Start_IT(&htim1, TIM_CHANNEL_3) != HAL_OK ||
        HAL_UART_Receive_DMA(&huart2, (uint8_t *)uart_rx, UART_RX_BYTES) != HAL_OK)
        return false;
    HAL_NVIC_SetPriority(TIM1_CC_IRQn, 6, 0);
    HAL_NVIC_EnableIRQ(TIM1_CC_IRQn);
    return true;
}
void robot_app_state_task(void)
{
    if (!hardware_start()) { fatal_error = true; robot_app_emergency(ROBOT_FAULT_IO); }
    else ready = true;
    for (;;) {
        heartbeat[0] = osKernelGetTickCount();
        if (uart_recovery && !transmitting) {
            ready = false;
            if (HAL_UART_AbortReceive(&huart2) != HAL_OK ||
                HAL_UART_Receive_DMA(&huart2, (uint8_t *)uart_rx, UART_RX_BYTES) != HAL_OK) {
                fatal_error = true;
                robot_app_emergency(ROBOT_FAULT_IO);
            } else {
                rx_wraps = 0;
                uart_recovery = false;
                ready = true;
            }
        }
        osDelay(10);
    }
}
void robot_app_safety_task(void)
{
    uint32_t last_hal_tick = HAL_GetTick();
    uint32_t last_hal_progress = osKernelGetTickCount();
    for (;;) {
        uint32_t now = osKernelGetTickCount();
        heartbeat[1] = now;
        bool healthy = !fatal_error;
        uint32_t hal_tick = HAL_GetTick();
        if (hal_tick != last_hal_tick) { last_hal_tick = hal_tick; last_hal_progress = now; }
        if (now - last_hal_progress > 50u) healthy = false;
        for (unsigned i = 0; i < 6; ++i)
            if (now - heartbeat[i] > 100u) healthy = false;
        if (healthy) {
            if (HAL_IWDG_Refresh(&hiwdg) != HAL_OK) robot_app_emergency(ROBOT_FAULT_IO);
        } else {
            fatal_error = true; ready = false;
            robot_app_emergency(ROBOT_FAULT_TASK);
        }
        osDelay(5);
    }
}
static void spi_guard(void)
{
    /* At the configured 100 MHz, 100 NOPs plus loop overhead exceed 350 ns. */
    for (volatile unsigned i = 0; i < 100; ++i) __NOP();
}
static bool spi_frame(uint16_t tx, uint16_t *rx)
{
    HAL_GPIO_WritePin(CS_GPIO_Port, CS_Pin, GPIO_PIN_RESET);
    spi_guard();
    HAL_StatusTypeDef result = HAL_SPI_TransmitReceive(&hspi2, (uint8_t *)&tx, (uint8_t *)rx, 1, 2);
    spi_guard();
    HAL_GPIO_WritePin(CS_GPIO_Port, CS_Pin, GPIO_PIN_SET);
    spi_guard();
    return result == HAL_OK;
}
static bool even_parity(uint16_t word)
{
    word ^= word >> 8; word ^= word >> 4; word ^= word >> 2; word ^= word >> 1;
    return (word & 1u) == 0;
}
static bool sensor_read(uint16_t address, uint16_t *value)
{
    uint16_t command = 0x4000u | address, ignored = 0, reply = 0;
    if (!even_parity(command)) command |= 0x8000u;
    if (!spi_frame(command, &ignored) || !spi_frame(0, &reply)) { spi_status = 1; return false; }
    if (!even_parity(reply)) { spi_status = 2; return false; }
    if (reply & 0x4000u) { spi_status = 3; return false; }
    *value = reply & 0x3fffu;
    return true;
}
void robot_app_sensor_task(void)
{
    for (;;) {
        uint16_t angle = 0, diagnostics = 0;
        spi_status = 0;
        bool valid = sensor_read(0x3fff, &angle) && sensor_read(0x3ffd, &diagnostics);
        uint8_t status = spi_status;
        if (valid && !(diagnostics & 0x0100u)) status = 4;
        if (valid && (diagnostics & 0x0e00u)) status = 5;
        valid = valid && (diagnostics & 0x0100u) && !(diagnostics & 0x0e00u);
        if (!valid) { uint16_t error; (void)sensor_read(0x0001, &error); }
        uint32_t now = osKernelGetTickCount(), saved = critical_enter();
        sensed.joint_valid = valid;
        sensed.joint_status = (uint8_t)((diagnostics >> 4) & 0xf0u) | status;
        if (valid) { sensed.raw_angle_deg = angle * (360.0f / 16384.0f); sensed.joint_tick = now; }
        critical_leave(saved);
        heartbeat[2] = now;
        osDelay(20);
    }
}
static void direction_write(unsigned channel, bool forward)
{
    GPIO_TypeDef *first_port = channel ? IN2_1_GPIO_Port : IN1_1_GPIO_Port;
    GPIO_TypeDef *second_port = channel ? IN2_2_GPIO_Port : IN1_2_GPIO_Port;
    uint16_t first_pin = channel ? IN2_1_Pin : IN1_1_Pin;
    uint16_t second_pin = channel ? IN2_2_Pin : IN1_2_Pin;
    HAL_GPIO_WritePin(first_port, first_pin, forward ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(second_port, second_pin, forward ? GPIO_PIN_RESET : GPIO_PIN_SET);
}
static void motor_apply(const RobotCore *c, uint32_t now)
{
    uint32_t saved = critical_enter();
    if (emergency_faults || fatal_error || !ready || (c->state != ROBOT_ARMED && c->state != ROBOT_RUNNING)) {
        outputs_off(); critical_leave(saved); return;
    }
    uint32_t compare[2] = {0, 0};
    for (unsigned i = 0; i < 2; ++i) {
        float output = c->duty[i] * c->config.motor_sign[i];
        uint8_t wanted = output > 0 ? 1 : 2;
        if (direction[i] && wanted != direction[i] && fabsf(output) >= MINIMUM_DUTY) {
            reverse_until[i] = now + 20u;
            reverse_waiting[i] = true;
            direction[i] = 0;
        }
        if (reverse_waiting[i] && (int32_t)(now - reverse_until[i]) >= 0) reverse_waiting[i] = false;
        if (!reverse_waiting[i] && fabsf(output) >= MINIMUM_DUTY) {
            direction_write(i, output > 0);
            direction[i] = wanted;
            compare[i] = (uint32_t)(fabsf(output) * (htim1.Init.Period + 1u));
        }
    }
    uint32_t active_min = compare[0] ? compare[0] : compare[1];
    if (compare[1] && compare[1] < active_min) active_min = compare[1];
    __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_3, active_min ? active_min / 4u : 500u);
    __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, compare[0]);
    __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_2, compare[1]);
    applied_compare[0] = compare[0]; applied_compare[1] = compare[1];
    HAL_GPIO_WritePin(En_GPIO_Port, En_Pin, (compare[0] || compare[1]) ? GPIO_PIN_SET : GPIO_PIN_RESET);
    critical_leave(saved);
}
void robot_app_motor_task(void)
{
    for (;;) {
        RobotInput input;
        input_copy(&input);
        uint32_t now = osKernelGetTickCount();
        RobotCommand message;
        while (osMessageQueueGet(commands, &message, NULL, 0) == osOK) {
            uint32_t generation = fault_generation;
            RobotResult result = robot_core_command(&core, &message, &input, now);
            if (message.type == ROBOT_CMD_CLEAR && result == ROBOT_OK && !fatal_error && ready) {
                uint32_t saved = critical_enter();
                if (generation == fault_generation) {
                    emergency_faults = 0;
                    sf_low[0] = sf_low[1] = 0;
                }
                critical_leave(saved);
                input_copy(&input);
            }
        }
        robot_core_step(&core, &input, now);
        motor_apply(&core, now);
        uint32_t saved = critical_enter();
        published = core; published_input = input;
        critical_leave(saved);
        heartbeat[3] = now;
        osDelay(5);
    }
}
static void adc_publish(size_t offset)
{
    uint16_t peak[4] = {0, 0, 0, 0};
    for (unsigned row = 0; row < ADC_SCANS / 2; ++row)
        for (unsigned channel = 0; channel < 4; ++channel) {
            uint16_t value = adc_dma[offset + row * 4 + channel];
            if (value > peak[channel]) peak[channel] = value;
        }
    for (unsigned channel = 0; channel < 4; ++channel) sensed.adc_peak[channel] = peak[channel];
    sensed.current_valid_mask = (applied_compare[0] >= 400 ? 1u : 0u) | (applied_compare[1] >= 400 ? 2u : 0u);
    sensed.adc_valid = true;
    __DMB(); sensed.adc_tick = osKernelGetTickCount();
}
void HAL_ADC_ConvHalfCpltCallback(ADC_HandleTypeDef *adc) { if (adc->Instance == ADC1) adc_publish(0); }
void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *adc) { if (adc->Instance == ADC1) adc_publish(ADC_SCANS * 2); }
void HAL_ADC_ErrorCallback(ADC_HandleTypeDef *adc) { if (adc->Instance == ADC1) robot_app_emergency(ROBOT_FAULT_ADC); }
void HAL_UART_ErrorCallback(UART_HandleTypeDef *uart)
{
    if (uart->Instance == USART2) { uart_recovery = true; robot_app_emergency(ROBOT_FAULT_IO); }
}
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *uart) { if (uart->Instance == USART2) rx_wraps++; }
void HAL_TIM_OC_DelayElapsedCallback(TIM_HandleTypeDef *timer)
{
    if (timer->Instance != TIM1 || timer->Channel != HAL_TIM_ACTIVE_CHANNEL_3 ||
        HAL_GPIO_ReadPin(En_GPIO_Port, En_Pin) != GPIO_PIN_SET) return;
    uint32_t count = __HAL_TIM_GET_COUNTER(timer);
    for (unsigned i = 0; i < 2; ++i) {
        if (applied_compare[i] < 400 || count + 100u >= applied_compare[i]) continue;
        GPIO_PinState value = HAL_GPIO_ReadPin(i ? SF2_GPIO_Port : SF1_GPIO_Port, i ? SF2_Pin : SF1_Pin);
        if (value == GPIO_PIN_SET) sf_low[i] = 0;
        else if (++sf_low[i] >= 3) { sf_low[i] = 3; robot_app_emergency(ROBOT_FAULT_DRIVER); }
    }
}
static size_t telemetry(uint8_t *payload)
{
    RobotCore snapshot;
    RobotInput input;
    float actual_duty[2];
    uint32_t saved = critical_enter(); snapshot = published; input = published_input;
    for (unsigned i = 0; i < 2; ++i)
        actual_duty[i] = (float)applied_compare[i] / (htim1.Init.Period + 1u) *
                         (direction[i] == 1 ? 1 : -1) * snapshot.config.motor_sign[i];
    critical_leave(saved);
    uint32_t now = osKernelGetTickCount();
    bool adc_valid = input.adc_valid && now - input.adc_tick <= 50u;
    bool joint_valid = input.joint_valid && now - input.joint_tick <= 100u;
    robot_put_u32(payload, snapshot.faults);
    payload[4] = (uint8_t)snapshot.state;
    payload[5] = (adc_valid ? 1u : 0u) | (joint_valid ? 2u : 0u) |
                 (adc_valid ? input.current_valid_mask << 2 : 0u) | (snapshot.configured ? 64u : 0u);
    payload[6] = (uint8_t)snapshot.command_result; payload[7] = input.joint_status;
    robot_put_u32(payload + 8, osKernelGetTickCount());
    for (unsigned i = 0; i < 2; ++i) {
        robot_put_float(payload + 12 + 4 * i, snapshot.speed[i]);
        robot_put_float(payload + 20 + 4 * i, actual_duty[i]);
        robot_put_float(payload + 28 + 4 * i, snapshot.current[i]);
    }
    robot_put_float(payload + 36, snapshot.joint_angle_deg);
    robot_put_float(payload + 40, input.raw_angle_deg);
    for (unsigned i = 0; i < 4; ++i) robot_put_u16(payload + 44 + 2 * i, input.adc_peak[i]);
    robot_put_u32(payload + 52, snapshot.config.verified_checks);
    robot_put_u16(payload + 56, snapshot.accepted_sequence);
    robot_put_u32(payload + 58, input.encoder[0]);
    robot_put_u16(payload + 62, (uint16_t)input.encoder[1]);
    return 64;
}
void robot_app_comm_task(void)
{
    RobotParser parser = {0};
    uint32_t consumed = 0;
    bool pending = false;
    uint16_t response_sequence = 0;
    uint32_t queued_tick = 0;
    for (;;) {
        uint32_t now = osKernelGetTickCount();
        if (!ready || uart_recovery) { parser.used = 0; consumed = 0; osDelay(5); heartbeat[4] = now; continue; }
        uint32_t saved = critical_enter();
        uint32_t wraps = rx_wraps, remaining = __HAL_DMA_GET_COUNTER(huart2.hdmarx);
        if (remaining == 0 || __HAL_DMA_GET_FLAG(huart2.hdmarx, __HAL_DMA_GET_TC_FLAG_INDEX(huart2.hdmarx))) wraps++;
        uint32_t produced = wraps * UART_RX_BYTES + (remaining == 0 ? 0 : UART_RX_BYTES - remaining);
        critical_leave(saved);
        if (produced - consumed > UART_RX_BYTES) {
            consumed = produced; parser.used = 0;
            robot_app_emergency(ROBOT_FAULT_IO);
        }
        while (consumed != produced) {
            RobotCommand message;
            uint8_t byte = uart_rx[consumed % UART_RX_BYTES];
            consumed++;
            if (robot_parser_push(&parser, byte, now, &message)) {
                if (osMessageQueuePut(commands, &message, 0, 0) != osOK) robot_app_emergency(ROBOT_FAULT_IO);
                else { pending = true; response_sequence = message.sequence; queued_tick = now; }
            }
        }
        if (pending) {
            uint32_t saved = critical_enter(); uint16_t processed = published.processed_sequence; critical_leave(saved);
            if (processed == response_sequence && now - queued_tick >= 5u) {
                uint8_t body[ROBOT_CONFIG_BYTES], frame[ROBOT_FRAME_MAX];
                size_t length = telemetry(body);
                length = robot_frame_encode(0x80, response_sequence, body, length, frame);
                transmitting = true;
                HAL_GPIO_WritePin(RS485_direction_control_GPIO_Port, RS485_direction_control_Pin, GPIO_PIN_SET);
                HAL_StatusTypeDef result = HAL_UART_Transmit(&huart2, frame, (uint16_t)length, 20);
                HAL_GPIO_WritePin(RS485_direction_control_GPIO_Port, RS485_direction_control_Pin, GPIO_PIN_RESET);
                transmitting = false; pending = false;
                if (result != HAL_OK) robot_app_emergency(ROBOT_FAULT_IO);
            } else if (now - queued_tick > 50u) {
                pending = false;
                robot_app_emergency(ROBOT_FAULT_TASK);
            }
        }
        heartbeat[4] = osKernelGetTickCount();
        osDelay(2);
    }
}
void robot_app_diagnostic_task(void)
{
    for (;;) {
        heartbeat[5] = osKernelGetTickCount();
        HAL_GPIO_TogglePin(GPIOC, GPIO_PIN_13);
        osDelay(50);
    }
}
