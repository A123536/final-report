"""Audit the rebuilt, independently relocated SolidWorks delivery."""

import argparse
import json
import math
from pathlib import Path


def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def insertion_tool_reach(native):
    insertion = read(native / "V5_Robot_Insertion_audit.json")
    parameters = read(native.parent / "parameters.json")["review_nominals"]["bridge_sw7"]
    nut = next(part for part in insertion["components"] if "Jam_Nut" in part["file"])
    pipe = next(part for part in insertion["components"] if part["file"].startswith("TestPipe"))
    basis = nut["transform"]
    grip_start = parameters["socket_end_x"] - parameters["socket_length"]
    grip_end = grip_start + 12
    outer_radius = parameters["socket_swept_diameter"] / 2
    furthest_inside = (basis[9] * 1000 + max(basis[0] * x for x in (grip_start, grip_end))
                       + basis[3] * parameters["adjuster_axis_y"]
                       + outer_radius * math.hypot(basis[3], basis[6]))
    return 1000 * pipe["box_m"][0] - furthest_inside


def verify(native):
    geometry = read(native / "native_geometry_validation.json")
    require(geometry["passed"], "Native rebuild, interference or local reference check failed")
    files = {item["file"]: item for item in geometry["files"]}
    extra = native / "native_drawing_reopen.json"
    if extra.is_file():
        targeted = read(extra)
        require(targeted["passed"], "Targeted drawing reopen failed")
        require(all(item["file"].upper().endswith(".SLDDRW") for item in targeted["files"]),
                "Targeted reopen report must contain only drawings")
        files.update((item["file"], item) for item in targeted["files"])
    files = list(files.values())
    assemblies = [item for item in files if item["file"].upper().endswith(".SLDASM")]
    drawings = [item for item in files if item["file"].upper().endswith(".SLDDRW")]
    fixed_names = {f"V5_Robot_{pose}.SLDASM" for pose in ("ID140", "ID150", "ID160", "Insertion")}
    lock_names = {f"V5_Lock_{mode}_{index}.SLDASM" for mode in ("Travel", "Installed") for index in range(5)}
    expected_names = fixed_names | lock_names | {"V5_Robot_Motion.SLDASM"}
    require({item["file"] for item in assemblies} == expected_names and len(drawings) == 8,
            "Expected four fixed poses, ten lock poses, the motion assembly and eight revised drawings")
    require(all(item["interferences_checked"] and not item["interferences"] for item in assemblies),
            "Missing or failing assembly interference check")
    require(all(not item["invalid_references"] and item["rebuild_passed"] for item in files),
            "Independent reference check failed")

    motion = read(native / "motion_sweep_validation.json")
    sweep = motion["samples"]
    require(motion["passed"] and len(sweep) == 81 and len(motion["reopened_mates"]) == 83,
            "Expected 81 clean motion steps and 83 original mates")
    require(all(not sample["interferences"] and sample["hinge_axis_origin_error_mm"] <= .02
                for sample in sweep), "Hinge position or geometry at sweep sample did not pass")
    access = read(native / "native_lock_access.json")["assemblies"]
    require(len(access) == 6 and all(len(pose["tests"]) == 7 for pose in access),
            "Expected the new sleeve probes in all six lock conditions")
    require(all(not test["interferences"] and not test["unresolved"] for pose in access for test in pose["tests"]),
            "Incompatible tool path or unresolved kernel probe")
    pdf = read(native / "drawings/pdf_validation.json")
    require(pdf["passed"] and len(pdf["drawings"]) == 8, "PDF check failed")
    exposed = insertion_tool_reach(native)
    require(exposed > 0, "SW8 drive flats are not fully outside the pipe mouth")
    return {
        "passed": True,
        "independently_reopened_native_assemblies": len(assemblies),
        "independently_reopened_native_drawings": len(drawings),
        "fixed_poses": 4,
        "standalone_lock_samples": 5,
        "installed_lock_samples": 5,
        "rigid_motion_samples": len(sweep),
        "mates": len(motion["reopened_mates"]),
        "maximum_hinge_alignment_error_mm": max(sample["hinge_axis_origin_error_mm"] for sample in sweep),
        "tool_access_conditions": len(access),
        "tool_profiles_per_condition": 7,
        "insertion_axial_gap_from_drive_flats_to_pipe_mouth_mm": exposed,
        "verified_native_drawing_pdfs": len(pdf["drawings"]),
        "manufacturing_release": False,
        "spring_loaded_release": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("native", type=Path)
    args = parser.parse_args()
    report = json.dumps(verify(args.native), indent=2) + "\n"
    (args.native.parent / "verification_summary.json").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
