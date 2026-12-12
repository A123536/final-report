"""Use the initial print pack's mesh and bed checks for the powered trial."""

import argparse
import importlib.util
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent / "v5_first_print_trial_20261203"
PARTS = {
    "R02_6198_Seat_Coupon": ("01_Fit_Coupons", 1, ("+z",), False),
    "R02_D_Shaft_Coupon": ("01_Fit_Coupons", 1, ("+z",), False),
    "V5_Fit_Coupon_8mm_19mm": ("01_Fit_Coupons", 1, ("+z",), False),
    "R02_Front_Drive_Arm": ("02_Powered_Arms", 1, ("+y", "-y"), True),
    "R02_Front_Opposite_Arm": ("02_Powered_Arms", 1, ("+y", "-y"), True),
    "R02_Rear_Drive_Arm": ("02_Powered_Arms", 1, ("+y", "-y"), True),
    "R02_Rear_Opposite_Arm": ("02_Powered_Arms", 1, ("+y", "-y"), True),
    "R02_D60_Powered_D_Bore_Wheel": ("03_Wheels_and_Sleeves", 2, ("+z",), True),
    "R02_D60_Passive_Bearing_Wheel": ("03_Wheels_and_Sleeves", 1, ("+z",), True),
    "V3_SpringGuide_OD21p8": ("03_Wheels_and_Sleeves", 2, ("+z",), False),
    "R02_Rigid_Link_ID150": ("04_Rigid_Link_ID150", 1, ("-y",), False),
    "V5_Rail_Cover_Print": ("05_Sensor_and_Harness", 4, ("-y",), False),
    "V4_Sensor_Front_Clip_RaisedSeat": ("05_Sensor_and_Harness", 1, ("-y",), True),
    "JointSensor_Rear_MagnetClip_Clamped_PA12": ("05_Sensor_and_Harness", 1, ("-y",), True),
    "M5_External_Cable_Saddle_Test_Envelope": ("05_Sensor_and_Harness", 1, ("-y", "+y"), True),
    "M5_SPI_Soft_Line_Clip_Test_Envelope": ("05_Sensor_and_Harness", 2, ("+y", "-y"), False),
    "R02_Rigid_Link_ID140": ("06_Optional_ID140_Link", 1, ("-y",), False),
    "R02_Rigid_Link_ID160": ("07_Optional_ID160_Link", 1, ("-y",), False),
}


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", type=Path)
    parser.add_argument("--stage", type=Path)
    parser.add_argument("--slicer", type=Path)
    parser.add_argument("--slice-scratch", type=Path)
    args = parser.parse_args()
    if args.list:
        args.list.write_text("\n".join(PARTS) + "\n", encoding="ascii")
    if not args.stage:
        if args.list:
            return
        parser.error("provide --stage or --list")
    pack = load("prepare_trial_print")
    pack.PARTS = PARTS
    sys.argv = [sys.argv[0], str(args.stage), str(ROOT)]
    pack.main()
    if args.slicer:
        if not args.slice_scratch:
            parser.error("--slicer needs an independent --slice-scratch directory")
        shutil.copyfile(BASE / "reference_220_PLA_04.ini", ROOT / "reference_220_PLA_04.ini")
        slicer = load("verify_slicing")
        slicer.ROOT = ROOT
        sys.argv = [sys.argv[0], str(args.slicer), str(args.slice_scratch)]
        slicer.main()


if __name__ == "__main__":
    main()
