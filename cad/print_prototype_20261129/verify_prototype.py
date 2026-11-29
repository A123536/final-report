"""Check saved native evidence and screen explicitly proposed material targets."""
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    poses = []
    for station in ("ID140", "ID150", "ID160", "Insertion"):
        audit = read(ROOT / f"V5_Robot_{station}_audit.json")
        assert len(audit["components"]) == audit["component_count"]
        assert not audit["interferences"], (station, audit["interferences"])
        assert audit["rebuild_passed"]
        files = [part["file"] for part in audit["components"]]
        assert files.count("V5_Rail_Cover_Print.SLDPRT") == 4
        assert files.count("V5_StopPin_D4_DoubleShear.SLDPRT") == 2
        assert "V5_Joint_SPI_Lead_D1p6.SLDPRT" in files
        assert "V5_Magnet_RetainingCap_Brass.SLDPRT" in files
        assert all("MC33926" not in name and "STM32F411" not in name and "Camera" not in name for name in files)
        poses.append({"station": station, "active_components_including_pipe": len(files), "native_interferences": 0})
    lock = read(ROOT / "lock_travel_validation.json")
    assert lock["passed"] and len(lock["samples"]) == 5
    assert all(row["interferences"] == 0 for row in lock["samples"])
    installed = read(ROOT / "installed_lock_validation.json")
    assert installed["passed"] and len(installed["samples"]) == 5
    assert all(not row["interferences"] for row in installed["samples"])
    sweep = read(ROOT / "motion_sweep_validation.json")
    assert sweep["passed"] and len(sweep["samples"]) == 81
    assert all(not row["interferences"] for row in sweep["samples"])
    mesh = read(ROOT / "mesh_validation.json")
    assert mesh["unique_print_parts"] == 5 and mesh["physical_quantity_including_fit_coupon"] == 8
    for row in read(ROOT / "part_geometry.json")["parts"]:
        assert hashlib.sha256((ROOT / "parts" / (row["part"] + ".SLDPRT")).read_bytes()).hexdigest() == row["source_sha256"]
    for part in mesh["parts"]:
        assert hashlib.sha256((ROOT / "parts" / (part["part"] + ".SLDPRT")).read_bytes()).hexdigest() == part["source_sha256"]
        for name, digest in part["files"].items():
            assert hashlib.sha256((ROOT / "print_mesh" / name).read_bytes()).hexdigest() == digest
    for source, digest in read(ROOT / "source_integrity.json").items():
        original = Path(source)
        if not original.is_absolute():
            original = REPO / original
        assert hashlib.sha256(original.read_bytes()).hexdigest() == digest, source

    max_beta = 130 + math.degrees(math.asin(.15 / 9.5))
    pair_torque = .044 * 1.05 * (max_beta + 22)
    lock_force = pair_torque / (.04 * math.cos(math.radians(max_beta / 2)))
    stop_force = pair_torque / (.0095 * 2)
    stop_reaction = stop_force * 3 / 7.2
    factor = 4.0
    pin_yield, aluminum_yield = 700.0, 400.0
    def pin_equivalent(force, diameter, moment):
        bending = moment / (math.pi * diameter ** 3 / 32)
        shear = force / (math.pi * diameter ** 2 / 4)
        return math.sqrt(bending * bending + 3 * shear * shear)
    lock_pin = factor * pin_equivalent(lock_force, 10, lock_force * 25.8)
    stop_pin = factor * pin_equivalent(stop_force * 4.2 / 7.2, 4, stop_force * 3 * 4.2 / 7.2)
    lock_plate = factor * (lock_force / (10 * 6) + lock_force * 10.6 / (10 * 6 ** 2 / 6))
    clevis_base = factor * (stop_reaction * 11 / (6.5 * 8.5 ** 2 / 6) + stop_reaction * 5.75 / (8.5 * 6.5 ** 2 / 6))
    clevis_leg = factor * stop_reaction * 7.2 / (5.5 * 5.5 ** 2 / 6)
    cases = {
        "lock_pin_combined": (lock_pin, pin_yield), "stop_pin_combined": (stop_pin, pin_yield),
        "lock_plate_gross_section": (lock_plate, aluminum_yield),
        "clevis_base_biaxial_gross_section": (clevis_base, aluminum_yield),
        "clevis_return_leg_gross_section": (clevis_leg, aluminum_yield),
        "rear_eye_average_bearing": (factor * stop_force / (4 * 2.8), aluminum_yield),
    }
    screening = {name: {"screen_stress_MPa": stress, "required_material_yield_MPa": strength,
                        "screen_ratio": strength / stress} for name, (stress, strength) in cases.items()}
    assert min(row["screen_ratio"] for row in screening.values()) > 1
    insertion_parts = read(ROOT / "V5_Robot_Insertion_audit.json")["components"]
    plate = next(row for row in insertion_parts if row["file"] == "V5_Lock_Strut_Plate_Metal.SLDPRT")
    boss_clearance = 70 - math.hypot(65.1, abs(1000 * plate["transform"][11]) + 4)
    assert boss_clearance > 0
    digests = {}
    for path in [*ROOT.glob("*.SLDASM"), *(ROOT / "parts").glob("*.SLDPRT")]:
        digests[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = {
        "fixed_poses": poses, "reopened_native_mates": len(sweep["reopened_mates"]),
        "rigid_sweep_samples": len(sweep["samples"]), "lock_travel_samples": lock["samples"],
        "installed_lock_travel_samples": installed["samples"],
        "insertion_lock_boss_pipe_nominal_clearance_mm": boss_clearance,
        "lock_plate_to_front_clevis_nominal_gap_mm": .3,
        "clearance_status": "nominal geometry only; tolerance and actual hardware qualification pending",
        "native_evidence_sha256": digests,
        "print_mesh_status": mesh["status"], "source_revision_unchanged": True,
        "load_screening": {"method": "gross-section analytical screen; two-times load and two-times local multiplier",
                           "material_values": "required procurement targets, not measured properties",
                           "pair_torque_Nm": pair_torque, "strut_compression_N": lock_force,
                           "force_per_stop_pin_N": stop_force, "cases": screening,
                           "minimum_screen_ratio": min(row["screen_ratio"] for row in screening.values()),
                           "limitations": ["support reactions and sections idealized", "notch multiplier is an assumption",
                                           "thread stripping, detailed contact, buckling, fatigue and actual spring curve need engineering and physical review"]},
        "remaining_engineering": ["final bearing/hub fits and wheel-axle axial retention after component selection",
                                  "supplier-reviewed manufacturing drawings, material certificates and fasteners",
                                  "process-specific slicing and fit confirmation", "board and driver bench calibration",
                                  "actual mass, center of gravity, full cable routing and tether force update"],
        "spring_loaded_release": False,
    }
    (ROOT / "prototype_validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    nominal = read(ROOT / "V5_Robot_ID150_audit.json")["components"]
    with (ROOT / "active_bom.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        from collections import Counter
        writer = csv.writer(stream)
        writer.writerow(["part_file", "CAD_instances_including_trial_pipe"])
        writer.writerows(sorted(Counter(part["file"] for part in nominal).items()))
    print(json.dumps({"poses": len(poses), "mates": result["reopened_native_mates"],
                      "sweep_samples": result["rigid_sweep_samples"],
                      "minimum_material_target_screen_ratio": result["load_screening"]["minimum_screen_ratio"],
                      "spring_loaded_release": False}))


if __name__ == "__main__":
    main()
