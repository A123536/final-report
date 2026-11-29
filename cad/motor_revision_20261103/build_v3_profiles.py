"""Create the nominal V3 toothed gears and installed spring bodies in SolidWorks."""
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path.home() / ".codex/skills/solidworks-automation/scripts"))
import win32com.client
import pythoncom
from win32com.client import VARIANT
from sw_connect import get_com_member, new_document, save_document
from sw_gear import SpurGearSpec, calculate_external_spur_gear
from sw_part import sketch, sketch_circle, sketch_line, extrude_boss, _ensure_sketch_selected
from sw_review import collect_model_summary

ROOT = Path(__file__).resolve().parent / "native_v3"
PARTS = ROOT / "parts"
TEMPLATE = r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2026\templates\gb_part.prtdot"


def tooth_outline():
    spec = SpurGearSpec(1, 45, 7, involute_segments=8, tip_arc_segments=3, root_arc_segments=4)
    profile = calculate_external_spur_gear(spec)
    pitch = math.tau / 45
    base = 0.0225 * math.cos(math.radians(20))
    alpha = math.radians(20)
    half_base = pitch / 4 + math.tan(alpha) - alpha
    relief = 0.000025 / 0.0225
    for x, y in profile.outline_points_m:
        r, theta = math.hypot(x, y), math.atan2(y, x)
        center = round(theta / pitch) * pitch
        offset = theta - center
        t = math.sqrt(max(0, (r / base) ** 2 - 1))
        half = half_base - (t - math.atan(t))
        q = abs(offset)
        if q <= half:
            adjusted = q * (half - relief) / half
        else:
            adjusted = pitch / 2 - (pitch / 2 - q) * (pitch / 2 - half + relief) / (pitch / 2 - half)
        angle = center + math.copysign(adjusted, offset)
        yield r * math.cos(angle), r * math.sin(angle)


def gear(sw, name, radius, flat_x):
    path = PARTS / (name + ".SLDPRT")
    if path.exists():
        return
    model = new_document(sw, "part", TEMPLATE)
    try:
        points = list(tooth_outline())
        with sketch(model, "Front Plane") as ref:
            manager = model.SketchManager
            manager.AddToDB = True
            manager.DisplayWhenAdded = False
            try:
                for start, end in zip(points, points[1:] + points[:1]):
                    if sketch_line(model, *start, *end) is None:
                        raise RuntimeError("Gear segment failed")
                if flat_x:
                    start = math.acos(flat_x / radius)
                    bore = [(radius * math.cos(a), radius * math.sin(a)) for a in
                            (start + i * (math.tau - 2 * start) / 120 for i in range(121))]
                    for a, b in zip(bore, bore[1:] + bore[:1]):
                        if sketch_line(model, *a, *b) is None:
                            raise RuntimeError("D bore segment failed")
                elif sketch_circle(model, 0, 0, radius) is None:
                    raise RuntimeError("Wheel gear bore failed")
            finally:
                manager.AddToDB = False
                manager.DisplayWhenAdded = True
        feature = extrude_boss(model, ref, .007, direction=False, start_offset=-.0035)
        if feature is None or not model.ForceRebuild3(False):
            raise RuntimeError("Gear extrusion failed")
        feature.Name = "m1_Z45_20deg_chord_involute"
        model.MaterialPropertyValues = (0.83, 0.50, 0.17, .35, .7, .25, .25, 0, 0)
        if not save_document(model, str(path)):
            raise RuntimeError("Gear save failed")
        print("SAVED", path.name, flush=True)
    finally:
        sw.CloseDoc(get_com_member(model, "GetTitle"))


def swept_wire(sw, name, points, diameter, color, label):
    path = PARTS / (name + ".SLDPRT")
    if path.exists():
        return
    model = new_document(sw, "part", TEMPLATE)
    try:
        manager = model.SketchManager
        before = {item["name"] for item in collect_model_summary(model)["features"]}
        manager.Insert3DSketch(True)
        if hasattr(manager, "_FlagAsMethod"):
            manager._FlagAsMethod("CreateSpline")
        spline = manager.CreateSpline(VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8,
                                              [v / 1000 for p in points for v in p]))
        manager.Insert3DSketch(True)
        created = [item["name"] for item in collect_model_summary(model)["features"]
                   if item["type"] == "3DProfileFeature" and item["name"] not in before]
        if len(created) != 1:
            raise RuntimeError("Could not locate 3D path")
        ref = model.FeatureByName(created[0])
        if spline is None or not ref.Select2(False, 4):
            raise RuntimeError("Wire path failed")
        feature = model.FeatureManager.InsertProtrusionSwept4(
            False, False, 0, False, False, 0, 0, False, 0., 0., 0, 0,
            True, False, True, 0., False, True, diameter / 1000, 0)
        if feature is None or not model.ForceRebuild3(False):
            raise RuntimeError("Wire sweep failed")
        feature.Name = label
        model.MaterialPropertyValues = (*color, .35, .7, .25, .25, 0, 0)
        if not save_document(model, str(path)):
            raise RuntimeError("Wire save failed")
        print("SAVED", path.name, flush=True)
    finally:
        sw.CloseDoc(get_com_member(model, "GetTitle"))


def spring(sw, station, opening, clockwise):
    from resolve_traction import spring_shape
    name = "SpringSeated_" + station + ("_L" if clockwise else "_R")
    shape = spring_shape(opening + 20, rate_each=.022)
    turns = shape["active_turns"] + (opening + 20) / 360
    radius = (shape["outer_diameter_loaded_mm"] - 3) / 2
    rise = 3.08 * turns
    sign = -1 if clockwise else 1
    start = -math.pi / 2
    # Match the two tangent endpoints to the arm rays in installed coordinates.
    residual = opening - 360 * (turns - 7)
    tail_length = radius * math.tan(math.radians(residual / 2))

    def point(t):
        theta = start + sign * math.tau * t
        return (radius * math.cos(theta), radius * math.sin(theta), 3.08 * t)

    # Smooth tangential straight ends on the sampled installed coil.
    count = math.ceil(turns * 32)
    points = [point(turns * i / count) for i in range(count + 1)]
    for at_start in (True, False):
        t = 0 if at_start else turns
        q = point(t)
        theta = start + sign * math.tau * t
        tangent = (-sign * radius * math.tau * math.sin(theta),
                   sign * radius * math.tau * math.cos(theta), 3.08)
        unit = math.hypot(*tangent)
        tail = [tuple(v + d / unit * length * (-1 if at_start else 1)
                      for v, d in zip(q, tangent)) for length in
                (tail_length / 3, 2 * tail_length / 3, tail_length)]
        points = list(reversed(tail)) + points if at_start else points + tail
    swept_wire(sw, name, points, 3., (.64, .31, .71), "Installed_Coil_And_Tangent_Legs")


def harnesses(sw, station, opening):
    rad = 165 * math.cos(math.radians(opening / 2)) / 2
    half = math.sqrt(165 ** 2 - (2 * rad) ** 2)
    ux, uz = half / 165, 2 * rad / 165
    for y, name, color in [(-1.7, "Power", (.78, .20, .16)), (1.7, "Signal", (.20, .65, .38))]:
        approach = [(130, 1), (132.4, 1), (133.5, -3), (134.7, -9), (136.5, -17)]
        if station == "ID160":
            approach.append((137, -22))
        left = [(-half + ux * a - uz * n, y, -rad + uz * a + ux * n)
                for a, n in approach]
        wide = station == "ID160"
        middle = ([(-15, y, rad - 38), (0, y, rad - 40), (15, y, rad - 38)] if wide else
                  [(-18, y, rad - 32), (0, y, rad - 38), (18, y, rad - 32)])
        right = [(-x, v, z) for x, v, z in reversed(left)]
        tag = "LoopClear2_" if wide else "LoopClear_"
        swept_wire(sw, "V3_" + name + tag + station, left + middle + right, 2.2, color, name + "_Service_Loop")
    swept_wire(sw, "V3_Motor_Lead", [(44,0,1),(41,0,1),(38,-4,3),(34,-17,12),
                (28,-32,18),(15,-44,25),(4,-45,33)], 3.0, (.77,.24,.14), "Motor_Lead")


def main():
    PARTS.mkdir(parents=True, exist_ok=True)
    sw = win32com.client.Dispatch("SldWorks.Application.34")
    sw.Visible = True
    sw.UserControl = True
    gear(sw, "Gear45_Motor_D6D_Centered", .00304, .00254)
    gear(sw, "Gear45_Wheel_D8D_Centered", .00404, .00354)
    (ROOT / "gear_parameters.json").write_text(json.dumps({
        "module_mm": 1, "teeth": 45, "pressure_angle_deg": 20, "width_mm": 7,
        "center_distance_mm": 45, "target_total_pitch_backlash_mm": .10,
        "flanks": "Sampled involute chords. Root form and tolerances require process review.",
    }, indent=2), encoding="utf-8")
    stations = {"ID140": (140, None), "ID150": (150, None),
                "ID160": (160, None), "Insertion": (140, 130)}
    for station, (pipe, fixed) in stations.items():
        radial = math.sqrt((pipe / 2) ** 2 - 14 ** 2) - 30
        opening = fixed or math.degrees(2 * math.acos(2 * radial / 165))
        for clockwise in (True, False):
            spring(sw, station, opening, clockwise)
        harnesses(sw, station, opening)


if __name__ == "__main__":
    main()
