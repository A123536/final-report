"""Route the original 1.6 mm six-core envelope above the new stop supports."""
from pathlib import Path
import sys
import win32com.client

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, "D:/CodexData/Home/skills/solidworks-automation/scripts")
import sw_connect
sys.path.insert(0, str(ROOT.parent / "motor_revision_20261103"))
import build_v3_profiles as profiles


def main():
    profiles.PARTS = ROOT / "parts"
    points = [
        (158.6, 51.6, 0), (156.5, 51.6, 0), (153, 51.6, 3.8),
        (150.8, 51, 4.8), (147.5, 48.8, 5), (144, 46.2, 0), (139, 45.8, 2),
        (133.6, 44.8, 6), (133.6, 41, 10.8), (133.6, 36, 11.5),
        (133.6, 29, 11.5), (133.6, 19, 8), (133.6, 11, 3), (133.6, 6, -3),
        (133.6, 3.6, -4.6), (132.6, 3.6, -4.6), (130, 3.6, -4.6),
    ]
    app = win32com.client.Dispatch("SldWorks.Application.34")
    profiles.swept_wire(app, "V5_Joint_SPI_Lead_D1p6", points, 1.6,
                        (.95, .52, .13), "Front_Arm_SPI_Lead")


if __name__ == "__main__":
    main()
