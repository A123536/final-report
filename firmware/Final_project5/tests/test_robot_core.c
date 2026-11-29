#include "robot_core.h"
#include "robot_protocol.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static RobotInput healthy(uint32_t now)
{
    RobotInput in = {0};
    in.adc_valid = true; in.adc_tick = now;
    in.joint_valid = true; in.joint_tick = now; in.raw_angle_deg = 116;
    in.encoder_bits[0] = 32; in.encoder_bits[1] = 16;
    in.current_valid_mask = 3;
    return in;
}
static RobotCommand command(uint8_t type, uint16_t sequence)
{
    RobotCommand out = {0}; out.type = type; out.sequence = sequence; return out;
}
static RobotCommand synthetic_config(uint16_t sequence)
{
    RobotCommand c = command(ROBOT_CMD_CONFIG, sequence);
    c.length = 64;
    for (unsigned i = 0; i < 2; ++i) {
        robot_put_u32(c.payload + i * 4, 1000);
        robot_put_u32(c.payload + 8 + i * 4, 1);
        robot_put_u32(c.payload + 16 + i * 4, 1);
        robot_put_float(c.payload + 24 + i * 4, 0);
        robot_put_float(c.payload + 32 + i * 4, .001f);
    }
    robot_put_float(c.payload + 40, 1);
    robot_put_float(c.payload + 44, 2);
    robot_put_float(c.payload + 48, 4);
    robot_put_float(c.payload + 52, 0);
    robot_put_u32(c.payload + 56, 1);
    robot_put_u32(c.payload + 60, 63);
    return c;
}
static void armed(RobotCore *core, RobotInput *in, uint32_t now)
{
    robot_core_init(core, now);
    *in = healthy(now);
    RobotCommand config = synthetic_config(1), arm = command(ROBOT_CMD_ARM, 2);
    assert(robot_core_command(core, &config, in, now) == ROBOT_OK);
    assert(robot_core_command(core, &arm, in, now) == ROBOT_OK);
    assert(core->state == ROBOT_ARMED);
}
static void step_fresh(RobotCore *core, RobotInput *in, uint32_t now)
{
    in->adc_tick = now; in->joint_tick = now;
    robot_core_step(core, in, now);
}
int main(void)
{
    RobotCore core; RobotInput in = healthy(0);
    robot_core_init(&core, 0);
    RobotCommand arm = command(ROBOT_CMD_ARM, 1);
    assert(robot_core_command(&core, &arm, &in, 0) == ROBOT_NOT_READY);
    assert(core.state == ROBOT_DISARMED && core.duty[0] == 0);

    RobotCommand config = synthetic_config(2);
    robot_put_u32(config.payload + 60, 0);
    assert(robot_core_command(&core, &config, &in, 0) == ROBOT_BAD_DATA);
    assert(!core.configured);
    config = synthetic_config(3); robot_put_float(config.payload + 32, NAN);
    assert(robot_core_command(&core, &config, &in, 0) == ROBOT_BAD_DATA);
    config = synthetic_config(4); robot_put_u32(config.payload, 0);
    assert(robot_core_command(&core, &config, &in, 0) == ROBOT_BAD_DATA);

    armed(&core, &in, 0);
    RobotCommand speed = command(ROBOT_CMD_SPEED, 3); speed.length = 8;
    robot_put_float(speed.payload, .05f); robot_put_float(speed.payload + 4, .05f);
    assert(robot_core_command(&core, &speed, &in, 0) == ROBOT_OK);
    for (uint32_t now = 5; now <= 100; now += 5) step_fresh(&core, &in, now);
    assert(core.state == ROBOT_RUNNING && core.reference[0] <= .00201f);
    assert(fabsf(core.duty[0]) <= ROBOT_MAX_DUTY);
    assert(robot_core_command(&core, &speed, &in, 200) == ROBOT_BAD_SEQUENCE);
    step_fresh(&core, &in, 501);
    assert(core.state == ROBOT_FAULT && core.duty[0] == 0);

    armed(&core, &in, 0);
    for (uint32_t now = 5; now <= 505; now += 5) {
        RobotCommand status = command(ROBOT_CMD_STATUS, 0);
        assert(robot_core_command(&core, &status, &in, now) == ROBOT_OK);
        step_fresh(&core, &in, now);
    }
    assert(core.faults & ROBOT_FAULT_COMMAND_TIMEOUT);

    armed(&core, &in, 0);
    in.joint_valid = false; robot_core_step(&core, &in, 5);
    assert(core.faults & ROBOT_FAULT_JOINT);
    armed(&core, &in, 0);
    in.adc_valid = false; robot_core_step(&core, &in, 5);
    assert(core.faults & ROBOT_FAULT_ADC);
    armed(&core, &in, 0);
    in.raw_angle_deg = 130; robot_core_step(&core, &in, 5);
    assert(core.faults & ROBOT_FAULT_JOINT);
    armed(&core, &in, 0);
    in.external_faults = ROBOT_FAULT_DRIVER; robot_core_step(&core, &in, 5);
    assert(core.state == ROBOT_FAULT && core.faults & ROBOT_FAULT_DRIVER);
    RobotCommand clear = command(ROBOT_CMD_CLEAR, 3);
    in.adc_tick = in.joint_tick = 5;
    assert(robot_core_command(&core, &clear, &in, 5) == ROBOT_OK);
    assert(core.state == ROBOT_DISARMED);

    armed(&core, &in, 0);
    in.adc_peak[0] = 2000; robot_core_step(&core, &in, 5);
    assert(core.faults & ROBOT_FAULT_CURRENT);
    armed(&core, &in, 0);
    in.adc_peak[0] = 1100;
    for (uint32_t now = 5; now <= 15; now += 5) step_fresh(&core, &in, now);
    assert(core.faults & ROBOT_FAULT_CURRENT);

    armed(&core, &in, 0);
    robot_put_float(speed.payload, NAN);
    assert(robot_core_command(&core, &speed, &in, 0) == ROBOT_BAD_DATA);
    assert(core.state == ROBOT_FAULT && core.duty[0] == 0);
    RobotCommand stop = command(ROBOT_CMD_DISARM, 0);
    assert(robot_core_command(&core, &stop, &in, 0) == ROBOT_OK);
    assert(core.duty[0] == 0 && core.duty[1] == 0);

    armed(&core, &in, UINT32_MAX - 20u);
    step_fresh(&core, &in, 5);
    assert(core.state == ROBOT_ARMED);
    core.accepted_sequence = UINT16_MAX;
    RobotCommand heartbeat = command(ROBOT_CMD_HEARTBEAT, 0);
    assert(robot_core_command(&core, &heartbeat, &in, 5) == ROBOT_OK);
    assert(robot_encoder_delta(2, 65534, 16) == 4);
    assert(robot_encoder_delta(65534, 2, 16) == -4);
    assert(robot_encoder_delta(2, UINT32_MAX - 1, 32) == 4);
    assert(robot_encoder_delta(UINT32_MAX - 1, 2, 32) == -4);

    assert(robot_crc16((const uint8_t *)"123456789", 9) == 0x29b1);
    uint8_t frame[ROBOT_FRAME_MAX]; RobotParser parser = {0}; RobotCommand decoded;
    config = synthetic_config(65535);
    size_t length = robot_frame_encode(config.type, config.sequence, config.payload, 64, frame);
    bool received = false;
    for (size_t i = 0; i < length; ++i) received = robot_parser_push(&parser, frame[i], 1, &decoded);
    assert(received && decoded.sequence == 65535 && decoded.length == 64);
    assert(memcmp(decoded.payload, config.payload, 64) == 0);
    frame[length - 1] ^= 1;
    for (size_t i = 0; i < length; ++i) assert(!robot_parser_push(&parser, frame[i], 2, &decoded));
    length = robot_frame_encode(ROBOT_CMD_DISARM, 8, NULL, 0, frame);
    for (size_t i = 0; i < length; ++i) received = robot_parser_push(&parser, frame[i], 200, &decoded);
    assert(received && decoded.type == ROBOT_CMD_DISARM);
    uint32_t random = 123;
    for (unsigned i = 0; i < 50000; ++i) {
        random = 1664525u * random + 1013904223u;
        (void)robot_parser_push(&parser, (uint8_t)(random >> 24), i, &decoded);
        assert(parser.used < ROBOT_FRAME_MAX);
    }
    puts("PASS startup/configuration, arming, slew/duty, replay, timeout, sensor faults, current limits, recovery, NaN, tick/encoder wrap and framed protocol corruption/resynchronization");
    return 0;
}
