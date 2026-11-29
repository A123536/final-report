import importlib.util
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prototype_control", ROOT / "tools/prototype_control.py")
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


class HostProtocolTest(unittest.TestCase):
    def test_crc_reference_and_golden_status_frame(self):
        self.assertEqual(control.crc16(b"123456789"), 0x29b1)
        self.assertEqual(control.encode(7, 1).hex(), "a55a010701000040dd")

    def test_configuration_layout_is_exactly_64_bytes(self):
        payload = control.config_payload(ROOT / "tools/calibration.template.json")
        self.assertEqual(len(payload), 64)
        self.assertEqual(struct.unpack_from("<I", payload)[0], 0)
        self.assertEqual(struct.unpack_from("<I", payload, 60)[0], 0)

    def test_telemetry_marks_invalid_values_and_preserves_counters(self):
        data = bytearray(64)
        struct.pack_into("<IBBBBI", data, 0, 0, 0, 0, 0, 0, 123)
        struct.pack_into("<8f", data, 12, 0, 0, 0, 0, float("nan"), float("nan"), 116, 200)
        struct.pack_into("<IH", data, 58, 0xfffffff0, 65530)
        decoded = control.decode_telemetry(data)
        self.assertEqual(decoded["current_A"], [None, None])
        self.assertIsNone(decoded["joint_deg"])
        self.assertEqual(decoded["encoder_counts"], [0xfffffff0, 65530])
        json.dumps(decoded, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
