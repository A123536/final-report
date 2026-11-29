"""Create associated SW2026 review drawings using the project's verified workflow."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
deps = ROOT.parents[1] / ".codex_tmp/mechanical_revision_20261128/drawing_deps"
if deps.exists():
    sys.path.insert(0, str(deps))
spec = importlib.util.spec_from_file_location("v4_drawing_workflow", ROOT.parent / "mechanical_revision_20261128/create_review_drawings.py")
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


def main():
    workflow.ROOT = ROOT
    workflow.drawing_package.SolidWorksSession = workflow.AttachedSession
    workflow.drawing_package.get_com_member = workflow.current_source_member
    globals_ = workflow.drawing_api.generate_drawing_from_spec.__globals__
    original_note = globals_["add_note"]
    def spaced_note(drawing, x, y, text):
        index = round((y - .02) / .006)
        return original_note(drawing, .045, .02 + index * .01, text)
    globals_["add_note"] = spaced_note
    circle, line, dimension = workflow.circle, workflow.line, workflow.dimension

    span = 72.504622962932
    plate = workflow.specification("V5_Lock_Strut_Plate_Metal.SLDPRT", [span + 28, 14.3, 28], "1:1", [
        dimension("END_OD", "diameter", "top", 28, [220, 150], target=circle([0, -56.8, 0], 14)),
        dimension("LEFT_HOLE", "diameter", "top", 10.2, [220, 112], target=circle([0, -56.8, 0], 5.1)),
        dimension("PIN_SPAN", "linear", "top", span, [280, 98], axis="horizontal",
                  targets=[circle([0, -56.8, 0], 14), circle([span, -56.8, 0], 14)]),
    ], ["主板厚 6，中央带宽 10；两端眼外径 28。材料及公差待工程和供应商复核。",
        "右闭口槽宽 10.2，端圆心 X=64、72.5046，Z=0；左孔圆心 X=0、Z=0。",
        "主板 Y=-56.8..-50.8；调节座 X=52..56，Y=-65.1..-56.4，Z=±4。",
        "调节孔 M4×0.7 贯穿，底孔 3.3；轴线沿 X，Y=-60.8、Z=0。",
        "7075-T6 供货路线，屈服采购目标≥400 MPa；需材料证书及螺纹承载复核。"])
    cap = workflow.specification("V5_Magnet_RetainingCap_Brass.SLDPRT", [9.1, 1.65, 9.1], "5:1", [
        dimension("CAP_OD", "diameter", "top", 9.1, [320, 163], target=circle([165, 48.9, 0], 4.55)),
        dimension("CAP_OPENING", "diameter", "top", 4.8, [320, 120], target=circle([165, 50.3, 0], 2.4)),
    ], ["非铁磁黄铜候选。总高 1.65，安装内孔 8.10，顶孔 4.80。",
        "局部 Y=48.90..50.55；顶唇 0.25，壁厚 0.50。薄壁加工须供应商确认。",
        "与 OD8 磁铁杯径向胶层名义 0.05；胶种、保持力、气隙及磁场须实测。"])
    coupon = workflow.specification("V5_Fit_Coupon_8mm_19mm.SLDPRT", [124, 50, 6], "1:1", [
        dimension("COUPON_X", "overall", "front", 124, [280, 238], axis="horizontal",
                  target=line([-62, -25, 6], [62, -25, 6])),
        dimension("COUPON_Y", "overall", "front", 50, [355, 200], axis="vertical",
                  target=line([62, -25, 6], [62, 25, 6])),
        dimension("SMALLEST_HOLE", "diameter", "front", 8, [210, 205], target=circle([-44, -13, 6], 4)),
    ], ["厚 6。孔表坐标以试片中心 X=0、Y=0 为准，所有孔贯穿。",
        "两排孔 X=-44、-22、0、22、44；小孔排 Y=-13，大孔排 Y=11。",
        "小孔按 X 增大依次 8.0、8.1、8.2、8.3、8.4；大孔依次 19.0、19.1、19.2、19.3、19.4。",
        "用于实际打印机/材料/方向的配合试验；不直接指定金属轴承座加工公差。"])
    output = ROOT / "drawings"
    output.mkdir(exist_ok=True)
    results = []
    for name, drawing in (("Lock_Plate", plate), ("Magnet_Cap_Brass", cap), ("Fit_Coupon", coupon)):
        drawing["notes"][0] = "V5 试制审查图；制造定稿和实物验收待完成。"
        drawing["views"]["front"]["positionMm"] = [280, 200]
        drawing["views"]["top"]["positionMm"] = [280, 140 if name == "Magnet_Cap_Brass" else 130]
        drawing["views"]["right"]["positionMm"] = [140, 200]
        (output / (name + "_spec.json")).write_text(json.dumps(drawing, ensure_ascii=False, indent=2), encoding="utf-8")
        workflow.ACTIVE_SOURCE = Path(drawing["sourceModel"])
        result = workflow.generate_package(drawing, output / (name + "_delivery"), name + ".SLDDRW")
        results.append({"drawing": name, "result": result})
        (output / "generation_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(name, result.get("status"), result.get("message"), flush=True)


if __name__ == "__main__":
    main()
