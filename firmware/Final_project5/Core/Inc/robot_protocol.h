#ifndef ROBOT_PROTOCOL_H
#define ROBOT_PROTOCOL_H
#include "robot_core.h"
#define ROBOT_FRAME_MAX (ROBOT_CONFIG_BYTES + 9u)
typedef struct { uint8_t bytes[ROBOT_FRAME_MAX]; size_t used; uint32_t last_byte_tick; } RobotParser;
bool robot_parser_push(RobotParser *parser, uint8_t byte, uint32_t now, RobotCommand *command);
size_t robot_frame_encode(uint8_t type, uint16_t sequence, const uint8_t *payload, size_t length, uint8_t *output);
#endif
