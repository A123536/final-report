"""Check the new assembly audits, print delivery and optional independent reopen."""

import argparse
from collections import Counter
import hashlib
import json
from math import acos, degrees, dist, pi, sin, sqrt
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
POSES = ("ID140", "ID150", "ID160", "Insertion")
COUNTS = {
    "Bearing619_8_Envelope_19x8x6": 6,
    "JGB37_Gearbox_Eccentric6p8": 2,
    "MotorEnvelope_D32p7_L21p7": 2,
    "R02_45T_Motor_Gear_D6_M3_Retention": 2,
    "Gear45_Wheel_D8D_Centered": 2,
    "R02_D8x74_D_Flat_M4_End_Shaft": 2,
    "R02_D60_Powered_D_Bore_Wheel": 2,
    "R02_D60_Passive_Bearing_Wheel": 1,
    "R02_Drive_M4x7_Button_Screw_Envelope": 4,
    "M5_Passive_Internal_Ring_Envelope": 6,
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close_numbers(a, b, tolerance=0.02):
    return abs(a - b) <= tolerance


def audit_pose(source, pose):
    assembly = f"R02_Powered_{pose}.SLDASM"
    report = read(source / f"R02_Powered_{pose}_audit.json")
    parts = report["components"]
    counts = Counter(Path(row["file"]).stem for row in parts)
    check((source / assembly).is_file() and report["rebuild_passed"], f"Rebuild {pose}")
    check(len(parts) == report["component_count"] and all(row["fixed_component"] for row in parts),
          f"Unplaced instance {pose}")
    check(not report["interferences"], f"{pose} interferences: {report['interferences']}")
    check(not any(key.startswith("SpringSeated_") for key in counts), f"Coil spring in {pose}")
    for name, count in COUNTS.items():
        check(counts[name] == count, f"{pose}: expected {count} {name}, got {counts[name]}")
    for key in counts:
        check((source / "parts" / (key + ".SLDPRT")).is_file(), f"Missing local native part {key}")

    def positions(key):
        return [[r * 1000 for r in p["transform"][9:12]] for p in parts if Path(p["file"]).stem == key]

    motors = positions("R02_45T_Motor_Gear_D6_M3_Retention")
    axle_gears = positions("Gear45_Wheel_D8D_Centered")
    spans = [min(dist(motor, wheel) for wheel in axle_gears) for motor in motors]
    check(all(close_numbers(span, 45) for span in spans), f"{pose} gear center distance {spans}")
    if pose == "Insertion":
        check(counts["M5_Lock_Strut_Plate"] == 1, "Insertion fixture missing")
        expected = 80 * sin(65 * pi / 180)
        points = positions("M5_Lock_Fixed_Pin") + positions("M5_Lock_Slider_Pin")
        angle = 130.0
    else:
        check(counts["R02_Rigid_Link_" + pose] == 1, f"Wrong fixed link in {pose}")
        pipe = int(pose[2:])
        radial = sqrt((pipe / 2) ** 2 - 14 ** 2) - 30
        half_angle = acos(2 * radial / 165)
        expected = 80 * sin(half_angle)
        points = positions("M5_Lock_Fixed_Pin")
        angle = 2 * degrees(half_angle)
    check(len(points) == 2 and close_numbers(dist(*points), expected), f"Lock/link span {pose}")
    return {"assembly": assembly, "rebuild_passed": True, "components": len(parts),
            "coil_spring_count": 0, "native_interferences": 0, "gear_centres_mm": spans,
            "joint_angle_deg": angle, "anchor_span_mm": dist(*points)}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reopened", type=Path, required=True)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    native = ROOT / "native"
    records = [audit_pose(native, pose) for pose in POSES]
    reopened = [audit_pose(args.reopened, pose) for pose in POSES]
    for a, b in zip(records, reopened):
        check(a == b, f"Independent results changed: {a['assembly']}")
    files = [p for p in native.rglob("*") if p.suffix.upper() in {".SLDPRT", ".SLDASM"}]
    check(all(sha(p) == sha(args.reopened / p.relative_to(native)) for p in files),
          "Independent native file bytes differ")

    meshes = read(ROOT / "print_manifest.json")
    slicing = read(ROOT / "slicing_validation.json")
    check(slicing["passed"] and slicing["verified_plates"] == len(meshes["plates"]), "Incomplete slicing")
    for plate in meshes["plates"]:
        check(sha(ROOT / "plates_220mm" / plate["file"]) == plate["sha256"], f"Plate checksum {plate['file']}")
    for part in meshes["parts"]:
        for name, digest in part["file_sha256"].items():
            check(sha(ROOT / "parts" / name) == digest, f"Mesh checksum {name}")
    results = {"passed": True, "native_poses": records, "independently_reopened": len(reopened),
               "native_file_count": len(files), "mesh_files_verified": meshes["mesh_formats_passed"],
               "sliced_plates": len(meshes["plates"]), "physical_powered_test_performed": False}
    (ROOT / "verification_summary.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    if args.package:
        target = ROOT / "V5_powered_print_trial_R02.zip"
        omit = {target, ROOT / "prepare_print.py", ROOT / "verify_delivery.py", ROOT / "run_native.ps1"}
        entries = {p.relative_to(ROOT).as_posix(): p for p in sorted(ROOT.rglob("*")) if p.is_file()
                   and p not in omit and p.suffix.lower() not in {".bmp", ".gcode", ".pyc"} and not p.name.startswith("~$")}
        with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=6) as zipfile:
            for name, path in entries.items():
                zipfile.write(path, name)
        with ZipFile(target) as zipfile:
            check(zipfile.testzip() is None and set(zipfile.namelist()) == set(entries), "ZIP integrity")
            check(all(hashlib.sha256(zipfile.read(name)).hexdigest() == sha(path)
                      for name, path in entries.items()), "ZIP payload hash")
        print(f"Package verified: {target.name}, {len(entries)} files, {target.stat().st_size} bytes")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
