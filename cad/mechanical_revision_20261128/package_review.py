"""Package validated CAD and native review drawings after a portable reopen."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
DRAWINGS = ("Sensor_PCB_Interface", "Center_Axle", "Magnet_Cap")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def stage(destination):
    sweep = read(ROOT / "motion_sweep_validation.json")
    assert sweep["passed"] and len(sweep["samples"]) == 81
    assert len(sweep["reopened_mates"]) == 95
    assert not any(row["interferences"] for row in sweep["samples"])
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "parts").mkdir()
    references = set()
    for station in ("ID140", "ID150", "ID160", "Insertion"):
        stem = "V4_Robot_" + station
        audit = read(ROOT / (stem + "_audit.json"))
        assert audit["component_count"] == 92 and not audit["interferences"]
        references.update(part["file"] for part in audit["components"])
        for suffix in (".SLDASM", "_audit.json"):
            shutil.copy2(ROOT / (stem + suffix), destination)
    for name in references:
        assert Path(name).name == name
        shutil.copy2(ROOT / "parts" / name, destination / "parts" / name)
    for name in ("README.md", "work_plan.json", "source_integrity.json", "mechanical_validation.json", "motion_sweep_validation.json",
                 "BOM_geometry.csv", "V4_Robot_Motion.SLDASM", "V4_Robot_Motion.motion.json", "V4_Robot_ID150.step",
                 "V4_Robot_ID150_joint.png", "V4_Robot_ID150_overview.png"):
        shutil.copy2(ROOT / name, destination)
    shutil.copytree(ROOT / "part_step", destination / "part_step")
    (destination / "drawing_review").mkdir()
    for name in DRAWINGS:
        folder = ROOT / "drawings" / (name + "_delivery")
        result = read(folder / (name + "_review_report.json"))
        assert result["native_validation"] == "pass" and result["review"]["status"] == "pass"
        for extension in (".SLDDRW", ".pdf"):
            shutil.copy2(folder / (name + extension), destination)
        shutil.copy2(folder / (name + "_review_report.json"), destination / "drawing_review")
    readme = (destination / "README.md").read_text(encoding="utf-8")
    for name in DRAWINGS:
        readme = readme.replace(f"drawings/{name}_delivery/{name}.pdf", name + ".pdf")
    (destination / "README.md").write_text(readme, encoding="utf-8")
    print(f"Staged {len(references)} parts, five assemblies and three review drawings")


def archive(destination):
    portability = read(destination / "portable_reopen.json")
    assert len(portability["assemblies"]) == 4 and len(portability["drawings"]) == 3
    assert portability["motion_mates"] == 95
    assert all(row["local_references"] and row["interferences"] == 0 for row in portability["assemblies"])
    assert all(row["local_references"] for row in portability["drawings"])
    files = sorted(p for p in destination.rglob("*") if p.is_file()
                   and not p.name.startswith("~$") and p.name != "manifest.json")
    manifest = {p.relative_to(destination).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    output = ROOT / "VPipeRobot_V4_Mechanics.zip"
    temporary = destination.parent / "VPipeRobot_V4_Mechanics.tmp.zip"
    with ZipFile(temporary, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in files + [manifest_path]:
            bundle.write(path, path.relative_to(destination).as_posix())
    with ZipFile(temporary) as bundle:
        assert bundle.testzip() is None
        assert all(hashlib.sha256(bundle.read(name)).hexdigest() == digest for name, digest in manifest.items())
    temporary.replace(output)
    print(output, output.stat().st_size, "bytes", len(manifest), "hashed files")


if __name__ == "__main__":
    operation, directory = sys.argv[1:]
    {"stage": stage, "archive": archive}[operation](Path(directory).resolve())
