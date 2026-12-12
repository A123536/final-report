"""Generate associated SolidWorks 2026 and PDF manufacturing review drawings."""

import argparse
import importlib.util
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
WORKFLOW = ROOT.parent / "mechanical_revision_20261128/create_review_drawings.py"
module_spec = importlib.util.spec_from_file_location("v4_drawing_workflow", WORKFLOW)
workflow = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(workflow)


def diameter(identifier, view, centre, value, position):
    return workflow.dimension(identifier, "diameter", view, value, position,
                              target=workflow.circle(centre, value / 2))


def axial(identifier, value, centres, radii, position):
    return workflow.dimension(identifier, "overall", "right", value, position, axis="horizontal",
                              targets=[workflow.circle(c, r) for c, r in zip(centres, radii, strict=True)])


def options():
    specifications = {}

    def add(name, size, scale, dimensions, notes):
        for dimension in dimensions:
            if dimension["view"] == "top":
                dimension["positionMm"][1] += 35
        spec = workflow.specification(name + ".SLDPRT", size, scale, dimensions, notes)
        spec["sourceModel"] = "parts/" + name + ".SLDPRT"
        spec["notes"][0] = name + "  |  V5 制造审查图  |  mm"
        punctuation = str.maketrans({"Ø": "φ", "−": "-", "–": "-", "—": "-", "～": "-", "；": "。"})
        spec["notes"] = [text.translate(punctuation) for text in spec["notes"]]
        spec["views"] = {"front": {"positionMm": [270, 209]}, "top": {"positionMm": [270, 135]},
                         "right": {"positionMm": [94, 209]}}
        specifications[name] = spec

    arms = {"Front_Drive": [236, 42.5, 86.8], "Front_Opposite": [190.5, 36.25, 30],
            "Rear_Drive": [236, 38.2, 82.8], "Rear_Opposite": [190.5, 31.20, 26]}
    for side, size in arms.items():
        gear_side = side.endswith("_Drive")
        front = side.startswith("Front")
        notes = [
            "7075-T6，屈服 ≥400 MPa，原材状态/批次证书；关键配合面遮蔽处理。",
            "以轮座轴线 A、端止口 B、臂基准面 C 建系。铰轴至 A 165.00。",
            "轮承孔 CAD Ø19.08；配合待冻结。止口 Ø16.70，面跳动 ≤0.03 A。",
            "锁座 Ø20，孔 Ø10.20 +0.05/0，中心 X125/Z0，位置度 Ø0.10 A|B|C。",
            ("内孔 Ø4.10 +0.03/0；外桥 M4×0.7，位于 X155.50/Z0；见止挡详图。" if front else
             "后耳槽 R9.50，宽 4.20 +0.05/0，50°–90°；方向按本件 STEP，CMM 扫描。"),
            ("电机孔 6×Ø3.25，PCD31；JGB37 止口及拧入深度待实测。" if gear_side else
             "轴承浮动槽余量按实测轴承选垫；压装前检轮座同轴与进刀路径。"),
        ]
        add("M5_" + side + "_Wheel_Seat_Trial", size, "1:2", [
            diameter("BEARING_SEAT_CAD", "top", [0, 38.5, 0], 19.08, [254, 118]),
            diameter("HINGE_BORE", "top", [165, 43.2 if front else 46.2, 0], 8.12, [341, 115]),
        ], notes)

    add("M5_Stop_Shoulder_Pin_D4", [6, 10.9, 5], "5:1", [
        diameter("HEAD", "top", [155.5, 39.6, 0], 6, [312, 116]),
        diameter("SHOULDER", "top", [155.5, 48.05, 0], 4, [231, 117]),
    ], [
        "42CrMo 调质，屈服 ≥700 MPa，验批次证书和表面缺口；轴肩 Ø4 −0.018/0。",
        "Y39.60–40.35 头部两扁位 SW5；肩 Y40.30–48.05，头肩过渡 R0.10–0.15。",
        "Y48.05–48.32 为 Ø2.90 退刀段；尾端 M4×0.7-6g，末端 Y50.50。",
        "尾端一字槽 0.70×0.55 深，槽底 R0.10 候选；退刀槽根部需承载复核。",
        "M4 可拆卸中强度螺纹锁固剂，固化后做预紧/拆卸试验；量规通止、放大镜查槽。",
        "外桥光孔 Ø4.10 深 0.60 留 2.18 名义螺纹段；拔出及止挡冲击须验收。",
    ])

    for slider in (False, True):
        name = "M5_Lock_Slider_Pin" if slider else "M5_Lock_Fixed_Pin"
        add(name, [12, 36.7, 12] if slider else [14, 30.7, 14], "2:1", [
            diameter("PIN_BODY", "top", [0, -27.9, 0], 10, [310, 119]),
            diameter("SPLIT_PIN_HOLE", "right", [5, -29.4, 0], 1.5, [137, 219]),
        ], [
            "42CrMo 调质；屈服 ≥700 MPa，验热处理/材质证书。以销轴线 A 和支承肩 B 定位。",
            "光杆 Ø10 −0.025/0；肩面跳动 ≤0.03 A；去毛刺后光杆面 Ra 1.6。",
            "防脱孔 Ø1.50 +0.05/0；沿 X，孔心距出端 1.50 ±0.05；两口去毛刺。",
            ("滑块 12×12，轴向 7.2；侧面距销轴线 ±6，滑动面 Ra 1.6。" if slider else
             "固定销头 Ø14、厚 1.30；肩部过渡 R0.15，槽孔配合按最薄截面检验。"),
            "开口销 ISO 1234 1.6×16 为采购候选；按批次图核对腿、环眼及插拔工具包络。",
        ])

    add("M5_Lock_Spacer", [16, 12.8, 16], "2:1", [
        diameter("OD", "top", [0, -38.5, 0], 16, [320, 119]),
        diameter("ID", "top", [0, -38.5, 0], 10.3, [235, 98]),
    ], [
        "7075-T6 候选，材质证明；两只。长度 12.80 ±0.05，端面平行度 ≤0.03。",
        "Ø16 ±0.10；Ø10.30 +0.10/0；内外口倒钝，端面 Ra 3.2。",
        "用千分尺、塞规及平板百分表检验；两个隔套分组配对并复查板间隙。",
    ])
    add("M5_Lock_Strut_Plate", [100.504622963, 14.3, 28], "1:1", [
        diameter("FIXED_HOLE", "top", [0, -57.3, 0], 10.2, [216, 114]),
    ], [
        "7075-T6，屈服 ≥400 MPa；主板厚 6.00±0.05，平面度 ≤0.10。",
        "左孔 Ø10.20+0.05/0；右槽宽 10.20+0.05/0，端心 X64.00 和 72.5046。",
        "两端眼 Ø28；中带宽 10。M4×0.7-6H 贯通，轴线 Y−61.30，沿 X。",
        "主板 Y−57.30～−51.30；CMM 测两孔/槽，通止规测螺纹，功能试验验释放。",
    ])

    add("M5_Drive_Shaft_D8_L74_Keyed", [8, 8, 74], "1:1", [
        diameter("JOURNAL_NOMINAL", "front", [0, 0, 37], 8, [305, 224]),
        axial("SHAFT_LENGTH", 74, [[0, 0, -37], [0, 0, 37]], [4, 4], [94, 177]),
    ], [
        "42CrMo 调质，屈服 ≥700 MPa。两轴颈同轴总跳动 ≤0.02，Ra 0.8。",
        "两端 M4×0.7-6H 有效深 6、底孔 Ø3.3 深 8；肩面垂轴，验通止规。",
        "键位 2×2，轮毂键 L12 居中，齿轮键 L6 居 Z=22；槽底到轴心 2.80。",
        "Ø8 轴颈极限按实际轴承内圈和工艺冻结；轴向接触只在内圈。",
        "侧向测键宽及槽深，滚动试验验传扭间隙，缓起动峰值与疲劳另验证。",
    ])

    add("M5_Center_Axle_D8_L97p8", [8, 8, 97.8], "1:1", [
        diameter("AXLE_D", "front", [0, 0, 52], 8, [304, 224]),
        axial("AXLE_L", 97.8, [[0, 0, -45.8], [0, 0, 52]], [4, 4], [94, 177]),
    ], [
        "调质钢候选，材料、磁场影响和环槽后强度待确认；Ø8 按实测轴承冻结。",
        "定位凹孔 Ø2.10 +0.03/0，深 1.25 ±0.05，局部 Z48.20 沿负 X 侧。",
        "凹孔距装配负 Y 端 3.80 ±0.03，配 ISO 4028 M3×4 的实测圆柱端。",
        "装配正 Y 端短 0.45；标定端向，检验与磁杯最小间隙及铰耳支承长度。",
        "两内圈挡圈槽中心局部 Z=±14.13，CAD 槽径 7.20/宽 0.66 待选型。",
    ])

    add("M5_Wheel_Gear45_Keyed", [46.965, 46.991, 7], "2:1", [
        diameter("BORE_CAD", "front", [0, 0, 3.5], 8.12, [285, 231]),
    ], [
        "45 钢候选，热处理、齿面硬度、耐磨及齿根验收由供应商复核。",
        "直齿 m1，45T，α20°，x=0；分度圆 Ø45，齿顶圆 Ø47，有效齿宽 7。",
        "圆孔 CAD Ø8.12，键槽宽 2.05，配 2×2×6；分度基准相对孔同轴检验。",
        "中心距 45；CMM/量齿、主齿轮滚检、成对测侧隙及齿圈跳动，等级待冻结。",
        "CAD 齿面为折线渐开线，仅供装配仿真；加工按齿轮参数和供应商刀具生成。",
    ])
    add("M5_Drive_Hub_D18_Keyed", [17.25, 18, 32], "2:1", [
        diameter("BORE_CAD", "front", [0, 0, 16], 8.08, [309, 234]),
    ], [
        "7075-T6 候选，批次屈服 ≥400 MPa。OD18 与 8.25 平面仅为轮体参考接口。",
        "轴孔 CAD Ø8.08，2.05 贯通键槽，配 2×2×12。轴孔对轮体轴线跳动 ≤0.03。",
        "L32±0.03，端面平行 ≤0.03。轴向捕获与端板按轮体实物定尺寸。",
    ])
    add("M5_Passive_Hub_D24_Two_Seats", [23.25, 24, 28], "2:1", [
        diameter("BEARING_SEAT_CAD", "front", [0, 0, 14], 19.08, [312, 234]),
    ], [
        "7075-T6 候选，批次屈服 ≥400 MPa。OD24 与 11.25 平面待实际轮体确认。",
        "2×Ø19.08 座分列局部 Z=±9；内肩 Ø16.70，接触面跳动 ≤0.03 A。",
        "挡圈槽名义 Ø20.20、宽 0.90、槽中面 Z=±12.80，随真实挡圈冻结。",
        "工装确保滚珠座不被压偏；孔向 CMM 检同轴，装完测径向跳动及轴向游隙。",
    ])
    add("Gear45_Motor_D6D_Centered", [46.965, 46.991, 7], "2:1", [
        diameter("D_BORE_ROUND", "front", [0, 0, 3.5], 6.08, [284, 232]),
    ], [
        "7075-T6 候选，屈服 ≥400 MPa；对钢齿轮的磨耗须成对台架验收。",
        "直齿 m1，45T，α20°，x=0，齿宽 7；分度圆 Ø45、齿顶圆 Ø47。",
        "D 孔 CAD Ø6.08，平面至轴心 2.54。孔型、实际轴伸及防脱待电机测绘。",
        "成对运行检查侧隙、齿圈跳动和齿面接触；CAD 折线齿形用于几何审查。",
    ])
    add("V3_SpringGuide_OD21p8", [21.8, 21.8, 25], "2:1", [
        diameter("OD", "front", [0, 0, 12.5], 21.8, [309, 235]),
        diameter("ID", "front", [0, 0, 12.5], 8.1, [235, 225]),
        axial("LENGTH", 25, [[0, 0, -12.5], [0, 0, 12.5]], [10.9, 10.9], [94, 179]),
    ], [
        "6061-T6 候选，供材状态以证书确认；Ø21.80 ±0.05，L25 ±0.05。",
        "内孔 Ø8.10 +0.05/0，端面跳动 ≤0.05 A（A 为孔轴）；表面 Ra 3.2。",
        "去毛刺，进簧端光滑；用塞规、千分尺、端跳量表和实物扭簧验收。",
        "与实测加载簧内径、体长、簧腿扫掠及环槽拆装间隙共同复核。",
    ])
    add("M5_Spring_Guide_Ring_Relief", [21.8, 21.8, 25], "2:1", [
        diameter("OD", "front", [0, 0, 12.5], 21.8, [309, 235]),
        diameter("RING_RELIEF", "front", [0, 0, 12.5], 11.2, [236, 226]),
        axial("LENGTH", 25, [[0, 0, -12.5], [0, 0, 12.5]], [10.9, 10.9], [94, 179]),
    ], [
        "6061-T6 候选。φ21.80±0.05，L25±0.05，内孔 φ8.10 +0.05/0。",
        "两端 φ11.20 深 0.60，避让轴用挡圈。实物挡圈及钳口空间待冻结。",
        "端面跳动 ≤0.05 A，A 为内孔轴线。检外径、端面及加载簧空间。",
    ])
    add("M5_Brass_Magnet_Cap_Thick_Option", [9.5, 1.8, 9.5], "5:1", [
        diameter("OD", "top", [165, 48.9, 0], 9.5, [318, 120]),
        diameter("LIP_OPENING", "top", [165, 50.3, 0], 4.8, [225, 101]),
    ], [
        "非铁磁易切削黄铜 C3604 候选；OD9.50，内孔 8.10，开口 Ø4.80。",
        "总高 1.80，顶唇 0.40、侧壁 0.70；贴合原磁杯，保持磁铁工作面位置。",
        "软爪/心轴支撑精车并检测翘曲、毛刺及保持力。涂胶后复测气隙和磁诊断。",
        "替代方案须与原 V5 薄唇方案比较，径向避让、粘接和拉脱待实测。",
    ])
    return specifications


def main(specifications=options):
    parser = argparse.ArgumentParser()
    parser.add_argument("model_root", type=Path, help="Folder with parts/ and where drawings/ is written")
    parser.add_argument("names", nargs="*", help="Select specific model stems")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    base = args.model_root.resolve()
    output = base / "drawings"
    output.mkdir(exist_ok=True)

    workflow.drawing_package.SolidWorksSession = workflow.AttachedSession
    workflow.drawing_package.get_com_member = workflow.current_source_member
    globals_ = workflow.drawing_api.generate_drawing_from_spec.__globals__
    original_note = globals_["add_note"]

    def spaced_note(drawing, x, y, text):
        index = round((y - .02) / .006)
        member = workflow.get_com_member
        first_view = member(member(drawing, "GetFirstView"), "GetNextView")
        if first_view is None or not member(drawing, "ActivateView", member(first_view, "Name")):
            raise RuntimeError("The drawing view for generation notes could not be activated")
        return original_note(drawing, .045, .274 if index == 0 else .022 + (index - 1) * .010, text)

    globals_["add_note"] = spaced_note
    all_specs = specifications()
    summary_path = output / "drawing_generation_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if args.names and summary_path.is_file() else {}
    for name in args.names or list(all_specs):
        spec = all_specs[name]
        workflow.ACTIVE_SOURCE = base / spec["sourceModel"]
        active = {**spec, "sourceModel": str(workflow.ACTIVE_SOURCE)}
        omitted = []
        while True:
            result = workflow.generate_package(active, output / name, name + ".SLDDRW",
                                               overwrite=args.overwrite or bool(omitted))
            match = re.search(r"尺寸 ([A-Z_0-9]+)：目标不能唯一确认", result.get("message") or "")
            if not match:
                break
            identifier = match.group(1)
            remaining = [row for row in active["requiredDimensions"] if row["id"] != identifier]
            if len(remaining) == len(active["requiredDimensions"]):
                break
            omitted.append(identifier)
            active["requiredDimensions"] = remaining
        spec["requiredDimensions"] = active["requiredDimensions"]
        (output / (name + "_spec.json")).write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(name, result.get("status"), result.get("error_code"), result.get("stage"), result.get("message"), flush=True)
        summary[name] = {"status": result.get("status"), "native_validation": result.get("native_validation"),
                         "omitted_associative_dimensions": omitted,
                         "findings": result.get("review", {}).get("findings", []),
                         "error": result.get("message"), "issues": result.get("issues", [])}
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
