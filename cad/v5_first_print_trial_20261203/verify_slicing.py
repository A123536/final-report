"""Slice every arranged plate without exporting machine G-code into the delivery."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parent


def slice_plate(slicer, scratch, plate):
    name = Path(plate["file"]).stem
    output = scratch / (name + ".gcode")
    log = scratch / (name + ".log")
    source = ROOT / "plates_220mm" / plate["file"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == plate["sha256"]
    # Short ASCII staging names also keep Windows versions of the CLI portable.
    local = scratch / source.name
    local.write_bytes(source.read_bytes())
    settings = [
        "--datadir", str(scratch / name),
        "--load", str(scratch / "reference_220_PLA_04.ini"),
        "--dont-arrange", "--export-gcode", "--output", str(output),
        "--support-material" if plate["supports"] else "--no-support-material",
        "--brim-width", "4" if plate["supports"] else "0",
        str(local),
    ]
    result = subprocess.run([str(slicer), *settings], capture_output=True, timeout=360)
    content = (result.stdout + b"\n" + result.stderr).decode("utf-8", errors="replace")
    log.write_text(content, encoding="utf-8")
    if result.returncode or not output.is_file():
        return {"file": plate["file"], "passed": False, "error": content[-1400:]}
    program = output.read_text(encoding="utf-8", errors="replace")
    layers = program.count(";LAYER_CHANGE")
    time = re.search(r"; estimated printing time \(normal mode\) = (.+)", program)
    mass = re.search(r"; total filament used \[g\] = ([\d.]+)", program)
    length = re.search(r"; filament used \[mm\] = ([\d.]+)", program)
    errors = re.findall(r"(?im)^.*(?:error|warning):.*$", content)
    passed = layers > 0 and bool(time and mass and length) and float(mass.group(1)) > 0 and float(length.group(1)) > 0 and not errors
    return {"file": plate["file"], "passed": passed, "layers": layers,
            "estimated_time": time.group(1) if time else None,
            "estimated_filament_g": float(mass.group(1)) if mass else None,
            "estimated_filament_mm": float(length.group(1)) if length else None,
            "slicer_diagnostics": errors}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("slicer", type=Path)
    parser.add_argument("temporary_gcode_directory", type=Path)
    args = parser.parse_args()
    scratch = args.temporary_gcode_directory.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    (scratch / "reference_220_PLA_04.ini").write_bytes((ROOT / "reference_220_PLA_04.ini").read_bytes())
    plates = json.loads((ROOT / "print_manifest.json").read_text(encoding="utf-8"))["plates"]
    with ThreadPoolExecutor(max_workers=3) as workers:
        results = list(workers.map(lambda plate: slice_plate(args.slicer.resolve(), scratch, plate), plates))
    verified = sum(bool(row["passed"]) for row in results)
    (ROOT / "slicing_validation.json").write_text(json.dumps(
        {"passed": verified == len(results), "verified_plates": verified,
         "gcode_in_delivery": False, "profile": "220 mm generic PLA, 0.4 nozzle, 0.20 layers",
         "plates": results}, indent=2) + "\n", encoding="utf-8")
    print(f"Verified slices: {verified}/{len(results)}")
    for row in results:
        print(row)
    if verified != len(results):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
