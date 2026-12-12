"""Generate SolidWorks and PDF review drawings for the eight changed parts."""

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "v5_mechanical_preparation_20261202/create_drawings.py"
module_spec = importlib.util.spec_from_file_location("preparation_drawings", SOURCE)
drawings = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(drawings)


def options():
    specs = {}

    def add(name, size, scale, notes):
        model = drawings.workflow.specification(name + ".SLDPRT", size, scale, [], notes)
        model["sourceModel"] = "parts/" + name + ".SLDPRT"
        model["notes"][0] = name + "  |  V5 外桥与导入套筒审查图  |  mm"
        model["views"] = {"front": {"positionMm": [265, 209]}, "top": {"positionMm": [265, 124]},
                           "right": {"positionMm": [70, 209]}}
        specs[name] = model
        return model

    for side, size in (("Front_Drive", [236, 42.5, 87.8]), ("Front_Opposite", [190.5, 36.25, 31])):
        add("M5_" + side + "_Stop_Seat", size, "1:2", [
            "7075-T6，批次屈服 ≥400 MPa。与轮座和臂基准统一找正。",
            "外桥 Y46.70-50.50。负 Z 根部 X147.30 起，孔台 X151.25 起。",
            "外桥负 Z 最外 -14.25，孔台正 Z 至 +4.70，按原生阶梯边界检验。",
            "回折臂增宽至 8.70。加宽底座分两级，弹簧侧后级 Y39.35 起。",
            "外桥孔轴 X155.50/Z0。φ4.10 +0.03/0 深 2.08，续 M4×0.7-6H。",
            "塞规量孔并核实有效牙长。根部过渡与刀具圆角须检查及测量。",
        ])
    add("M5_Stop_Shoulder_Pin_D4", [6, 10.9, 5], "5:1", [
        "调质钢采购目标屈服 ≥1000 MPa。按证书确认材料和热处理。",
        "肩 φ4 -0.018/0，Y40.30-48.70。头 φ6，SW5 双扁位。",
        "Y48.70-48.90 为 φ2.90 退刀段。尾端 M4×0.7-6g，齐桥面 Y50.50。",
        "一字槽宽 0.70、深 0.55。加工过渡圆角及批次轴向保持力需确认。",
    ])
    plate = add("M5_Lock_Strut_Plate", [100.504623, 14.3, 28], "1:1", [
        "7075-T6，批次屈服 ≥400 MPa。板厚 6.00±0.05，平面度 ≤0.10。",
        "左孔 φ10.20+0.05/0。右槽宽 10.20+0.05/0，端心 X64.00 和 72.5046。",
        "两端眼 φ28。M4×0.7-6H 通孔沿 X，移至 Y-62.10/Z0。",
        "凸台仍为 X52-56。测 M4 孔位、通止和管口工具可达性。",
        "固定销孔外端沉孔 φ14.15 深 1.35。销头配合后低于板面 0.05。",
    ])
    plate["requiredDimensions"] = [drawings.diameter("FIXED_RECESS", "top", [0, -57.3, 0],
                                                     14.15, [210, 142])]
    add("M5_Lock_Fixed_Pin", [14, 29.35, 14], "2:1", [
        "42CrMo 调质。批次屈服 ≥700 MPa。光杆 φ10 -0.025/0。",
        "头 φ14 厚 1.30，外面 Y-57.25，底面 Y-55.95，与板沉孔配装。",
        "φ1.50 +0.05/0 横向耳销孔中心 Y-29.40，轴端 Y-27.90。",
        "销头装入后检查与板外面高差，并检查横孔开口销装拆。",
    ])
    add("M5_Lock_M4x20_ISO4762_Core", [23.98, 6.6, 6.6], "2:1", [
        "定制缩头 M4×20。CAD 参考件文件名沿用。采购以实际头部规格为准。",
        "全牙 M4×0.7-6g，内六角 3，深 2.20，头部 φ6.60 高 4.00。",
        "头部须可通过套筒孔。全行程验螺纹与滑销接触、卸载接触面。",
    ])
    add("M5_Lock_Jam_Nut_Keepout", [2, 7, 8.083], "5:1", [
        "M4×0.7-6H 薄型锁母。候选 SW7.00，厚 2.00。",
        "批次件测对边、对角、厚度及啮合。用套筒比对实际空行程。",
    ])
    tube = add("M5_SW7_Through_Socket", [320, 9, 9], "1:2", [
        "薄壁贯通套筒，外圆 φ9.00±0.03，总长 320，通孔 φ7.10±0.03。",
        "工作端 SW7.14±0.03 六角孔深 2.20。管外端 SW8 双扁位长 12。",
        "热处理钢候选。测薄壁、跳动与扭矩。先按 1 N·m 工装载荷试验。",
        "从管口同轴导入。3 mm 内六角通过套筒中心向缩头螺钉施力。",
    ])
    tube["views"] = {"front": {}, "top": {}, "right": {}}
    return specs


if __name__ == "__main__":
    drawings.main(options)
