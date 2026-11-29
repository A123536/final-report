#include "robot_core.h"
#include <math.h>
#include <string.h>

_Static_assert(sizeof(float) == 4, "Protocol requires IEEE-754 binary32");

uint16_t robot_get_u16(const uint8_t *b) { return (uint16_t)(b[0] | (uint16_t)b[1] << 8); }
uint32_t robot_get_u32(const uint8_t *b)
{
    return (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24;
}
float robot_get_float(const uint8_t *b)
{
    uint32_t bits = robot_get_u32(b);
    float value;
    memcpy(&value, &bits, sizeof(value));
    return value;
}
void robot_put_u16(uint8_t *b, uint16_t v) { b[0] = (uint8_t)v; b[1] = (uint8_t)(v >> 8); }
void robot_put_u32(uint8_t *b, uint32_t v)
{
    for (unsigned i = 0; i < 4; ++i) b[i] = (uint8_t)(v >> (8 * i));
}
void robot_put_float(uint8_t *b, float value)
{
    uint32_t bits;
    memcpy(&bits, &value, sizeof(bits));
    robot_put_u32(b, bits);
}
uint16_t robot_crc16(const uint8_t *b, size_t length)
{
    uint16_t crc = 0xffffu;
    for (size_t i = 0; i < length; ++i) {
        crc ^= (uint16_t)b[i] << 8;
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (uint16_t)((crc & 0x8000u) ? ((uint32_t)crc << 1) ^ 0x1021u : (uint32_t)crc << 1);
    }
    return crc;
}
static bool sign_valid(int32_t sign) { return sign == -1 || sign == 1; }
bool robot_config_valid(const RobotConfig *c)
{
    if ((c->verified_checks & ROBOT_REQUIRED_CHECKS) != ROBOT_REQUIRED_CHECKS) return false;
    for (unsigned i = 0; i < 2; ++i) {
        if (c->counts_per_wheel_rev[i] == 0 || c->counts_per_wheel_rev[i] > 10000000u ||
            !sign_valid(c->encoder_sign[i]) || !sign_valid(c->motor_sign[i]) ||
            !isfinite(c->current_zero[i]) || c->current_zero[i] < 0 || c->current_zero[i] > 4095 ||
            !isfinite(c->amps_per_count[i]) || c->amps_per_count[i] <= 0 || c->amps_per_count[i] > 1)
            return false;
    }
    return isfinite(c->current_limit) && c->current_limit > 0 && c->current_limit <= 2.5f &&
           isfinite(c->kp) && c->kp > 0 && c->kp <= 100 &&
           isfinite(c->ki) && c->ki >= 0 && c->ki <= 1000 &&
           isfinite(c->joint_offset_deg) && fabsf(c->joint_offset_deg) <= 720 &&
           sign_valid(c->joint_sign);
}
bool robot_config_decode(RobotConfig *c, const uint8_t *b, size_t length)
{
    if (length != ROBOT_CONFIG_BYTES) return false;
    memset(c, 0, sizeof(*c));
    for (unsigned i = 0; i < 2; ++i) {
        c->counts_per_wheel_rev[i] = robot_get_u32(b + 4 * i);
        c->encoder_sign[i] = (int32_t)robot_get_u32(b + 8 + 4 * i);
        c->motor_sign[i] = (int32_t)robot_get_u32(b + 16 + 4 * i);
        c->current_zero[i] = robot_get_float(b + 24 + 4 * i);
        c->amps_per_count[i] = robot_get_float(b + 32 + 4 * i);
    }
    c->current_limit = robot_get_float(b + 40);
    c->kp = robot_get_float(b + 44);
    c->ki = robot_get_float(b + 48);
    c->joint_offset_deg = robot_get_float(b + 52);
    c->joint_sign = (int32_t)robot_get_u32(b + 56);
    c->verified_checks = robot_get_u32(b + 60);
    return robot_config_valid(c);
}
static float clamp(float value, float low, float high)
{
    if (value < low) return low;
    if (value > high) return high;
    return value;
}
static void stop(RobotCore *c)
{
    memset(c->target, 0, sizeof(c->target));
    memset(c->reference, 0, sizeof(c->reference));
    memset(c->integral, 0, sizeof(c->integral));
    memset(c->duty, 0, sizeof(c->duty));
    memset(c->stall_ms, 0, sizeof(c->stall_ms));
    memset(c->missing_current_ms, 0, sizeof(c->missing_current_ms));
    memset(c->overcurrent_count, 0, sizeof(c->overcurrent_count));
}
void robot_core_init(RobotCore *c, uint32_t now)
{
    memset(c, 0, sizeof(*c));
    c->state = ROBOT_DISARMED;
    c->last_step_tick = now;
    c->last_command_tick = now;
}
void robot_core_trip(RobotCore *c, uint32_t faults)
{
    c->faults |= faults;
    c->state = ROBOT_FAULT;
    stop(c);
}
int32_t robot_encoder_delta(uint32_t current, uint32_t previous, unsigned bits)
{
    if (bits == 16) return (int16_t)(uint16_t)(current - previous);
    return (int32_t)(current - previous);
}
static float joint_angle(const RobotConfig *c, float raw)
{
    float beta = fmodf(c->joint_sign * raw + c->joint_offset_deg, 360.0f);
    return beta < 0 ? beta + 360.0f : beta;
}
static uint32_t input_faults(const RobotCore *c, const RobotInput *in, uint32_t now)
{
    uint32_t faults = in->external_faults;
    if (!in->adc_valid || now - in->adc_tick > 50u) faults |= ROBOT_FAULT_ADC;
    float beta = joint_angle(&c->config, in->raw_angle_deg);
    if (!in->joint_valid || now - in->joint_tick > 100u || !isfinite(beta) || beta < 105 || beta > 126)
        faults |= ROBOT_FAULT_JOINT;
    return faults;
}
static bool known_length(const RobotCommand *m)
{
    if (m->type == ROBOT_CMD_CONFIG) return m->length == ROBOT_CONFIG_BYTES;
    if (m->type == ROBOT_CMD_SPEED) return m->length == 8;
    return m->type >= ROBOT_CMD_HEARTBEAT && m->type <= ROBOT_CMD_STATUS && m->length == 0;
}
RobotResult robot_core_command(RobotCore *c, const RobotCommand *m, const RobotInput *in, uint32_t now)
{
    c->processed_sequence = m->sequence;
    if (m->type == ROBOT_CMD_DISARM) {
        stop(c);
        c->state = c->faults ? ROBOT_FAULT : ROBOT_DISARMED;
        return c->command_result = ROBOT_OK;
    }
    if (!known_length(m)) {
        if (c->state == ROBOT_ARMED || c->state == ROBOT_RUNNING) robot_core_trip(c, ROBOT_FAULT_COMMAND);
        return c->command_result = ROBOT_BAD_DATA;
    }
    if (m->type == ROBOT_CMD_STATUS) return c->command_result = ROBOT_OK;
    if (c->sequence_valid && (int16_t)(uint16_t)(m->sequence - c->accepted_sequence) <= 0)
        return c->command_result = ROBOT_BAD_SEQUENCE;
    c->sequence_valid = true;
    c->accepted_sequence = m->sequence;
    c->last_command_tick = now;
    switch (m->type) {
    case ROBOT_CMD_CONFIG: {
        RobotConfig candidate;
        stop(c);
        c->state = c->faults ? ROBOT_FAULT : ROBOT_DISARMED;
        c->configured = false;
        c->encoder_initialized = false;
        memset(c->speed, 0, sizeof(c->speed));
        if (!robot_config_decode(&candidate, m->payload, m->length))
            return c->command_result = ROBOT_BAD_DATA;
        c->config = candidate;
        c->configured = true;
        break;
    }
    case ROBOT_CMD_ARM:
        if (!c->configured || c->faults || input_faults(c, in, now))
            return c->command_result = ROBOT_NOT_READY;
        stop(c);
        c->state = ROBOT_ARMED;
        break;
    case ROBOT_CMD_SPEED: {
        float first = robot_get_float(m->payload), second = robot_get_float(m->payload + 4);
        if (!isfinite(first) || !isfinite(second) || fabsf(first) > ROBOT_MAX_SPEED_MPS || fabsf(second) > ROBOT_MAX_SPEED_MPS) {
            robot_core_trip(c, ROBOT_FAULT_COMMAND);
            return c->command_result = ROBOT_BAD_DATA;
        }
        if (c->state != ROBOT_ARMED && c->state != ROBOT_RUNNING)
            return c->command_result = ROBOT_NOT_ARMED;
        c->target[0] = first;
        c->target[1] = second;
        c->state = (first != 0 || second != 0) ? ROBOT_RUNNING : ROBOT_ARMED;
        break;
    }
    case ROBOT_CMD_CLEAR:
    {
        stop(c);
        c->state = ROBOT_FAULT;
        RobotInput recovery = *in;
        recovery.external_faults = 0;
        if (!c->configured || input_faults(c, &recovery, now)) return c->command_result = ROBOT_NOT_READY;
        c->faults = 0;
        memset(c->overcurrent_count, 0, sizeof(c->overcurrent_count));
        c->state = ROBOT_DISARMED;
        break;
    }
    case ROBOT_CMD_HEARTBEAT:
        break;
    default:
        return c->command_result = ROBOT_UNKNOWN_COMMAND;
    }
    return c->command_result = ROBOT_OK;
}
void robot_core_step(RobotCore *c, const RobotInput *in, uint32_t now)
{
    uint32_t elapsed = now - c->last_step_tick;
    if (elapsed == 0) return;
    c->last_step_tick = now;
    bool active = c->state == ROBOT_ARMED || c->state == ROBOT_RUNNING;
    if (in->external_faults) robot_core_trip(c, in->external_faults);
    if (active && (elapsed > 50u || now - c->last_command_tick > ROBOT_COMMAND_TIMEOUT_MS))
        robot_core_trip(c, elapsed > 50u ? ROBOT_FAULT_TASK : ROBOT_FAULT_COMMAND_TIMEOUT);
    if (active && c->configured) {
        uint32_t faults = input_faults(c, in, now);
        if (faults) robot_core_trip(c, faults);
    }
    float dt = elapsed * .001f;
    c->joint_angle_deg = c->configured ? joint_angle(&c->config, in->raw_angle_deg) : in->raw_angle_deg;
    for (unsigned i = 0; i < 2; ++i) {
        if (c->encoder_initialized && c->configured) {
            int32_t delta = robot_encoder_delta(in->encoder[i], c->previous_encoder[i], in->encoder_bits[i]);
            float speed = delta * .1884955592f / c->config.counts_per_wheel_rev[i] / dt * c->config.encoder_sign[i];
            if (active && fabsf(speed) > .5f) robot_core_trip(c, ROBOT_FAULT_ENCODER);
            c->speed[i] += dt / (.02f + dt) * (speed - c->speed[i]);
        }
        c->previous_encoder[i] = in->encoder[i];
        if (c->configured && (in->current_valid_mask & (1u << i))) {
            c->current[i] = fmaxf(0, ((float)in->adc_peak[i] - c->config.current_zero[i]) * c->config.amps_per_count[i]);
            if (active && c->current[i] > c->config.current_limit) {
                if (c->overcurrent_count[i] < 3) c->overcurrent_count[i]++;
                if (c->current[i] > 1.5f * c->config.current_limit || c->overcurrent_count[i] >= 3)
                    robot_core_trip(c, ROBOT_FAULT_CURRENT);
            } else c->overcurrent_count[i] = 0;
        } else c->current[i] = NAN;
        if (active && fabsf(c->duty[i]) >= .10f && !(in->current_valid_mask & (1u << i))) {
            c->missing_current_ms[i] += (uint16_t)(elapsed > 50u ? 50u : elapsed);
            if (c->missing_current_ms[i] >= 100u) robot_core_trip(c, ROBOT_FAULT_ADC);
        } else c->missing_current_ms[i] = 0;
        if (active && fabsf(c->reference[i]) >= .015f && fabsf(c->duty[i]) >= .15f && fabsf(c->speed[i]) < .002f) {
            c->stall_ms[i] += (uint16_t)(elapsed > 50u ? 50u : elapsed);
            if (c->stall_ms[i] >= 500u) robot_core_trip(c, ROBOT_FAULT_ENCODER);
        } else c->stall_ms[i] = 0;
    }
    c->encoder_initialized = true;
    if (c->state != ROBOT_ARMED && c->state != ROBOT_RUNNING) { stop(c); return; }
    for (unsigned i = 0; i < 2; ++i) {
        c->reference[i] += clamp(c->target[i] - c->reference[i], -.02f * dt, .02f * dt);
        float error = c->reference[i] - c->speed[i];
        float tentative = c->integral[i] + c->config.ki * error * dt;
        float unclipped = c->config.kp * error + tentative;
        float output = clamp(unclipped, -ROBOT_MAX_DUTY, ROBOT_MAX_DUTY);
        if (output == unclipped || (unclipped > output && error < 0) || (unclipped < output && error > 0))
            c->integral[i] = tentative;
        c->duty[i] = fabsf(c->target[i]) < .0001f ? 0 : output;
        if (c->duty[i] == 0) c->integral[i] = 0;
    }
}
