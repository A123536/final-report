"""Validate native STL geometry and write millimetre STL/3MF print candidates."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PRINTS = {
    "V5_Rail_Cover_Print": (4, True, "PETG process candidate; non-primary-load cover; first validate one fit sample"),
    "V5_Fit_Coupon_8mm_19mm": (1, False, "print first with the intended machine/material/profile"),
    "V4_Sensor_Front_Clip_RaisedSeat": (1, True, "process qualification and support review required for the small clamp features"),
    "JointSensor_Rear_MagnetClip_Clamped_PA12": (1, True, "PA12 design baseline; qualify the actual process, supports and clamp retention"),
    "V3_Strainsleeve": (1, False, "verify actual cable diameter and cable strain relief"),
}


def read_stl(path):
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError(f"Truncated STL {path}")
    count = struct.unpack_from("<I", data, 80)[0]
    if len(data) != 84 + 50 * count:
        raise ValueError(f"Expected binary STL {path}")
    vertices, faces, index = [], [], {}
    for triangle in range(count):
        row = struct.unpack_from("<12fH", data, 84 + triangle * 50)
        face = []
        for point in (row[3:6], row[6:9], row[9:12]):
            if not all(math.isfinite(x) for x in point):
                raise ValueError("Non-finite STL coordinate")
            # Weld only within a documented 0.0001 mm quantisation for mesh topology.
            key = tuple(round(x, 4) for x in point)
            if key not in index:
                index[key] = len(vertices)
                vertices.append(tuple(point))
            face.append(index[key])
        if len(set(face)) != 3:
            raise ValueError("Degenerate triangle after 0.0001 mm vertex welding")
        faces.append(tuple(face))
    return vertices, faces


def bounds(vertices):
    return [min(v[i] for v in vertices) for i in range(3)] + [max(v[i] for v in vertices) for i in range(3)]


def volume(vertices, faces):
    total = 0.0
    for i, j, k in faces:
        a, b, c = vertices[i], vertices[j], vertices[k]
        total += (a[0] * (b[1] * c[2] - b[2] * c[1]) +
                  a[1] * (b[2] * c[0] - b[0] * c[2]) +
                  a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
    return total


def topology(vertices, faces):
    edges, direction = Counter(), Counter()
    parent = list(range(len(vertices)))
    def representative(vertex):
        while parent[vertex] != vertex:
            parent[vertex] = parent[parent[vertex]]
            vertex = parent[vertex]
        return vertex
    for face in faces:
        root = representative(face[0])
        for vertex in face[1:]:
            parent[representative(vertex)] = root
        for a, b in zip(face, face[1:] + face[:1]):
            edge = (min(a, b), max(a, b))
            edges[edge] += 1
            direction[edge] += 1 if a < b else -1
    bad = sum(count != 2 for count in edges.values())
    winding = sum(value != 0 for value in direction.values())
    signed_volume = volume(vertices, faces)
    components = len({representative(vertex) for vertex in range(len(vertices))})
    if bad or winding or signed_volume <= 0 or components != 1:
        raise ValueError(f"Invalid closed solid mesh: edges={bad}, winding={winding}, volume={signed_volume}")
    return {"vertices": len(vertices), "triangles": len(faces), "connected_components": components, "nonmanifold_edges": bad,
            "inconsistent_edges": winding, "signed_volume_mm3": signed_volume}


def normal(a, b, c):
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    length = math.sqrt(sum(x * x for x in cross))
    if length <= 1e-10:
        raise ValueError("Zero-area mesh triangle")
    return tuple(x / length for x in cross)


def write_stl(path, vertices, faces):
    with path.open("wb") as stream:
        stream.write(b"V5 print candidate; units millimetres; process qualification required".ljust(80, b" "))
        stream.write(struct.pack("<I", len(faces)))
        for i, j, k in faces:
            a, b, c = vertices[i], vertices[j], vertices[k]
            stream.write(struct.pack("<12fH", *normal(a, b, c), *a, *b, *c, 0))


def write_3mf(path, vertices, faces, name):
    ET.register_namespace("", NS)
    model = ET.Element(f"{{{NS}}}model", {"unit": "millimeter", "xml:lang": "en-US"})
    ET.SubElement(model, f"{{{NS}}}metadata", {"name": "Title"}).text = name
    resources = ET.SubElement(model, f"{{{NS}}}resources")
    obj = ET.SubElement(resources, f"{{{NS}}}object", {"id": "1", "type": "model", "name": name})
    mesh = ET.SubElement(obj, f"{{{NS}}}mesh")
    points = ET.SubElement(mesh, f"{{{NS}}}vertices")
    for point in vertices:
        ET.SubElement(points, f"{{{NS}}}vertex", {axis: f"{value:.8f}" for axis, value in zip("xyz", point)})
    triangles = ET.SubElement(mesh, f"{{{NS}}}triangles")
    for face in faces:
        ET.SubElement(triangles, f"{{{NS}}}triangle", {"v1": str(face[0]), "v2": str(face[1]), "v3": str(face[2])})
    ET.SubElement(ET.SubElement(model, f"{{{NS}}}build"), f"{{{NS}}}item", {"objectid": "1"})
    types = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with ZipFile(path, "w", ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", types)
        package.writestr("_rels/.rels", rels)
        package.writestr("3D/3dmodel.model", ET.tostring(model, encoding="utf-8", xml_declaration=True))


def read_3mf(path):
    with ZipFile(path) as package:
        if package.testzip() is not None:
            raise ValueError("Corrupt 3MF package")
        root = ET.fromstring(package.read("3D/3dmodel.model"))
        if root.attrib["unit"] != "millimeter":
            raise ValueError("3MF unit mismatch")
        vertices = [tuple(float(node.attrib[axis]) for axis in "xyz") for node in root.findall(f".//{{{NS}}}vertex")]
        faces = [tuple(int(node.attrib[axis]) for axis in ("v1", "v2", "v3")) for node in root.findall(f".//{{{NS}}}triangle")]
    return vertices, faces


def main():
    native = json.loads((ROOT / "part_geometry.json").read_text(encoding="utf-8-sig"))
    rows = {row["part"]: row for row in native["parts"]}
    output = ROOT / "print_mesh"
    output.mkdir(exist_ok=True)
    checks = []
    for name, (quantity, rotate, note) in PRINTS.items():
        source_hash = hashlib.sha256((ROOT / "parts" / (name + ".SLDPRT")).read_bytes()).hexdigest()
        if rows[name]["source_sha256"] != source_hash:
            raise ValueError(f"Native source changed after export: {name}")
        vertices, faces = read_stl(ROOT / "print_mesh_raw" / (name + ".stl"))
        check = topology(vertices, faces)
        box = bounds(vertices)
        expected = [value * 1000 for value in rows[name]["box_m"]]
        error = max(abs(a - b) for a, b in zip(box, expected))
        if error > .1:
            raise ValueError(f"Native/STL bounds mismatch {name}: {error} mm")
        volume_error = abs(check["signed_volume_mm3"] / rows[name]["volume_mm3"] - 1)
        if volume_error > .02:
            raise ValueError(f"Native/STL volume mismatch {name}: {volume_error}")
        rotation = [[1, 0, 0], [0, 0, 1], [0, -1, 0]] if rotate else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        oriented = [tuple(sum(rotation[i][j] * vertex[j] for j in range(3)) for i in range(3)) for vertex in vertices]
        minimum = bounds(oriented)[:3]
        printable = [tuple(vertex[i] - minimum[i] for i in range(3)) for vertex in oriented]
        stl, three_mf = output / (name + ".stl"), output / (name + ".3mf")
        write_stl(stl, printable, faces)
        write_3mf(three_mf, printable, faces, name)
        for path, reader in ((stl, read_stl), (three_mf, read_3mf)):
            reread, triangles = reader(path)
            topology(reread, triangles)
            if max(abs(a - b) for a, b in zip(bounds(reread), bounds(printable))) > .001:
                raise ValueError("Print-file roundtrip mismatch")
        checks.append({"part": name, "quantity": quantity, "source_sha256": source_hash, "mesh": check,
                       "native_bbox_error_mm": error, "native_volume_relative_error": volume_error,
                       "cad_to_print_rotation": rotation, "cad_to_print_translation_mm": [-x for x in minimum],
                       "print_bbox_mm": bounds(printable), "notes": note,
                       "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (stl, three_mf)}})
    result = {"status": "geometry_pass_process_qualification_pending", "units": "mm", "parts": checks,
              "unique_print_parts": len(checks), "physical_quantity_including_fit_coupon": sum(row["quantity"] for row in checks),
              "vertex_weld_quantisation_mm": .0001, "printer_profile_selected": False,
              "spring_loaded_release": False}
    (ROOT / "mesh_validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with (ROOT / "print_manifest.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["part", "quantity", "units", "print_bbox_size_mm", "process_note"])
        for row in checks:
            box = row["print_bbox_mm"]
            writer.writerow([row["part"], row["quantity"], "mm", [round(box[i + 3] - box[i], 3) for i in range(3)], row["notes"]])
    print(f"Validated {len(checks)} STL and {len(checks)} 3MF files; {result['physical_quantity_including_fit_coupon']} physical pieces")


if __name__ == "__main__":
    main()
