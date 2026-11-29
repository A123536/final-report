"""Stage a relocatable review package, then finalize after native reopen validation."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
STAGE = REPO / ".codex_tmp/print_prototype_20261129/delivery"
CAD = STAGE / "cad" / ROOT.name


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def stage():
    if STAGE.exists():
        raise RuntimeError("Staging folder already exists; preserve it under a new name before restaging")
    STAGE.mkdir(parents=True)
    for path in ROOT.iterdir():
        if path.is_file() and path.suffix.lower() in (".sldasm", ".json", ".md", ".csv", ".step", ".png", ".py"):
            if path.name not in ("package_validation.json", "portable_native_validation.json"):
                copy(path, CAD / path.name)
    for directory in ("print_mesh", "print_mesh_raw", "drawings"):
        for path in (ROOT / directory).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                copy(path, CAD / path.relative_to(ROOT))
    for row in read(ROOT / "part_geometry.json")["parts"]:
        path = ROOT / "part_step" / (row["part"] + ".step")
        copy(path, CAD / "part_step" / path.name)
    sources = ("GenerateSolidWorksConcept", "BuildV3Assembly", "AddV3JointSensor", "RefineV4Mechanics",
               "BuildPrintPrototype", "AuditV3Assembly", "BuildV4Motion", "VerifyV4Motion",
               "PublishPrintPrototype", "VerifyPrototypePackage")
    for name in sources:
        copy(ROOT.parent / "solidworks" / (name + ".cs"), STAGE / "cad/solidworks" / (name + ".cs"))
    copy(ROOT.parent / "motor_revision_20261103/build_v3_profiles.py",
         STAGE / "cad/motor_revision_20261103/build_v3_profiles.py")
    firmware = REPO / "firmware/Final_project5"
    for path in firmware.rglob("*"):
        relative = path.relative_to(firmware)
        if path.is_file() and not any(part in ("build", "__pycache__", ".git", ".vscode", ".settings") for part in relative.parts) and path.suffix.lower() != ".zip":
            copy(path, STAGE / "firmware/Final_project5" / relative)
    copy(REPO / "design/整机接线手册.md", STAGE / "design/整机接线手册.md")
    (STAGE / "START_HERE.md").write_text(
        "# V5 低速样机审查包\n\n"
        "先阅读 [交付说明](cad/print_prototype_20261129/README.md)，"
        "再查看 [打印说明](cad/print_prototype_20261129/print_instructions.md) 和 "
        "[台架固件](firmware/Final_project5/README.md)。\n\n"
        "原生 CAD 需整包解压并保留 parts；以本包活动 BOM 和 V5 参数区分抑制的外置板卡及历史参考零件。"
        "制造定稿、打印工艺、实物承载和板端试验仍待完成。\n\n"
        "MANIFEST.sha256.json 校验包内字节；portable_native_validation.json 记录独立目录重开和配合持久性。"
        "旧起点的 source_integrity.json 仅在原仓库核验；生成工具还依赖已安装的 SolidWorks 技能及原仓库辅助文件。\n",
        encoding="utf-8")
    print(CAD)


def archive(output, base, files):
    manifest = {path.relative_to(base).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=7) as package:
        for path in files:
            package.write(path, path.relative_to(base).as_posix())
        package.writestr("MANIFEST.sha256.json", json.dumps(manifest, indent=2) + "\n")
    with ZipFile(output) as package:
        assert package.testzip() is None
        for name, digest in manifest.items():
            assert hashlib.sha256(package.read(name)).hexdigest() == digest
    return {"file": output.name, "entries_excluding_manifest": len(manifest), "size_bytes": output.stat().st_size,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "crc_and_all_entry_sha256_passed": True}


def finalize():
    portable = read(CAD / "portable_native_validation.json")
    assert portable["passed"] and len(portable["files"]) == 18
    for row in portable["files"]:
        assert row["local_references"] and row["reopened_rebuild_passed"]
        file = Path(row["file"])
        if file.stem in ("V5_Robot_ID140", "V5_Robot_ID150", "V5_Robot_ID160", "V5_Robot_Insertion"):
            original = read(ROOT / (file.stem + "_audit.json"))["components"]
            expected = {part["name"]: part for part in original}
            assert len(expected) == len(row["active_components"])
            for component in row["active_components"]:
                match = expected[component["name"]]
                assert match["file"] == component["file"]
                assert max(abs(a - b) for a, b in zip(match["transform"], component["transform"])) < 1e-8
    part_files = list((CAD / "parts").glob("*.SLDPRT"))
    for path in part_files:
        assert path.read_bytes() == (ROOT / "parts" / path.name).read_bytes(), path
    for row in read(ROOT / "mesh_validation.json")["parts"]:
        assert hashlib.sha256((CAD / "parts" / (row["part"] + ".SLDPRT")).read_bytes()).hexdigest() == row["source_sha256"]
    # Relocated assemblies have new binary hashes; record them separately from source evidence.
    portable["original_parts_unchanged"] = True
    portable["four_fixed_pose_transforms_match_source_audits"] = True
    portable["relocated_native_sha256"] = {
        path.relative_to(CAD).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in [*CAD.glob("*.SLDASM"), *(CAD / "drawings").rglob("*.SLDDRW")]}
    (CAD / "portable_native_validation.json").write_text(json.dumps(portable, indent=2) + "\n", encoding="utf-8")
    copy(CAD / "portable_native_validation.json", ROOT / "portable_native_validation.json")
    unpacked_path = CAD / "unpacked_native_validation.json"
    unpacked = read(unpacked_path) if unpacked_path.exists() else None
    if unpacked:
        assert unpacked["passed"] and len(unpacked["files"]) == 18
        assert unpacked["original_staging_path_unavailable"] and unpacked["reference_rewriting_used"] is False
        for relative, digest in unpacked["tested_native_sha256"].items():
            assert hashlib.sha256((CAD / relative).read_bytes()).hexdigest() == digest
    packages = []
    packages.append(archive(ROOT / "VPipeRobot_V5_Prototype.zip", STAGE, sorted(path for path in STAGE.rglob("*") if path.is_file())))
    print_files = [*(CAD / "print_mesh").glob("*"), CAD / "print_manifest.csv", CAD / "mesh_validation.json",
                   CAD / "print_instructions.md", CAD / "commissioning.md", CAD / "physical_interfaces.csv",
                   CAD / "commissioning_record.csv", CAD / "manufacturing_targets.md"]
    packages.append(archive(ROOT / "VPipeRobot_V5_PrintFit.zip", CAD, sorted(print_files)))
    firmware = STAGE / "firmware/Final_project5"
    packages.append(archive(REPO / "firmware/Final_project5/artifacts/Final_project5_BenchCandidate.zip",
                            firmware, sorted(path for path in firmware.rglob("*") if path.is_file())))
    report = {"status": "portable_review_packages_verified", "native_files_reopened": 18,
              "original_parts_unchanged": True, "fixed_pose_transforms_unchanged": True,
              "unpacked_native_files_reopened_without_reference_rewriting": 18 if unpacked else None,
              "packages": packages, "manufacturing_release": False, "hardware_tested": False}
    (ROOT / "package_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stage", "finalize"))
    parser.add_argument("--stage-root", type=Path, default=STAGE)
    arguments = parser.parse_args()
    STAGE = arguments.stage_root.resolve()
    CAD = STAGE / "cad" / ROOT.name
    stage() if arguments.mode == "stage" else finalize()
