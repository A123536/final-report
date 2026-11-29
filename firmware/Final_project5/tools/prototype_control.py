"""CRC-framed request/response console for the low-speed prototype."""
import argparse
import json
import math
from pathlib import Path
import struct
import time

COMMANDS = {"heartbeat": 1, "disarm": 2, "arm": 3, "speed": 4, "clear": 5, "configure": 6, "status": 7}


def crc16(data):
    crc = 0xffff
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ (0x1021 if crc & 0x8000 else 0)) & 0xffff
    return crc


def encode(command, sequence, payload=b""):
    if len(payload) > 64:
        raise ValueError("Payload exceeds 64 bytes")
    body = struct.pack("<BBHB", 1, command, sequence, len(payload)) + payload
    return b"\xa5\x5a" + body + struct.pack("<H", crc16(body))


def config_payload(path):
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    fields = [*values["counts_per_wheel_rev"], *values["encoder_sign"], *values["motor_sign"],
              *values["current_zero"], *values["amps_per_count"], values["current_limit"],
              values["kp"], values["ki"], values["joint_offset_deg"], values["joint_sign"], values["verified_checks"]]
    if any(isinstance(value, float) and not math.isfinite(value) for value in fields):
        raise ValueError("Configuration must contain finite values")
    return struct.pack("<IIiiii8fiI", *fields)


def decode_telemetry(payload):
    if len(payload) != 64:
        raise ValueError("Unexpected telemetry length")
    faults, state, valid, result, joint_status, tick = struct.unpack_from("<IBBBBI", payload)
    floats = struct.unpack_from("<8f", payload, 12)
    currents = [floats[4 + i] if valid & (4 << i) and math.isfinite(floats[4 + i]) else None for i in range(2)]
    return {"state": state, "faults": faults, "valid": valid, "result": result, "joint_status": joint_status, "tick_ms": tick,
            "speed_mps": list(floats[:2]), "duty": list(floats[2:4]), "current_A": currents,
            "joint_deg": floats[6] if valid & 2 and valid & 64 else None, "raw_angle_deg": floats[7] if valid & 2 else None,
            "adc_peak": list(struct.unpack_from("<4H", payload, 44)),
            "verified_checks": struct.unpack_from("<I", payload, 52)[0],
            "accepted_sequence": struct.unpack_from("<H", payload, 56)[0],
            "encoder_counts": list(struct.unpack_from("<IH", payload, 58))}


class Link:
    def __init__(self, serial):
        self.serial = serial
        self.sequence = 0
        self.buffer = bytearray()

    def request(self, command, payload=b""):
        sequence = self.sequence
        self.sequence = (self.sequence + 1) & 0xffff
        self.serial.write(encode(COMMANDS[command], sequence, payload))
        self.serial.flush()
        deadline = time.monotonic() + .25
        while time.monotonic() < deadline:
            self.buffer.extend(self.serial.read(128))
            while len(self.buffer) >= 7:
                start = self.buffer.find(b"\xa5\x5a")
                if start < 0:
                    self.buffer[:] = self.buffer[-1:]
                    break
                del self.buffer[:start]
                if len(self.buffer) < 7:
                    break
                length = self.buffer[6]
                if self.buffer[2] != 1 or length > 64:
                    del self.buffer[0]
                    continue
                total = length + 9
                if len(self.buffer) < total:
                    break
                frame = bytes(self.buffer[:total])
                del self.buffer[:total]
                if crc16(frame[2:-2]) != struct.unpack_from("<H", frame, total - 2)[0]:
                    continue
                if frame[3] == 0x80 and struct.unpack_from("<H", frame, 4)[0] == sequence:
                    return decode_telemetry(frame[7:-2])
        raise TimeoutError("No matching valid response within 250 ms")


def accepted(reply):
    if reply["result"] != 0:
        raise RuntimeError(f"Command rejected with result {reply['result']}, faults {reply['faults']}")
    return reply


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("status", "configure", "disarm", "clear", "run"))
    parser.add_argument("--port")
    parser.add_argument("--config")
    parser.add_argument("--speed", type=float, default=.02)
    parser.add_argument("--duration", type=float, default=5)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not math.isfinite(args.speed) or abs(args.speed) > .05 or not math.isfinite(args.duration) or not 0 < args.duration <= 30:
        parser.error("Speed must be within ±0.05 m/s and duration within 0..30 s")
    payload = config_payload(args.config) if args.action in ("configure", "run") and args.config else b""
    if args.action in ("configure", "run") and not payload:
        parser.error("A measured configuration file is required")
    if args.dry_run:
        command = "configure" if args.action == "run" else args.action
        print(encode(COMMANDS[command], 1, payload).hex())
        return
    if not args.port:
        parser.error("--port is required for a live connection")
    import serial
    with serial.Serial(args.port, 115200, timeout=.01, write_timeout=.1) as port:
        link = Link(port)
        status = link.request("status")
        link.sequence = (status["accepted_sequence"] + 1) & 0xffff
        if args.action != "run":
            print(json.dumps(accepted(link.request(args.action, payload)), ensure_ascii=False))
            return
        try:
            accepted(link.request("configure", payload))
            accepted(link.request("clear"))
            accepted(link.request("arm"))
            deadline = time.monotonic() + args.duration
            while time.monotonic() < deadline:
                reply = accepted(link.request("speed", struct.pack("<ff", args.speed, args.speed)))
                print(json.dumps(reply, ensure_ascii=False), flush=True)
                if reply["faults"]:
                    raise RuntimeError("Fault latched during motion")
                time.sleep(.05)
        finally:
            accepted(link.request("disarm"))


if __name__ == "__main__":
    main()
