"""Assemble the CAD inputs and screen the strengthened stop and SW7 socket."""

import argparse
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CAD = ROOT.parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def make_parameters():
    parameters = read(CAD / "v5_mechanical_preparation_20261202/parameters.json")
    for group, changes in read(ROOT / "geometry_overrides.json").items():
        parameters["review_nominals"].setdefault(group, {}).update(changes)
    return parameters


def stop_screen(stop, v5_loads):
    pin_min = stop["shoulder_diameter"][0]
    width = stop["shoulder_end_y"] - stop["outer_support_start"]
    # Two axial faces ±0.04 each and a combined 0.07 edge/nonbearing allowance.
    contact_min = width - .15
    # Existing rear-eye slot nominal Y=43.40..46.20. Permit the load
    # resultant to reach either axial edge, including its own tolerance.
    slot_low, slot_high = 43.35, 46.25
    inner_low, inner_high = 41.70, 41.90
    outer_center = (stop["outer_support_start"] + stop["shoulder_end_y"]) / 2
    outer_low, outer_high = outer_center - .20, outer_center + .20
    force = 2 * v5_loads["force_per_stop_pin_N"]
    cases = []
    for contact in (slot_low, slot_high):
        for inside in (inner_low, inner_high):
            for outside in (outer_low, outer_high):
                reaction = force * (contact - inside) / (outside - inside)
                cases.append((reaction, force - reaction))
    outer_reaction = max(x for x, _ in cases)
    max_shear = max(max(x, y) for x, y in cases)
    factor = 4
    aluminum_yield = 400
    pin_yield_required = 1000
    limit = {
        "outer_register_projected_bearing_MPa": aluminum_yield,
        "outer_register_edge_shear_MPa": aluminum_yield / math.sqrt(3),
        "bridge_root_combined_MPa": aluminum_yield,
        "clevis_base_biaxial_MPa": aluminum_yield,
        "return_leg_bending_MPa": aluminum_yield,
        "rear_slot_projected_bearing_MPa": aluminum_yield,
        "pin_combined_MPa": pin_yield_required,
    }
    # 4 mm pin, local bridge thickness 3.8, root width 11.35. Use smaller
    # section dimensions than nominal and bound pin load by the arm direction.
    worst_load = factor * outer_reaction
    shear_area = 3.65 * 11.2
    root_bending = worst_load * 8.8 / (3.65 * 11.2**2 / 6)
    root_direct = worst_load / shear_area
    pad_throat_area = 3.65 * 7.25
    pad_throat_bending = worst_load * 4.70 / (3.65 * 7.25**2 / 6)
    pad_throat_direct = worst_load / pad_throat_area
    base_bending = worst_load * (11 / (8.5 * 9.3**2 / 6) + 5.75 / (9.3 * 8.5**2 / 6))
    base_step_bending = worst_load * (5 / (7.0 * 9.3**2 / 6) + 5.75 / (9.3 * 7.0**2 / 6))
    return_bending = worst_load * 7.4 / (8.5 * 7.0**2 / 6)
    pin_moment = force * (outer_high - inner_low) / 4
    pin_bending = factor * pin_moment / (math.pi * pin_min**3 / 32)
    pin_shear = factor * max_shear / (math.pi * pin_min**2 / 4)
    # The minimum tangential ligament is at Z=+4.70, from the maximum bore edge.
    ligament_min = 4.70 - .10 - 4.13 / 2
    stresses = {
        "outer_register_projected_bearing_MPa": worst_load / (pin_min * contact_min),
        "outer_register_edge_shear_MPa": worst_load / (2 * ligament_min * 3.65),
        "bridge_root_combined_MPa": math.hypot(math.hypot(root_bending, root_direct),
                                               math.sqrt(3) * root_direct),
        "clevis_base_biaxial_MPa": max(base_bending, base_step_bending),
        "return_leg_bending_MPa": return_bending,
        "rear_slot_projected_bearing_MPa": factor * force / (pin_min * 2.70),
        "pin_combined_MPa": math.hypot(pin_bending, math.sqrt(3) * pin_shear),
    }
    # A rectangular section has maximum shear at the neutral axis and zero
    # shear at the outer bending fiber. Bound the two locations separately.
    stresses["bridge_root_combined_MPa"] = max(
        stresses["bridge_root_combined_MPa"],
        math.hypot(pad_throat_bending, pad_throat_direct),
        math.hypot(pad_throat_direct, 1.5 * math.sqrt(3) * pad_throat_direct),
    )
    thread_full_min = stop["outer_support_end"] - stop["thread_relief_end_y"] - .30
    return {
        "method": "worst single pin, simply supported beam and projected bearing, existing 2x load and 2x local multipliers",
        "single_pin_load_N": force,
        "worst_outer_reaction_N_before_factors": outer_reaction,
        "support_axial_position_budget_mm": [inner_low, inner_high, outer_low, outer_high],
        "outer_register_contact_nominal_mm": width,
        "outer_register_minimum_effective_contact_mm": contact_min,
        "rear_ear_to_pad_minimum_axial_gap_mm": stop["outer_support_start"] - 46.20 - .15,
        "thread_full_length_estimated_minimum_mm": thread_full_min,
        "thread_retention_axial_screen_N": (math.pi * 3.3 * thread_full_min / 2) * (aluminum_yield / math.sqrt(3)) / factor,
        "thread_has_no_credit_for_transverse_load": True,
        "stress_cases": {name: {"MPa": stress, "limit_MPa": limit[name], "ratio": limit[name] / stress}
                         for name, stress in stresses.items()},
        "passed_analytical_screen": all(stress < limit[name] for name, stress in stresses.items()),
        "pending": ["measured material proof stress", "tap depth and axial proof load",
                    "bridge transition fillets and stress concentration", "pin contact and impact endurance"],
    }


def socket_screen(lock, tool, v5_loads):
    plate_y = -56.8 - (lock["new_spacer_length"] - lock["old_spacer_length"])
    axis_y = tool["adjuster_axis_y"]
    boss_outer_y = -65.6
    hex_circumdiameter = 2 * (tool["socket_flats"] + .03) / math.sqrt(3)
    od_min = tool["socket_outer_diameter"] - .03
    polar = math.pi * (od_min**4 - hex_circumdiameter**4) / 32
    force = v5_loads["strut_compression_N"]
    eccentricity = 10.6 + (lock["new_spacer_length"] - lock["old_spacer_length"]) + (-61.3 - axis_y)
    recess_depth = tool["fixed_pin_seat_y"] - plate_y
    minimum_pin_bearing_thickness = lock["plate_thickness"][0] - recess_depth - .05
    return {
        "minimum_tool_to_plate_mm_including_swept_diameter_and_additional_face_axis_error":
            plate_y - axis_y - tool["socket_swept_diameter"] / 2 - .08,
        "minimum_reduced_head_through_bore_diametral_mm":
            min(tool["socket_through_bore"] - .03, tool["socket_flats"] - .03) - lock["adjuster_head_od_max"] - .03,
        "minimum_socket_wall_at_corners_mm": (od_min - hex_circumdiameter) / 2,
        "fixed_pin_head_recess_below_plate_face_mm": tool["fixed_pin_head_face_y"] - plate_y,
        "fixed_pin_counterbore_depth_mm": recess_depth,
        "minimum_fixed_pin_bearing_wall_beyond_recess_mm": minimum_pin_bearing_thickness,
        "fixed_pin_bearing_MPa_with_4x": 4 * force / (9.975 * minimum_pin_bearing_thickness),
        "socket_torsion_MPa_at_1_Nm_with_corner_factor_2": 2 * 1000 * od_min / (2 * polar),
        "minimum_material_below_M4_major_radius_mm": axis_y - boss_outer_y - 2 - .10,
        "lock_plate_gross_MPa_with_4x": 4 * force * (1 + eccentricity) / 60,
        "tool_axis_length_mm": tool["socket_length"],
        "pending": ["actual jam-nut and tool material", "handle input torque and loosening under load"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--parameters-only", action="store_true")
    args = parser.parse_args()
    config = make_parameters()
    write(ROOT / "parameters.json", config)
    if args.parameters_only:
        return
    review = config["review_nominals"]
    loads = read(CAD / "print_prototype_20261129/prototype_validation.json")["load_screening"]
    result = {"stop_bridge": stop_screen(review["stop_pin"], loads),
              "sw7": socket_screen(review["lock"], review["bridge_sw7"], loads),
              "manufacturing_release": False, "spring_loaded_release": False}
    write(ROOT / "design_screen.json", result)
    print(json.dumps(result, indent=2))
    if not result["stop_bridge"]["passed_analytical_screen"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
