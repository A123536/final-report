"""Pack the three unchanged R02 front-drive parts and verify the resulting plates."""

import importlib.util
import json
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parent
R02 = ROOT.parent
R01 = R02.parent / "v5_first_print_trial_20261203"
NAMES = {"R02_Front_Drive_Arm", "R02_Front_Opposite_Arm", "R02_D60_Powered_D_Bore_Wheel"}


def load(name):
    spec = importlib.util.spec_from_file_location(name, R01 / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Usage: prepare_plates.py <PrusaSlicer console executable> <slice scratch directory>")
    slicer, scratch = sys.argv[1:]
    pack = load("prepare_trial_print")
    source = json.loads((R02 / "print_manifest.json").read_text(encoding="utf-8"))
    items = []
    for part in source["parts"]:
        name = part["part"]
        if name not in NAMES:
            continue
        three = R02 / "parts" / f"{name}.3mf"
        if pack.digest(three) != part["file_sha256"][three.name]:
            raise ValueError(f"Source part digest mismatch: {three.name}")
        width, depth, _ = part["orientation"]["size_mm"]
        items.append((name, width, depth))
    if {name for name, _, _ in items} != NAMES:
        raise ValueError("The three R02 parts were not found in the print delivery.")
    destination = ROOT / "plates_220mm"
    destination.mkdir(exist_ok=True)
    plates = []
    for index, positions in enumerate(pack.pack(items),start=1):
        filename = f"Front_Drive_Bench_support_{index:02d}.3mf"
        path = destination / filename
        pack.write_plate(path, positions, R02 / "parts")
        plates.append({"file":filename, "supports":True, "sha256":pack.digest(path), "placements":positions})
    (ROOT / "print_manifest.json").write_text(
        json.dumps({"source":"R02", "bed_mm":[220,220], "plates":plates},indent=2)+"\n",encoding="utf-8")
    shutil.copyfile(R02 / "reference_220_PLA_04.ini", ROOT / "reference_220_PLA_04.ini")
    verifier = load("verify_slicing")
    verifier.ROOT = ROOT
    sys.argv = [sys.argv[0], slicer, scratch]
    verifier.main()


if __name__ == "__main__":
    main()
