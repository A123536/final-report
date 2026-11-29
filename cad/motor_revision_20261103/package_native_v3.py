"""Stage and package the validated native SolidWorks files and readback evidence."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile, ZIP_DEFLATED

BASE = Path(__file__).resolve().parent
ROOT = BASE / "native_v3"
STATIONS = ("ID140", "ID150", "ID160", "Insertion")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def stage(destination):
    result = read_json(ROOT / "native_v3_validation.json")
    assert result["nominal_geometry_pass"]
    assert result["simulation"]["trips_completed"] == result["simulation"]["corner_count"]
    assert result["simulation"]["minimum_safety"] >= 1.2
    assert result["original_baseline_hashes_unchanged"]
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "parts").mkdir()
    references = set()
    for station in STATIONS:
        prefix = f"V3_Robot_{station}"
        audit = read_json(ROOT / f"{prefix}_audit.json")
        assert not [i for i in audit["interferences"] if i["volume_mm3"] > 1e-5]
        references.update(c["file"] for c in audit["components"])
        for name in (f"{prefix}.SLDASM", f"{prefix}_audit.json"):
            shutil.copy2(ROOT / name, destination / name)
    for name in sorted(references):
        assert Path(name).name == name
        shutil.copy2(ROOT / "parts" / name, destination / "parts" / name)
    for name in ("README.md", "V3_Robot_ID150.step", "native_v3_validation.json",
                 "native_v3_simulation.csv", "native_v3_simulation.png", "gear_parameters.json"):
        shutil.copy2(ROOT / name, destination / name)
    for name in sorted(ROOT.glob("V3_Robot_ID150_view*.png")):
        shutil.copy2(name, destination / name.name)
    nominal = result["station_readback"][1]
    quantities = Counter(c["file"] for c in nominal["bom"])
    with (destination / "V3_BOM_geometry.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["SolidWorks part file", "CAD instances in ID150", "Allocated mass kg"])
        for part, qty in sorted(quantities.items()):
            mass = sum(c["allocated_mass_kg"] for c in nominal["bom"] if c["file"] == part)
            writer.writerow([part, qty, f"{mass:.6f}"])
    print(f"Staged {len(references)} referenced part files in {destination}")


def archive(destination):
    portability = read_json(destination / "portable_reopen.json")
    assert len(portability["stations"]) == len(STATIONS)
    assert all(x["references_resolved_locally"] and x["interferences_over_threshold"] == 0
               for x in portability["stations"])
    files = sorted(p for p in destination.rglob("*") if p.is_file()
                   and not p.name.startswith("~$") and p.name != "manifest.json")
    manifest = {p.relative_to(destination).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in files}
    path = destination / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    archive_path = BASE / "V型管道机器人_V3_SolidWorks整机与验证.zip"
    with ZipFile(archive_path, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in files + [path]:
            bundle.write(file, file.relative_to(destination).as_posix())
    with ZipFile(archive_path) as bundle:
        assert bundle.testzip() is None
        assert all(hashlib.sha256(bundle.read(name)).hexdigest() == digest
                   for name, digest in manifest.items())
    print(f"{archive_path} | {len(manifest)} hashed files | {archive_path.stat().st_size} bytes")


if __name__ == "__main__":
    operation, folder = sys.argv[1:]
    {"stage": stage, "archive": archive}[operation](Path(folder).resolve())
