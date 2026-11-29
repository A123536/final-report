"""Generate associated native review drawings with explicit geometric targets."""
import json
from pathlib import Path
import sys

SKILL = Path("D:/CodexData/Home/skills/solidworks-automation")
sys.path.insert(0, str(SKILL))
from scripts.sw_drawing_package import generate_package
import scripts.sw_drawing_package as drawing_package
import scripts.sw_drawing as drawing_api
from scripts.sw_session import SolidWorksSession
from scripts.sw_connect import get_com_member
from scripts.sw_process import solidworks_processes
from win32com.client import Dispatch

ROOT = Path(__file__).resolve().parent
ACTIVE_SOURCE = None


def current_source_member(obj, member, *args, **kwargs):
    try:
        return get_com_member(obj, member, *args, **kwargs)
    except AttributeError:
        if member != "GetSaveFlag" or ACTIVE_SOURCE is None:
            raise
        app = Dispatch("SldWorks.Application.34")
        current = get_com_member(app, "GetOpenDocumentByName", str(ACTIVE_SOURCE))
        if current is None:
            raise RuntimeError("Source document is no longer loaded")
        return get_com_member(current, "GetSaveFlag")


class AttachedSession(SolidWorksSession):
    """Use the already verified COM instance when its ROT entry is unavailable."""
    def __init__(self, version=None, visible=True, **kwargs):
        before = solidworks_processes()
        if not before:
            raise RuntimeError("An existing SolidWorks instance is required")
        self.sw = Dispatch("SldWorks.Application.34")
        process_id = int(get_com_member(self.sw, "GetProcessID"))
        if process_id not in before or not str(get_com_member(self.sw, "RevisionNumber")).startswith("34."):
            raise RuntimeError("Unexpected SolidWorks instance")
        self.model = get_com_member(self.sw, "ActiveDoc")
        self.connection_info = {"started_by_cad_studio": False, "process_id": process_id,
                                "actual_version": 2026, "actual_revision": get_com_member(self.sw, "RevisionNumber")}
        self.max_documents = 8
        self._owned_documents = []


def circle(center, radius):
    return {"kind": "circle", "centerMm": center, "radiusMm": radius}


def line(start, end):
    return {"kind": "line", "startMm": start, "endMm": end}


def dimension(identifier, kind, view, value, position, **fields):
    return {"id": identifier, "kind": kind, "view": view, "valueMm": value,
            "positionMm": position, **fields}


def specification(filename, size, scale, dimensions, notes):
    return {
        "schemaVersion": "1.0", "sourceModel": str(ROOT / "parts" / filename),
        "documentType": "part", "standard": "GB_T", "projection": "first_angle",
        "paperSize": "A3", "modelSizeMm": size, "scale": scale,
        "templateCandidates": [
            "C:/ProgramData/SOLIDWORKS/SOLIDWORKS 2026/lang/Chinese-Simplified/sheetformat/a3 - gb.slddrt",
            "C:/ProgramData/SOLIDWORKS/SOLIDWORKS 2026/lang/english/sheetformat/a3 - gb.slddrt"
        ],
        "views": {"front": {"positionMm": [280, 190]},
                  "top": {"positionMm": [280, 95]},
                  "right": {"positionMm": [140, 190]}},
        "insertModelDimensions": False, "requiredDimensions": dimensions,
        "notes": ["V4 试制设计审查图；工程复核后定稿。"] + notes,
        "outputs": {"slddrw": True, "pdf": True, "bmp": True, "report": True},
    }


def main():
    global ACTIVE_SOURCE
    drawing_package.SolidWorksSession = AttachedSession
    drawing_package.get_com_member = current_source_member
    workflow = drawing_api.generate_drawing_from_spec.__globals__
    original_note = workflow["add_note"]
    def spaced_note(drawing, x, y, text):
        index = round((y - .02) / .006)
        return original_note(drawing, .045, .02 + index * .01, text)
    workflow["add_note"] = spaced_note
    board_top = lambda x, z: circle([x, 52.15, z], .775)
    board = specification("JointSensor_CustomPCB_12x8x0p8.SLDPRT", [12, .8, 8], "5:1", [
        dimension("BOARD_X", "overall", "top", 12, [280, 65], axis="horizontal",
                  target=line([157.5, 52.15, 4], [169.5, 52.15, 4])),
        dimension("BOARD_Z", "overall", "top", 8, [325, 95], axis="vertical",
                  target=line([169.5, 52.15, -4], [169.5, 52.15, 4])),
        dimension("HOLES", "diameter", "top", 1.55, [315, 120], prefix="2X ",
                  target=board_top(159.2, 2.5)),
        dimension("PITCH_Z", "linear", "top", 5, [310, 95], axis="vertical",
                  targets=[board_top(159.2, -2.5), board_top(159.2, 2.5)]),
        dimension("HOLE_X", "linear", "top", 1.7, [255, 130], axis="horizontal",
                  targets=[line([157.5, 52.15, -4], [157.5, 52.15, 4]), board_top(159.2, 2.5)]),
    ], ["板厚 0.80 mm。两孔中心局部坐标 X=159.20，Z=±2.50 mm。",
        "芯片感应中心 X=165.00，Z=0；PCB 左边 X=157.50，故感应中心距左边 7.50 mm。",
        "用于板框和机械对位；焊盘、走线和铜皮由实际 PCB 工程完成。"])
    shaft = specification("V4_CenterAxle_D8_L98p25_LocatingPocket.SLDPRT", [8, 8, 98.25], "1:1", [
        dimension("SHAFT_D", "diameter", "front", 8, [300, 205],
                  target=circle([0, 0, 52], 4)),
        dimension("SHAFT_L", "overall", "right", 98.25, [140, 173], axis="horizontal",
                  targets=[circle([0, 0, -46.25], 4), circle([0, 0, 52], 4)]),
    ], ["轴长 98.25 mm；配合轴径及直线度待按实物轴承/铰耳确定。",
        "孔位表 H1：数量 1，φ2.10，负 X 侧径向钻入，OD 极点至孔底 1.25 mm。",
        "H1 轴线 Z=48.20、Y=0，距 Z=52 端面 3.80 mm；与实际 M3 圆柱端紧定螺钉配钻。",
        "轴材料及防腐处理待载荷与供应商复核。"])
    cap = specification("V4_Magnet_RetainingCap_PA12.SLDPRT", [9.1, 1.65, 9.1], "5:1", [
        dimension("CAP_OD", "diameter", "top", 9.1, [320, 118],
                  target=circle([165, 48.9, 0], 4.55)),
        dimension("CAP_OPENING", "diameter", "top", 4.8, [320, 75],
                  target=circle([165, 50.3, 0], 2.4)),
    ], ["PA12。总高 1.65 mm，安装内孔 φ8.10，顶面开口 φ4.80。",
        "局部轴向范围 Y=48.90..50.55，顶唇厚 0.25 mm。",
        "与原磁铁杯 OD8 留径向胶层 0.05 mm；胶种、粘接工艺和拉脱试验待确认。"])
    output = ROOT / "drawings"
    output.mkdir(exist_ok=True)
    shaft["views"]["front"]["positionMm"] = [280, 200]
    shaft["views"]["right"]["positionMm"] = [140, 200]
    shaft["views"]["top"]["positionMm"] = [280, 130]
    for row in shaft["requiredDimensions"]:
        row["positionMm"] = {
            "SHAFT_D": [300, 220], "SHAFT_L": [140, 172],
            "POCKET_D": [205, 225], "POCKET_END": [197, 184],
        }[row["id"]]
    for spec in (board, cap):
        spec["views"]["top"]["positionMm"] = [280, 140]
        for row in spec["requiredDimensions"]:
            if row["view"] == "top":
                row["positionMm"][1] += 45
    results = []
    for name, spec in (("Sensor_PCB_Interface", board), ("Center_Axle", shaft), ("Magnet_Cap", cap)):
        (output / (name + "_spec.json")).write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        ACTIVE_SOURCE = Path(spec["sourceModel"])
        result = generate_package(spec, output / (name + "_delivery"), name + ".SLDDRW")
        results.append({"drawing": name, "result": result})
        (output / "generation_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(name, result.get("status"), result.get("message"), flush=True)


if __name__ == "__main__":
    main()
