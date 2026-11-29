"""Check the schematic-aligned pin map and preserved source snapshot."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def main():
    expected = json.loads((ROOT / "pinmap.json").read_text(encoding="utf-8"))
    header = (ROOT / "Core/Inc/main.h").read_text(encoding="utf-8")
    ioc = dict(line.split("=", 1) for line in (ROOT / "Final_project5.ioc").read_text(encoding="utf-8").splitlines() if "=" in line)
    aliases = {"M1_IN1": "IN1_1", "M1_IN2": "IN1_2", "M2_IN1": "IN2_1", "M2_IN2": "IN2_2",
               "MOTOR_EN": "En", "M1_NSF": "SF1", "M2_NSF": "SF2", "RS485_RSE": "RS485_direction_control",
               "JOINT_CS": "CS", "PWM_M1": "PWM1", "PWM_M2": "PWM2", "ENC1_A": "Encoder1_1",
               "ENC1_B": "Encoder1_2", "ENC2_A": "Encoder2_1", "ENC2_B": "Encoder2_2"}
    for role, name in aliases.items():
        port = re.search(r"#define " + name + r"_GPIO_Port GPIO([AB])", header)[1]
        pin = re.search(r"#define " + name + r"_Pin GPIO_PIN_(\d+)", header)[1]
        assert expected[role] == "P" + port + pin, role
    labels = {"M1_IN1": "IN1.1", "M1_IN2": "IN1.2", "M2_IN1": "IN2.1", "M2_IN2": "IN2.2",
              "MOTOR_EN": "En", "M1_NSF": "SF1", "M2_NSF": "SF2", "RS485_RSE": "RS485_direction_control"}
    for role, label in labels.items():
        assert ioc[expected[role] + ".GPIO_Label"] == label, role
    pins = [value for key, value in ioc.items() if re.fullmatch(r"Mcu.Pin\d+", key)]
    assert len(pins) == len(set(pins)) == int(ioc["Mcu.PinsNb"])
    assert len(set(expected.values())) == len(expected)
    assert ioc["SPI2.DataSize"] == "SPI_DATASIZE_16BIT"
    assert ioc["SPI2.CLKPhase"] == "SPI_PHASE_2EDGE"
    assert ioc["SPI2.BaudRatePrescaler"] == "SPI_BAUDRATEPRESCALER_64"
    source = (ROOT / "Core/Src/spi.c").read_text(encoding="utf-8")
    for field in ("SPI_DATASIZE_16BIT", "SPI_PHASE_2EDGE", "SPI_BAUDRATEPRESCALER_64"):
        assert field in source
    tasks = (ROOT / "Core/Src/freertos.c").read_text(encoding="utf-8")
    for task in ("state", "safety", "sensor", "motor", "comm", "diagnostic"):
        assert "robot_app_" + task + "_task();" in tasks
    assert "osDelay(1);" not in tasks
    snapshot = json.loads((ROOT / "source_snapshot.json").read_text(encoding="utf-8"))
    original = Path(snapshot["source"])
    if not original.is_absolute():
        original = ROOT.parents[1] / original
    preserved = None
    if original.exists():
        for name, digest in snapshot["files"].items():
            assert hashlib.sha256((original / name).read_bytes()).hexdigest() == digest, name
        preserved = len(snapshot["files"])
    report = {"pin_roles_checked": len(expected), "cube_pins": len(pins), "spi_mode": 1,
              "spi_bits": 16, "spi_nominal_Hz": 781250, "tasks_implemented": 6,
              "source_snapshot_files_preserved": preserved,
              "source_snapshot_available": original.exists(), "hardware_tested": False}
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    (output / "source_checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
