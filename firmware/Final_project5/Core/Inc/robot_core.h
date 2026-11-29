#ifndef ROBOT_CORE_H
#define ROBOT_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define ROBOT_CONFIG_BYTES 64u
#define ROBOT_REQUIRED_CHECKS 0x3fu
#define ROBOT_MAX_SPEED_MPS 0.05f
#define ROBOT_MAX_DUTY 0.30f
#define ROBOT_COMMAND_TIMEOUT_MS 500u

typedef enum { ROBOT_DISARMED, ROBOT_ARMED, ROBOT_RUNNING, ROBOT_FAULT } RobotState;
typedef enum {
    ROBOT_CMD_HEARTBEAT = 1, ROBOT_CMD_DISARM = 2, ROBOT_CMD_ARM = 3,
    ROBOT_CMD_SPEED = 4, ROBOT_CMD_CLEAR = 5, ROBOT_CMD_CONFIG = 6,
    ROBOT_CMD_STATUS = 7
} RobotCommandType;
typedef enum {
    ROBOT_OK, ROBOT_BAD_SEQUENCE, ROBOT_BAD_DATA, ROBOT_NOT_READY,
    ROBOT_NOT_ARMED, ROBOT_UNKNOWN_COMMAND
} RobotResult;
enum {
    ROBOT_FAULT_ADC = 1u, ROBOT_FAULT_CURRENT = 2u, ROBOT_FAULT_DRIVER = 4u,
    ROBOT_FAULT_COMMAND_TIMEOUT = 8u, ROBOT_FAULT_JOINT = 16u,
    ROBOT_FAULT_ENCODER = 32u, ROBOT_FAULT_TASK = 64u,
    ROBOT_FAULT_IO = 128u, ROBOT_FAULT_COMMAND = 256u
};
typedef struct {
    uint32_t counts_per_wheel_rev[2];
    int32_t encoder_sign[2];
    int32_t motor_sign[2];
    float current_zero[2];
    float amps_per_count[2];
    float current_limit;
    float kp;
    float ki;
    float joint_offset_deg;
    int32_t joint_sign;
    uint32_t verified_checks;
} RobotConfig;
typedef struct {
    uint8_t type;
    uint16_t sequence;
    uint8_t length;
    uint8_t payload[ROBOT_CONFIG_BYTES];
} RobotCommand;
typedef struct {
    uint32_t encoder[2];
    uint8_t encoder_bits[2];
    uint16_t adc_peak[4];
    uint32_t adc_tick;
    uint32_t joint_tick;
    float raw_angle_deg;
    uint8_t current_valid_mask;
    bool adc_valid;
    bool joint_valid;
    uint8_t joint_status;
    uint32_t external_faults;
} RobotInput;
typedef struct {
    RobotState state;
    uint32_t faults;
    RobotConfig config;
    bool configured;
    bool sequence_valid;
    uint16_t accepted_sequence;
    uint16_t processed_sequence;
    RobotResult command_result;
    uint32_t last_command_tick;
    uint32_t last_step_tick;
    bool encoder_initialized;
    uint32_t previous_encoder[2];
    float speed[2];
    float target[2];
    float reference[2];
    float integral[2];
    float duty[2];
    float current[2];
    float joint_angle_deg;
    uint8_t overcurrent_count[2];
    uint16_t stall_ms[2];
    uint16_t missing_current_ms[2];
} RobotCore;

void robot_core_init(RobotCore *core, uint32_t now);
bool robot_config_decode(RobotConfig *config, const uint8_t *bytes, size_t length);
bool robot_config_valid(const RobotConfig *config);
RobotResult robot_core_command(RobotCore *core, const RobotCommand *command,
                               const RobotInput *input, uint32_t now);
void robot_core_step(RobotCore *core, const RobotInput *input, uint32_t now);
void robot_core_trip(RobotCore *core, uint32_t faults);
int32_t robot_encoder_delta(uint32_t current, uint32_t previous, unsigned bits);
uint16_t robot_crc16(const uint8_t *bytes, size_t length);
uint16_t robot_get_u16(const uint8_t *bytes);
uint32_t robot_get_u32(const uint8_t *bytes);
float robot_get_float(const uint8_t *bytes);
void robot_put_u16(uint8_t *bytes, uint16_t value);
void robot_put_u32(uint8_t *bytes, uint32_t value);
void robot_put_float(uint8_t *bytes, float value);

#endif
