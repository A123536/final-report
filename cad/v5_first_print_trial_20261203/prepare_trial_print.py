"""Pack and verify printable 1:1 parts from audited SolidWorks STL exports."""

import argparse
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "print_prototype_20261129/prepare_print_meshes.py"
spec = importlib.util.spec_from_file_location("v5_mesh", SOURCE)
mesh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mesh)

# Plate group, copies, vertical source axes, and support settings.
PARTS = {
    "C01_8mm_19mm_Hole_Coupon": ("01_Coupons", 1, ("+z",), False),
    "C02_4mm_10mm_Hole_Coupon": ("01_Coupons", 1, ("+z",), False),
    "H01_Front_Drive_Arm_Hinge_Coupon": ("02_Hinge", 1, ("+y", "-y"), True),
    "H02_Front_Opposite_Arm_Hinge_Coupon": ("02_Hinge", 1, ("+y", "-y"), True),
    "H03_Rear_Drive_Arm_Hinge_Coupon": ("02_Hinge", 1, ("+y", "-y"), True),
    "H04_Rear_Opposite_Arm_Hinge_Coupon": ("02_Hinge", 1, ("+y", "-y"), True),
    "H05_Centre_Width_Sleeve": ("03_Lock", 1, ("+z",), False),
    "P10_Lock_Strut": ("03_Lock", 1, ("-y",), True),
    "P11_Fixed_Lock_Pin": ("03_Lock", 1, ("+y",), True),
    "P12_Sliding_Lock_Pin": ("03_Lock", 1, ("+y",), True),
    "P13_Lock_Spacer": ("03_Lock", 2, ("+y",), False),
    "P07_Centre_Spacer": ("03_Lock", 2, ("+z",), False),
    "P08_Axle_Shim_6": ("03_Lock", 2, ("+z",), False),
    "P08_Axle_Shim_9": ("03_Lock", 2, ("+z",), False),
    "P08_Axle_Shim_12": ("03_Lock", 2, ("+z",), False),
    "P01_Front_Drive_Arm": ("04_Full_Arms", 1, ("+y", "-y"), True),
    "P02_Front_Opposite_Arm": ("04_Full_Arms", 1, ("+y", "-y"), True),
    "P03_Rear_Drive_Arm": ("04_Full_Arms", 1, ("+y", "-y"), True),
    "P04_Rear_Opposite_Arm": ("04_Full_Arms", 1, ("+y", "-y"), True),
    "P05_Drive_Wheel": ("05_Wheels", 2, ("+z",), True),
    "P06_Centre_Wheel": ("05_Wheels", 1, ("+z",), False),
    "P09_Gear_Side_Spacer": ("05_Wheels", 2, ("+z",), False),
    "P09_Opposite_Spacer": ("05_Wheels", 2, ("+z",), False),
    "R150_Pipe_Throat_Gauge": ("06_Gauge_ID150", 1, ("+z",), False),
    "R140_Pipe_Throat_Gauge": ("07_Gauge_ID140", 1, ("+z",), False),
    "R160_Pipe_Throat_Gauge": ("08_Gauge_ID160", 1, ("+z",), False),
    "G01_Motor_Gear_45T": ("09_Gear_Bench", 1, ("+z",), False),
    "G02_Wheel_Gear_45T": ("09_Gear_Bench", 1, ("+z",), False),
    "G03_45mm_Gear_Bench": ("09_Gear_Bench", 1, ("+z",), False),
    "A01_Rail_Cover": ("10_Accessories", 4, ("-y",), False),
    "A02_Sensor_Front_Clip": ("10_Accessories", 1, ("-y",), True),
    "A03_Sensor_Rear_Clip": ("10_Accessories", 1, ("-y",), True),
    "A04_Cable_Sleeve": ("10_Accessories", 1, ("+z",), False),
    "A05_Cable_Saddle": ("10_Accessories", 1, ("-y", "+y"), True),
    "A06_SPI_Clip": ("10_Accessories", 2, ("+y", "-y"), False),
}
SIZE, EDGE, GAP = 220, 7, 10
USABLE = SIZE - 2 * EDGE
AXES = {"+z": (1, 2, 3), "+y": (1, -3, 2), "-y": (1, 3, -2)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shifted(vertices):
    lo = mesh.bounds(vertices)[:3]
    return [tuple(value - base for value, base in zip(point, lo)) for point in vertices]


def orient(vertices, faces, allowed):
    selected = None
    for up in allowed:
        axes = AXES[up]
        points = shifted([tuple(v[abs(i) - 1] * (1 if i > 0 else -1) for i in axes) for v in vertices])
        contact = 0
        for face in faces:
            a, b, c = [points[i] for i in face]
            if max(a[2], b[2], c[2]) < .10:
                contact += abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2
        size = mesh.bounds(points)[3:]
        angles = [0] if max(size[:2]) <= USABLE else range(1, 180)
        for angle in angles:
            cs, sn = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            raw = [(x * cs - y * sn, x * sn + y * cs, z) for x, y, z in points]
            bounds = mesh.bounds(raw)
            extent = [bounds[i + 3] - bounds[i] for i in range(3)]
            priority = (max(extent[:2]) > USABLE, -contact, max(extent[:2]))
            if selected is None or priority < selected[0]:
                selected = priority, up, angle, extent, raw
    priority, up, angle, extent, vertices = selected
    if priority[0]:
        raise ValueError(f"Cannot fit a 220 mm bed with 7 mm edges: {extent}")
    return shifted(vertices), {"up": up, "rotation_deg": angle, "size_mm": extent, "bed_contact_mm2": -priority[1]}


def pack(items):
    beds = []
    for name, sx, sy in sorted(items, key=lambda item: (-item[2], -item[1], item[0])):
        for bed in beds:
            choices = [row for row in bed["shelves"] if sx <= SIZE - EDGE - row["x"] and sy <= row["height"]]
            if choices:
                row = choices[0]
                break
            y = bed["next_y"]
            if y + sy <= SIZE - EDGE:
                row = {"x": EDGE, "y": y, "height": sy}
                bed["shelves"].append(row)
                bed["next_y"] += sy + GAP
                break
        else:
            row = {"x": EDGE, "y": EDGE, "height": sy}
            bed = {"shelves": [row], "next_y": EDGE + sy + GAP, "parts": []}
            beds.append(bed)
        bed["parts"].append({"part": name, "x": row["x"], "y": row["y"], "width": sx, "depth": sy})
        row["x"] += sx + GAP
    return [bed["parts"] for bed in beds]


def write_plate(output, placements, individual):
    ET.register_namespace("", mesh.NS)

    def tag(name):
        return f"{{{mesh.NS}}}{name}"

    root = ET.Element(tag("model"), {"unit": "millimeter", "xml:lang": "en-US"})
    ET.SubElement(root, tag("metadata"), {"name": "Title"}).text = output.stem
    resources = ET.SubElement(root, tag("resources"))
    build = ET.SubElement(root, tag("build"))
    ids = {}
    entries = {}
    for place in placements:
        name = place["part"]
        if name not in ids:
            with ZipFile(individual / (name + ".3mf")) as z:
                obj = copy.deepcopy(ET.fromstring(z.read("3D/3dmodel.model")).find(".//" + tag("object")))
                entries = {entry: z.read(entry) for entry in ("[Content_Types].xml", "_rels/.rels")}
            ids[name] = str(len(ids) + 1)
            obj.set("id", ids[name])
            resources.append(obj)
        ET.SubElement(build, tag("item"), {"objectid": ids[name], "transform":
                      f"1 0 0 0 1 0 0 0 1 {place['x']:.6f} {place['y']:.6f} 0"})
    with ZipFile(output, "w", ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
        z.writestr("3D/3dmodel.model", ET.tostring(root, encoding="utf-8", xml_declaration=True))
    with ZipFile(output) as z:
        assert z.testzip() is None
        saved = ET.fromstring(z.read("3D/3dmodel.model"))
        assert saved.get("unit") == "millimeter"
        assert len(saved.findall(".//" + tag("item"))) == len(placements)
    for i, p in enumerate(placements):
        assert min(p["x"], p["y"]) >= EDGE - 1e-6
        assert max(p["x"] + p["width"], p["y"] + p["depth"]) <= SIZE - EDGE + 1e-6
        for other in placements[:i]:
            assert (p["x"] >= other["x"] + other["width"] + GAP - 1e-6 or
                    other["x"] >= p["x"] + p["width"] + GAP - 1e-6 or
                    p["y"] >= other["y"] + other["depth"] + GAP - 1e-6 or
                    other["y"] >= p["y"] + p["depth"] + GAP - 1e-6)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=Path)
    parser.add_argument("output", type=Path, default=ROOT, nargs="?")
    args = parser.parse_args()
    stage, output = args.stage, args.output
    individual = output / "parts"
    plates = output / "plates_220mm"
    individual.mkdir(parents=True, exist_ok=True)
    plates.mkdir(parents=True, exist_ok=True)
    native = {row["part"]: row for row in json.loads((stage / "part_geometry.json").read_text(encoding="utf-8-sig"))["parts"]}
    groups = {}
    rows = []
    for name, (group, quantity, up, supports) in PARTS.items():
        source = stage / "print_mesh_raw" / (name + ".stl")
        vertices, faces = mesh.read_stl(source)
        topology = mesh.topology(vertices, faces)
        part = native[name]
        if part["volume_mm3"] > 0 and abs(topology["signed_volume_mm3"] / part["volume_mm3"] - 1) > .02:
            raise ValueError(f"Mesh volume differs from CAD: {name}")
        oriented, placement = orient(vertices, faces, up)
        stl, three = individual / (name + ".stl"), individual / (name + ".3mf")
        mesh.write_stl(stl, oriented, faces)
        mesh.write_3mf(three, oriented, faces, name)
        for path, readback in ((stl, mesh.read_stl), (three, mesh.read_3mf)):
            result = mesh.topology(*readback(path))
            assert abs(result["signed_volume_mm3"] / topology["signed_volume_mm3"] - 1) < .0005, name
        width, depth, _ = placement["size_mm"]
        groups.setdefault((group, supports), []).extend((name, width, depth) for _ in range(quantity))
        rows.append({"part": name, "group": group, "quantity": quantity, "supports": supports, "orientation": placement,
                     "topology": topology, "source_cad_sha256": part["source_sha256"],
                     "file_sha256": {stl.name: digest(stl), three.name: digest(three)}})
    plate_rows = []
    for (group, supports), items in sorted(groups.items()):
        for index, positions in enumerate(pack(items), 1):
            name = f"{group}_{'support' if supports else 'plain'}_{index:02d}.3mf"
            path = plates / name
            write_plate(path, positions, individual)
            plate_rows.append({"file": name, "supports": supports, "sha256": digest(path), "placements": positions})
    report = {"bed_mm": [SIZE, SIZE], "bed_edge_mm": EDGE, "between_models_mm": GAP,
              "mesh_formats_passed": 2 * len(rows), "parts": rows, "plates": plate_rows}
    (output / "print_manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(rows)} unique parts, {2 * len(rows)} mesh files and {len(plate_rows)} packed plates")


if __name__ == "__main__":
    main()
