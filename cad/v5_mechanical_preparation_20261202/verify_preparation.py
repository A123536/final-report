"""Recheck V5 source evidence and calculate worst-case mechanical review stacks."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
V5 = ROOT.parent / "print_prototype_20261129"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_baselines():
    tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO).decode().split("\0"))
    v4_count = 0
    caches = []
    for name, expected in read(V5 / "source_integrity.json").items():
        path = Path(name)
        if "__pycache__" in path.parts and path.suffix == ".pyc" and path.as_posix() not in tracked:
            caches.append(path.as_posix())
            continue
        if sha(REPO / path) != expected:
            raise ValueError(f"V4 source changed: {path}")
        v4_count += 1
    baseline = read(ROOT.parent / "solidworks/CURRENT_MODEL.json")
    for item in baseline["files"]:
        path = REPO / item["path"]
        if path.stat().st_size != item["bytes"] or sha(path) != item["sha256"]:
            raise ValueError(f"Archive file changed: {path}")
    if sha(REPO / baseline["source_archive"]) != baseline["source_sha256"]:
        raise ValueError("Original 2026-10-13 ZIP changed")
    proto = read(V5 / "prototype_validation.json")
    for name, expected in proto["native_evidence_sha256"].items():
        if sha(V5 / name) != expected:
            raise ValueError(f"V5 native file changed: {name}")
    return {
        "v4_sha256_matches": v4_count, "untracked_python_cache_entries": caches,
        "archive_sha256_matches": len(baseline["files"]), "archive_zip_sha256_matches": True,
        "v5_native_sha256_matches": len(proto["native_evidence_sha256"]),
    }


def verify_meshes():
    spec = importlib.util.spec_from_file_location("v5_print", V5 / "prepare_print_meshes.py")
    mesh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mesh)
    results = []
    for part in read(V5 / "mesh_validation.json")["parts"]:
        if sha(V5 / "parts" / (part["part"] + ".SLDPRT")) != part["source_sha256"]:
            raise ValueError(f"Native print source changed: {part['part']}")
        checked = {}
        for name, expected in part["files"].items():
            path = V5 / "print_mesh" / name
            if sha(path) != expected:
                raise ValueError(f"Print mesh changed: {name}")
            reader = mesh.read_stl if path.suffix == ".stl" else mesh.read_3mf
            vertices, faces = reader(path)
            checked[path.suffix] = mesh.topology(vertices, faces)
            if max(abs(a - b) for a, b in zip(mesh.bounds(vertices), part["print_bbox_mm"], strict=True)) > .001:
                raise ValueError(f"Print bounds changed: {name}")
        if checked[".stl"]["triangles"] != checked[".3mf"]["triangles"]:
            raise ValueError(f"Different tessellation: {part['part']}")
        results.append({
            "part": part["part"], "quantity": part["quantity"],
            "size_mm": [round(part["print_bbox_mm"][j+3] - part["print_bbox_mm"][j], 4) for j in range(3)],
            "triangles_per_format": checked[".stl"]["triangles"], "closed_positive_single_solid": True,
        })
    return results


def centre_stack(axle, tol, cap):
    # S is the installed Y station of the dog-point axis. Axle local +Z points
    # toward assembly -Y. Diameter clearance permits independent axial shift.
    negative = axle["fixed_boss_center_signed_y"] - axle["pocket_from_negative_end"]
    positive = negative + axle["length"]
    dog_location_float = (axle["pocket_diameter"][1] - axle["dog_review_diameter_limits"][0]) / 2
    neg_error = tol["boss_position_pm"] + tol["pocket_from_end_pm"] + dog_location_float
    pos_error = neg_error + tol["shaft_length_pm"]
    front = axle["positive_front_eye_faces"]
    rear = axle["positive_rear_eye_faces"]
    gap_budget = sum(tol["magnetic_gap_budget"].values())
    magnetic_gap = axle["chip_near_face"] - axle["magnet_near_chip_face"]
    cap_gap = axle["chip_near_face"] - axle["cap_near_chip_face"]
    new_cap_top_delta = cap["alternative_lip"] - cap["original_lip"]
    variants = {}
    for option, shorten in (("as_v5", 0), ("short_positive_tip", axle["positive_axle_shortening_option"])):
        tip = positive - shorten
        variants[option] = {
            "length_mm": axle["length"] - shorten,
            "negative_end_mm": [negative - neg_error, negative + neg_error],
            "positive_end_mm": [tip - pos_error, tip + pos_error],
            "positive_tip_to_cup_min_mm": axle["positive_magnet_cup_near_face"] - tip - pos_error - tol["cup_position_pm"],
            "positive_rear_eye_overlap_min_mm": min(rear[1] - rear[0] - 2 * tol["eye_face_pm"], tip - pos_error - rear[0] - tol["eye_face_pm"]),
            "positive_front_eye_overlap_min_mm": front[1] - front[0] - 2 * tol["eye_face_pm"],
            "negative_boss_axle_overhang_min_mm": axle["negative_boss_outer_face"] - negative - neg_error - tol["eye_face_pm"],
            "negative_rear_eye_overlap_min_mm": 2.8 - 2 * tol["eye_face_pm"],
        }
    return {
        "axle_variants": variants,
        "positive_tip_to_cup_nominal_mm": axle["positive_magnet_cup_near_face"] - positive,
        "dog_pocket_free_axial_motion_pm_mm": dog_location_float,
        "dog_pocket_radial_entry_margin_min_mm": (axle["pocket_diameter"][0] - axle["dog_review_diameter_limits"][1]) / 2 - axle["dog_misalignment_budget"],
        "dog_point_engagement_target_mm": [.45, .60],
        "dog_point_to_pocket_bottom_min_mm": axle["pocket_depth_from_OD"][0] - .60,
        "ear_axial_gap_min_mm": rear[0] - front[1] - 2 * tol["eye_face_pm"],
        "guide_to_front_eye_nominal_mm": front[0] - 39.5,
        "stack_excludes_elastic_motion": True,
        "magnetic_gap_target_mm": [magnetic_gap - gap_budget, magnetic_gap + gap_budget],
        "cap_to_chip_min_current_mm": cap_gap - gap_budget - tol["cap_height_pm"],
        "cap_to_chip_min_alternative_mm": cap_gap - gap_budget - tol["cap_height_pm"] - new_cap_top_delta,
        "cap_wall_current_mm": (cap["original_od"] - cap["bore"]) / 2,
        "cap_wall_alternative_mm": (cap["alternative_od"] - cap["bore"]) / 2,
        "cap_nominal_bond_line_mm": (cap["bore"] - cap["cup_nominal_od"]) / 2,
    }


def drive_stack(drive, passive, inputs):
    width_min, width_max = drive["bearing_width_limits"]
    rear, front = drive["floating_bearing_faces"], drive["locating_bearing_faces"]
    gear_halfwidth = inputs["gear_width"] / 2
    gear_sides = [drive["gear_center"] - gear_halfwidth, drive["gear_center"] + gear_halfwidth]
    hub_halfwidth = drive["hub_length"] / 2
    ends = drive["ends"]
    between = [(-hub_halfwidth) - rear[1], gear_sides[0] - hub_halfwidth, front[0] - gear_sides[1]]
    spacers = [rear[0] - ends[0], *between, ends[1] - front[1]]
    passive_bearing_outer = passive["bearing_centers"][1] + width_max / 2
    # Ring width is a catalogue screening interval. The five steel spacers,
    # gear and wheel hub have proposed fabrication tolerances only.
    stack = sum(spacers) + 2 * width_max + drive["hub_length"] + inputs["gear_width"]
    parts_error = 5 * .015 + .03 + .02
    low = stack - parts_error - 2 * (width_max - width_min)
    high = stack + parts_error
    shaft = drive["shaft_length"]
    shim_target = .30
    force = 4 * .2941995 * 1000 / 4
    key_stress = {}
    for destination, dims in (("hub", drive["wheel_key"]), ("gear", drive["gear_key"])):
        b, _, length = dims
        key_stress[destination] = {
            "shear_MPa": force / (b * length),
            "average_bearing_MPa_at_0p8_engagement": force / (.8 * length),
        }
    delta_temperature = 40
    housing_and_shaft_differential_growth = (23.6 - 11.7) * 1e-6 * (front[1] - rear[0]) * delta_temperature
    passive_shoulder_span = passive["bearing_centers"][1] * 2 - width_max
    ring_thickness = .60
    ring_far_face = passive["axle_ring_thrust_faces"][1] + ring_thickness
    guide_gap = passive["guide_start_abs_y"] - ring_far_face
    return {
        "shaft_length_mm": ends[1] - ends[0], "rim_axial_capture": drive["wheel_hub_axial_capture"],
        "nominal_inner_component_spacers_mm": spacers,
        "shaft_inner_stack_nominal_mm": stack,
        "shaft_inner_stack_before_shim_mm": [low, high],
        "shaft_length_review_pm_mm": .03,
        "target_measured_stack_protrusion_over_shaft_mm": shim_target,
        "shim_to_measure_and_select_mm": [shaft - .03 + shim_target - high, shaft + .03 + shim_target - low],
        "outer_floating_running_clearance_mm": [.12, .30],
        "outer_floating_nominal_allowance_mm": [.25, .43],
        "thermal_screen_delta_C": delta_temperature,
        "differential_aluminum_housing_to_steel_shaft_growth_mm": housing_and_shaft_differential_growth,
        "locating_ring_axial_endplay_acceptance_mm": [.02, .12],
        "inner_spacer_finish_and_proof_pending": True,
        "shortest_nominal_gear_to_rail_gap_mm": between[-1],
        "gear_flange_to_rail_clearance_floor_mm": drive["drive_flange_peg_clearance_floor"],
        "passive_inner_tube_length_nominal_mm": passive_shoulder_span,
        "passive_outer_shoulder_span_review_pm_mm": .06,
        "passive_center_spacer_length_review_pm_mm": .03,
        "passive_center_spacer_to_bound_mismatch_max_mm": .09,
        "passive_outer_ring_to_bearing_shimless_gap_mm": [.4, .4 + width_max - width_min],
        "passive_outer_ring_shim_to_measure_mm": {"axial_locating_side": [.28, .50], "opposite_end": [.10, .40]},
        "passive_outer_circlip_total_axial_room_per_side_mm": passive["hub_length"] / 2 - passive_bearing_outer,
        "passive_axle_retaining_shim_nominal_mm": [abs(s) - passive_bearing_outer for s in passive["axle_ring_thrust_faces"]],
        "passive_axle_ring_to_guide_nominal_mm": guide_gap,
        "passive_ring_to_unrelieved_guide_worst_case_mm": guide_gap - .115 - .05 - .04 - .03,
        "passive_spring_guide_end_relief_depth_review_mm": .6,
        "passive_ring_to_relief_bottom_worst_case_mm": guide_gap - .115 - .05 - .04 - .03 + .6,
        "shaft_end_wall_at_thread_major_mm": 2.0,
        "shaft_end_minimum_stack_protrusion_target_mm": .20,
        "wheel_hub_OD_and_width_are_review_envelopes": True,
        "key_screen": {"torque_basis_Nm": 4 * .2941995, "cases": key_stress,
                       "excludes": ["keyway root fatigue", "starting and jam transient", "actual material and fits"]},
    }


def lock_stack(lock, stop, tol, fixed, v5_loads):
    span = 2 * fixed["lock_arm_radius"] * math.sin(math.radians(fixed["lock_angle_deg"] / 2))
    offset = lock["new_spacer_length"] - lock["old_spacer_length"]
    allowance = sum(tol[key] for key in [
        "lock_clevis_face_pm", "lock_boss_face_pm", "lock_spacer_length_pm",
        "lock_plate_flatness_and_tilt", "lock_debris_or_finish_allowance",
    ])
    radial_clearance = 70 - math.hypot(65.1 + offset, span / 4 + 4)
    force = v5_loads["force_per_stop_pin_N"]
    outer_reaction = force * 3 / 7.2
    shoulder_contact = stop["shoulder_end_y"] - stop["outer_support_start"]
    strut_force = v5_loads["strut_compression_N"]
    lock_pin_diameter = 10
    bending = strut_force * (25.8 + offset) / (math.pi * lock_pin_diameter**3 / 32)
    shear = strut_force / (math.pi * lock_pin_diameter**2 / 4)
    return {
        "old_min_clearance_mm": lock["old_clevis_clearance"] - allowance,
        "new_min_clearance_mm": lock["old_clevis_clearance"] + offset - allowance,
        "nominal_lock_max_span_mm": span,
        "adjuster_travel_mm": span - fixed["lock_min_span"],
        "nominal_boss_pipe_radial_clearance_lower_bound_mm": radial_clearance,
        "offset_lock_pin_combined_screen_MPa_with_factor4": 4 * math.hypot(bending, math.sqrt(3) * shear),
        "offset_lock_plate_gross_screen_MPa_with_factor4": 4 * strut_force * (1 / 60 + (10.6 + offset) / 60),
        "split_pin_min_shank_diametral_clearance_mm": lock["cross_hole"][0] - lock["split_pin_shank_max"],
        "cross_hole_edge_to_ear_min_mm": lock["hole_center_y"] - .05 - lock["cross_hole"][1] / 2 - (lock["ear_inner_face"] + .05),
        "cross_hole_edge_to_pin_end_min_mm": lock["pin_tip_y"] - .05 - (lock["hole_center_y"] + .05 + lock["cross_hole"][1] / 2),
        "stop_slot_diametral_clearance_mm": [stop["slot_width"][0] - stop["shoulder_diameter"][1],
                                             stop["slot_width"][1] - stop["shoulder_diameter"][0]],
        "stop_outer_smooth_support_nominal_mm": stop["shoulder_end_y"] - stop["outer_support_start"],
        "stop_outer_thread_nominal_length_mm": stop["outer_support_end"] - stop["thread_relief_end_y"],
        "stop_outer_smooth_bearing_screen_MPa_two_pins_equal_share_with_factor4": 4 * outer_reaction / (4 * shoulder_contact),
        "stop_outer_smooth_bearing_screen_MPa_one_pin_takes_total_with_factor4": 8 * outer_reaction / (4 * shoulder_contact),
        "stop_outer_thread_pullout_and_joint_shock": "open",
    }


def main():
    data = read(ROOT / "parameters.json")
    t = data["review_tolerances"]
    n = data["review_nominals"]
    f = data["frozen_design_geometry"]
    report = {
        "baseline": verify_baselines(),
        "print_geometry": verify_meshes(),
        "center": centre_stack(n["center_axle"], t, n["brass_cap"]),
        "drive_and_passive": drive_stack(n["driven"], n["passive"], f),
        "lock_and_stop": lock_stack(n["lock"], n["stop_pin"], t, f, read(V5 / "prototype_validation.json")["load_screening"]),
        "unfrozen_hardware_groups": [name for name, group in data["hardware_to_measure"].items() if any(v is None for v in group.values())],
        "manufacturing_release": False,
        "spring_loaded_release": False,
    }
    (ROOT / "tolerance_and_source_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
