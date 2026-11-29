#include "robot_protocol.h"
#include <string.h>

size_t robot_frame_encode(uint8_t type, uint16_t sequence, const uint8_t *payload, size_t length, uint8_t *out)
{
    if (length > ROBOT_CONFIG_BYTES) return 0;
    out[0] = 0xa5; out[1] = 0x5a; out[2] = 1; out[3] = type;
    robot_put_u16(out + 4, sequence); out[6] = (uint8_t)length;
    if (length) memcpy(out + 7, payload, length);
    robot_put_u16(out + 7 + length, robot_crc16(out + 2, length + 5));
    return length + 9;
}
bool robot_parser_push(RobotParser *p, uint8_t byte, uint32_t now, RobotCommand *out)
{
    if (p->used && now - p->last_byte_tick > 100u) p->used = 0;
    p->last_byte_tick = now;
    if (p->used == ROBOT_FRAME_MAX) { memmove(p->bytes, p->bytes + 1, --p->used); }
    p->bytes[p->used++] = byte;
    while (p->used >= 2) {
        if (p->bytes[0] != 0xa5 || p->bytes[1] != 0x5a) {
            memmove(p->bytes, p->bytes + 1, --p->used);
            continue;
        }
        if (p->used < 7) return false;
        size_t length = p->bytes[6];
        if (p->bytes[2] != 1 || length > ROBOT_CONFIG_BYTES) {
            memmove(p->bytes, p->bytes + 1, --p->used);
            continue;
        }
        if (p->used < length + 9) return false;
        if (robot_get_u16(p->bytes + 7 + length) != robot_crc16(p->bytes + 2, length + 5)) {
            memmove(p->bytes, p->bytes + 1, --p->used);
            continue;
        }
        out->type = p->bytes[3]; out->sequence = robot_get_u16(p->bytes + 4); out->length = (uint8_t)length;
        if (length) memcpy(out->payload, p->bytes + 7, length);
        p->used -= length + 9;
        memmove(p->bytes, p->bytes + length + 9, p->used);
        return true;
    }
    return false;
}
