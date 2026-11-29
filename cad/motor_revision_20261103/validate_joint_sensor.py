"""Validate native sensor readback and the added hardware's swept pipe envelope."""
from itertools import product
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parent / "native_v3_sensor"
STATIONS = ("ID140", "ID150", "ID160", "Insertion")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def pose(component):
    transform = np.array(component["transform"])
    return transform[:9].reshape(3, 3), transform[9:12] * 1000


def one(components, prefix):
    selected = [c for c in components if c["file"].startswith(prefix)]
    if len(selected) != 1:
        raise ValueError(f"{prefix}: expected one component, found {len(selected)}")
    return selected[0]


def is_sensor(c):
    return c["file"].startswith(("JointSensor_", "AS5048A_"))


def station_result(station, directory=ROOT):
    audit = read_json(directory / f"V3_Robot_{station}_audit.json")
    parts = audit["components"]
    front_rail = one(parts, "V3_Front_Opposite_Rail")
    rear_rail = one(parts, "V3_Rear_Drive_Rail")
    front = one(parts, "AS5048A_HTSP")
    rear = one(parts, "JointSensor_DiametricMagnet")
    axle = one(parts, "CenterAxle_V3_D8_SensorClearance")
    f_basis, f_origin = pose(front)
    r_basis, r_origin = pose(rear)
    for rail, prefix in ((front_rail, "AS5048A_HTSP"), (rear_rail, "JointSensor_Diametric"),
                         (front_rail, "JointSensor_Front"), (rear_rail, "JointSensor_Rear"),
                         (front_rail, "JointSensor_Custom"), (front_rail, "JointSensor_SPI")):
        mounted = one(parts, prefix)
        assert np.allclose(rail["transform"], mounted["transform"], rtol=0, atol=1e-10)
    assert np.allclose(f_basis[1], r_basis[1])
    front_axis = np.array([165, 0, 0]) @ f_basis + f_origin
    rear_axis = np.array([165, 0, 0]) @ r_basis + r_origin
    eccentricity = np.linalg.norm((front_axis - rear_axis)[[0, 2]])
    assert eccentricity < .001
    angle = math.degrees(math.acos(np.clip(np.dot(f_basis[0], r_basis[0]), -1, 1)))
    chip_box = np.array(front["local_box_m"]) * 1000
    assert np.allclose(chip_box[3:] - chip_box[:3], [6.4, 1.2, 5.1], rtol=0, atol=.001)
    assert np.allclose((chip_box[[0, 2]] + chip_box[[3, 5]]) / 2, [165, 0], rtol=0, atol=.001)
    gap = (front["box_m"][1] - rear["box_m"][4]) * 1000
    assert abs(gap - .8) < .001
    nominal_gap = gap + (1.2 - 1.0)
    assert abs(axle["box_m"][4] * 1000 - 46.25) < .001
    added = [c for c in parts if is_sensor(c)]
    assert audit["component_count"] == len(parts) == 88
    assert len(added) == 10 and all(c["fixed_component"] for c in added)
    assert len(audit["interferences"]) == 0, (station, audit["interferences"])
    radius = 70 if station == "Insertion" else int(station[2:]) / 2
    minimum_box_gap = min(radius - math.hypot(
        1000 * max(abs(c["box_m"][1]), abs(c["box_m"][4])),
        1000 * max(abs(c["box_m"][2]), abs(c["box_m"][5]))) for c in added)
    assert minimum_box_gap > 0
    return {
        "station": station, "v_angle_deg": angle,
        "nominal_air_gap_mm": nominal_gap, "chip_clearance_envelope_air_gap_mm": gap,
        "radial_axis_offset_mm": float(eccentricity),
        "sensor_part_pipe_clearance_lower_bound_mm": minimum_box_gap,
        "raw_solidworks_interferences": len(audit["interferences"]),
        "instances_with_test_pipe": audit["component_count"],
    }, parts


def sweep(parts):
    """Sweep conservative native local boxes at constant axial mounting offsets."""
    sensor = [c for c in parts if is_sensor(c)]
    rear_basis = pose(one(parts, "V3_Rear_Drive_Rail"))[0]
    minimum = (float("inf"), 0., "")
    angles = sorted([*np.linspace(107.53026122370662, 130., 226), 124.22906905120628])
    for beta in angles:
        theta = math.radians(beta / 2)
        hinge_z = 165 * math.cos(theta) / 2
        radius = max(70., math.hypot(hinge_z + 30., 14.))
        for c in sensor:
            # Screws have an axis permutation. Map their native box back to rail coordinates.
            b = np.array(c["local_box_m"]) * 1000
            is_screw = c["file"].startswith("JointSensor_M1p4")
            is_clamp = c["file"].startswith("JointSensor_M2")
            local_corners = list(product(*[(b[i], b[3 + i]) for i in range(3)]))
            rear = c["file"].startswith(("JointSensor_Rear", "JointSensor_Diametric"))
            if is_clamp:
                rear = np.allclose(pose(c)[0], rear_basis)
            for x, y, z in local_corners:
                if is_screw:
                    x, y, z = x + 159.2, z + 52.14, -y
                    # The two screws have symmetric +/-2.5 rail Z offsets.
                    z = -abs(z) - 2.5
                if is_clamp:
                    x, y, z = x + 146.75, y + (45 if rear else 42), z + 5
                world_z = hinge_z + (x - 165) * math.cos(theta) + (1 if rear else -1) * z * math.sin(theta)
                gap = radius - math.hypot(y, world_z)
                if gap < minimum[0]:
                    minimum = (gap, beta, c["file"])
    assert minimum[0] > 0, minimum
    return {"samples": len(angles), "minimum_pipe_clearance_lower_bound_mm": minimum[0],
            "limiting_v_angle_deg": minimum[1], "limiting_part": minimum[2],
            "scope": "Rigid added parts' native bounding boxes against circular pipe only"}


def mass_delta(parts):
    density = {"JointSensor_Front": 1.02, "JointSensor_Rear": 1.02, "JointSensor_Custom": 1.85,
               "JointSensor_Diametric": 7.5, "JointSensor_SPI": 2.5, "JointSensor_M1p4": 7.85,
               "JointSensor_M2": 7.85, "AS5048A_": 2.0}
    added = sum(c["volume_mm3"] * next(d for p, d in density.items() if c["file"].startswith(p)) / 1000
                for c in parts if is_sensor(c))
    removed = (math.pi * 4 ** 2 * 104 - one(parts, "CenterAxle")["volume_mm3"]) * 7.85 / 1000
    return {"added_g": added, "unloaded_axle_overhang_removed_g": removed, "net_change_g": added - removed}


def main(directory=ROOT):
    stations = [station_result(s, directory) for s in STATIONS]
    result = {"sensor": "AS5048A-HTSP", "supply_V": 3.3, "interface": "SPI2",
              "cad_results": [x[0] for x in stations], "sweep": sweep(stations[1][1]),
              "mass_budget": mass_delta(stations[1][1]),
              "status": "mechanical_model_validated_electronics_and_hardware_tests_pending"}
    (directory / "joint_sensor_validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT)
