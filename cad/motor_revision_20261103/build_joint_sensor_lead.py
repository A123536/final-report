"""Generate the flexible SPI routing envelope in front-rail local coordinates."""
from pathlib import Path

import win32com.client

import build_v3_profiles as profiles


def main():
    profiles.PARTS = Path(__file__).resolve().parent / "native_v3_sensor" / "parts"
    points = [
        (158.6, 51.34, 0), (156.5, 51.2, 0), (153, 50.9, 3.8),
        (150.8, 50, 4.3), (147.5, 48.8, 4.3), (144, 46.2, 0), (139, 45.8, 2),
        (133.6, 44.8, 6), (133.6, 41, 10.8), (133.6, 36, 11.5),
        (133.6, 29, 11.5), (133.6, 19, 8), (133.6, 11, 3), (133.6, 6, -3),
        (133.6, 3.6, -4.6), (132.6, 3.6, -4.6),
        (130, 3.6, -4.6),
    ]
    app = win32com.client.Dispatch("SldWorks.Application.34")
    app.Visible = True
    app.UserControl = True
    profiles.swept_wire(app, "JointSensor_SPI_Lead_Clear_D1p6", points, 1.6, (.95, .52, .13),
                        "Front_Arm_SPI_Lead")


if __name__ == "__main__":
    main()
