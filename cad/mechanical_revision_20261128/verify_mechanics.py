"""Read native V4 evidence and calculate explicitly proposed design tolerances."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def one(parts, prefix):
    matches = [part for part in parts if part["file"].startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"{prefix}: found {len(matches)}")
    return matches[0]


def main():
    records = []
    references = set()
    nominal = None
    for station in ("ID140", "ID150", "ID160", "Insertion"):
        audit = read(ROOT / f"V4_Robot_{station}_audit.json")
        parts = audit["components"]
        assert len(parts) == audit["component_count"] == 92
        assert not audit["interferences"]
        references.update(part["file"] for part in parts)
        chip = one(parts, "AS5048A_")
        magnet = one(parts, "JointSensor_Diametric")
        cap = one(parts, "V4_Magnet_RetainingCap")
        assert sum(p["file"].startswith("V4_StopPin") for p in parts) == 2
        gap = 1000 * (chip["box_m"][1] - magnet["box_m"][4])
        cover_gap = 1000 * (chip["box_m"][1] - cap["box_m"][4])
        assert abs(gap - 1.05) < .001 and abs(cover_gap - .65) < .001
        if station == "ID150":
            nominal = parts
        radius = 70 if station == "Insertion" else int(station[2:]) / 2
        new_parts = [p for p in parts if p["file"].startswith(
            ("JointSensor_", "AS5048A_", "V4_Magnet_", "V4_StopPin", "V4_Sensor_"))]
        clearance = min(radius - math.hypot(
            1000 * max(abs(p["box_m"][1]), abs(p["box_m"][4])),
            1000 * max(abs(p["box_m"][2]), abs(p["box_m"][5]))) for p in new_parts)
        assert clearance > 0
        records.append({
            "station": station, "components_including_test_pipe": len(parts),
            "native_volume_interferences": 0, "chip_max_height_air_gap_mm": gap,
            "chip_to_retaining_cap_gap_mm": cover_gap,
            "new_hardware_pipe_clearance_lower_bound_mm": clearance,
        })

    # Each value is a proposed acceptance target, not a measured capability.
    stack = {
        "support_seat_height": .05, "PCB_seating": .05,
        "magnet_thickness_and_adhesive": .10,
        "relative_hinge_axial_motion": .05, "tilt_at_sensing_axis": .05,
    }
    total = sum(stack.values())
    stop_extra_angle = math.degrees(math.asin(.1 / 7.5))
    spring_pair_torque = .044 * 1.05 * (130 + stop_extra_angle + 22)
    radius_m = .0075
    pin_force = spring_pair_torque / (2 * radius_m)
    shear_stress = pin_force / (math.pi * 2.5 ** 2 / 4)
    bearing_stress = pin_force / (2.5 * 2.8)
    result = {
        "fixed_pose_results": records,
        "tolerance_stack": {
            "status": "proposed_acceptance_targets_require_process_and_hardware_confirmation",
            "one_sided_targets_mm": stack, "worst_case_sum_mm": total,
            "magnetic_gap_range_mm": [1.05 - total, 1.05 + total],
            "cap_clearance_min_mm": .65 - total,
            "radial_alignment_target_mm": .15,
        },
        "stop_load_screening": {
            "method": "two equally loaded shoulder pins, static pure shear and projected bearing area",
            "spring_pair_torque_Nm": spring_pair_torque,
            "pin_count": 2, "pin_radius_mm": 7.5, "pin_diameter_mm": 2.5,
            "force_per_pin_N": pin_force, "pin_average_shear_MPa": shear_stress,
            "rail_nominal_bearing_MPa": bearing_stress,
            "two_times_load_pin_shear_MPa": 2 * shear_stress,
            "nominal_stop_angle_extra_clearance_deg": stop_extra_angle,
            "status": "supplier_material_and_notch_fatigue_shock_load_review_required",
            "limitations": ["equal load sharing unverified", "contact and notch stress unverified",
                           "temporary insertion lock still required for spring assembly"],
        },
        "manufacturing_release": False,
    }
    for source, expected in read(ROOT / "source_integrity.json").items():
        assert hashlib.sha256(Path(source).read_bytes()).hexdigest() == expected, source
    result["source_files_unchanged"] = True
    old_parts = read(ROOT.parent / "motor_revision_20261103/native_v3_sensor/V3_Robot_ID150_audit.json")["components"]
    changed = [
        ("V3_Rear_Opposite_Rail", "V4_Rear_Opposite_Rail", 2.7),
        ("V3_Rear_Drive_Rail", "V4_Rear_Drive_Rail", 2.7),
        ("V3_Front_Opposite_Rail", "V4_Front_Opposite_Rail", 2.7),
        ("V3_Front_Drive_Rail", "V4_Front_Drive_Rail", 2.7),
        ("CenterAxle_", "V4_CenterAxle_", 7.85),
        ("JointSensor_Front", "V4_Sensor_Front", 1.02),
    ]
    mass_delta = sum((one(nominal, new)["volume_mm3"] - one(old_parts, old)["volume_mm3"])
                     * density / 1000 for old, new, density in changed)
    for prefix, density in (("V4_StopPin", 7.85), ("V4_M3x4", 7.85), ("V4_Magnet_RetainingCap", 1.02)):
        mass_delta += sum(part["volume_mm3"] * density / 1000 for part in nominal if part["file"].startswith(prefix))
    result["estimated_mass_delta_g"] = mass_delta
    result["mass_estimate_basis"] = "same aluminum/steel/PA12 density assumptions; actual material and hardware weights pending"
    (ROOT / "mechanical_validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with (ROOT / "BOM_geometry.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["part_file", "quantity_including_test_pipe"])
        writer.writerows(sorted(Counter(p["file"] for p in nominal).items()))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
