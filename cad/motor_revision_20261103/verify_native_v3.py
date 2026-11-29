"""Verify the saved SolidWorks stations, then rerun the V3 force simulation."""
import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from shapely.affinity import rotate, translate
from shapely.geometry import Polygon

from build_v3_profiles import tooth_outline
from solve_corrected_design import calc, corners, journey

ROOT = Path(__file__).resolve().parent / "native_v3"
REPO = ROOT.parents[2]


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def origin(component):
    return np.array(component["transform"][9:12]) * 1000


def centroid(component):
    matrix = np.array(component["transform"][:9]).reshape(3, 3)
    return origin(component) + np.array(component["local_centroid_m"]) @ matrix * 1000


def physical_mass(component):
    """Density budgets apply to modeled parts. Vendor items have explicit allowances."""
    name = component["file"]
    volume = component["volume_mm3"]
    if name.startswith(("MotorEnvelope_", "EncoderEnvelope_", "JGB37_", "Motor_Output_")):
        return None  # 158 g per motor; allocated together.
    electronics = {
        "Buck24to12": .070, "FuseTerminal": .022, "MC33926": .022,
        "STM32F411": .012, "RS485": .012, "CameraLens": .045,
    }
    for prefix, mass in electronics.items():
        if name.startswith(prefix):
            return mass
    if name.startswith(("V3_DrivenWheel", "V3_PassiveWheel")):
        return .075
    if name.startswith(("Gear45_Wheel", "SpringSeated", "CenterAxle", "V3_DriveShaft",
                        "Bearing", "Lid_M3", "Bay_M3", "Motor_M3")):
        return volume * 7.85e-6
    if name.startswith(("V3_PowerBay", "V3_ControlBay", "V3_BayCover", "V3_Camera",
                        "V3_PowerLoop", "V3_SignalLoop", "V3_Motor_Lead", "V3_Tether",
                        "V3_Strainsleeve")):
        return volume * 1.27e-6
    if name.startswith("Gear45_Motor"):
        return volume * 2.81e-6
    if name.startswith(("V3_Rear_", "V3_Front_", "V3_DriveHub", "V3_PassiveHub", "V3_SpringGuide")):
        return volume * 2.70e-6
    raise ValueError("Unassigned mass for " + name)


def assess_station(station, diameter):
    audit = load(ROOT / f"V3_Robot_{station}_audit.json")
    parts = [c for c in audit["components"] if not c["file"].startswith("TestPipe")]
    pipe = next(c for c in audit["components"] if c["file"].startswith("TestPipe"))
    wheels = sorted((c for c in parts if c["file"].startswith("V3_DrivenWheel")),
                    key=lambda c: origin(c)[0])
    hinge = origin(next(c for c in parts if c["file"].startswith("CenterAxle")))
    assert len(wheels) == 2
    ends = [origin(c) for c in wheels]
    arms = [float(np.linalg.norm(c - hinge)) for c in ends]
    assert np.allclose(arms, 165., atol=1e-5)
    directions = [(c - hinge) / 165 for c in ends]
    angle = math.degrees(math.acos(np.clip(np.dot(*directions), -1, 1)))
    if station == "Insertion":
        assert abs(angle - 130) < 1e-5
    else:
        expected_radial = math.sqrt((diameter / 2) ** 2 - 14 ** 2) - 30
        assert abs(hinge[2] - expected_radial) < 1e-5
    measured_gear_centers = []
    for wheel in ends:
        pinion = min((c for c in parts if c["file"].startswith("Gear45_Motor")),
                      key=lambda c: abs(origin(c)[0] - wheel[0]))
        gear = min((c for c in parts if c["file"].startswith("Gear45_Wheel")),
                   key=lambda c: abs(origin(c)[0] - wheel[0]))
        center_distance = float(np.linalg.norm(origin(pinion) - origin(gear)))
        assert abs(center_distance - 45) < 1e-5
        for c in (pinion, gear):
            box = np.array(c["box_m"]) * 1000
            assert abs(box[4] - box[1] - 7) < 1e-5
            assert abs((box[1] + box[4]) / 2 - origin(c)[1]) < 1e-5
        measured_gear_centers.append(center_distance)
    masses = [physical_mass(c) for c in parts]
    motor_volume = sum(c["volume_mm3"] for c, m in zip(parts, masses) if m is None)
    masses = [.316 * c["volume_mm3"] / motor_volume if m is None else m
              for c, m in zip(parts, masses)]
    centers = np.array([centroid(c) for c in parts])
    mass = sum(masses)
    half = abs(ends[1][0] - ends[0][0]) / 2
    # The CAD X origin is on the hinge. Arm masses contribute by X moment.
    effective = np.sum(np.abs(centers[:, 0]) / half * masses) / mass
    pipe_box = np.array(pipe["box_m"]) * 1000
    core = [c for c in parts if not c["file"].startswith("V3_Tether")]
    x_bounds = [min(c["box_m"][0] for c in core) * 1000, max(c["box_m"][3] for c in core) * 1000]
    assert pipe_box[0] < x_bounds[0] < x_bounds[1] < pipe_box[3]
    assert np.max(np.linalg.norm(centers[:, 1:], axis=1)) < diameter / 2
    hard_hits = [h for h in audit["interferences"] if h["volume_mm3"] > 1e-5]
    return {
        "station": station, "nominal_pipe_id_mm": diameter, "native_components_robot": len(parts),
        "native_component_count_with_pipe": audit["component_count"], "arm_center_distances_mm": arms,
        "installed_angle_deg": angle, "gear_centers_mm": measured_gear_centers,
        "native_interferences_above_threshold": hard_hits,
        "native_interferences_raw": audit["interferences"],
        "mass_estimate_kg": mass, "effective_weight_factor_estimate": float(effective),
        "estimated_cg_mm": np.average(centers, axis=0, weights=masses).tolist(),
        "x_bounds_mm": x_bounds,
        "bom": [{"instance": c["name"], "file": c["file"], "allocated_mass_kg": m}
                for c, m in zip(parts, masses)],
    }


def verify_gear_phase():
    profile = Polygon([(x * 1000, y * 1000) for x, y in tooth_outline()])
    assert profile.is_valid
    angles = np.linspace(0, 8, 181)
    areas = []
    for angle in angles:
        driver = rotate(profile, float(angle), origin=(0, 0))
        driven = translate(rotate(profile, -float(angle), origin=(0, 0)), xoff=45)
        areas.append(driver.intersection(driven).area)
    return {"samples_one_tooth_pitch": len(angles), "pitch_degrees": 8,
            "max_profile_overlap_mm2": max(areas),
            "nominal_geometric_pass": max(areas) <= 1e-5,
            "model": "CAD generator sampled involute coordinates, external conjugate rotation, rigid centers"}


def main():
    stations = [assess_station(name, diameter) for name, diameter in
                (("ID140", 140), ("ID150", 150), ("ID160", 160), ("Insertion", 140))]
    phases = verify_gear_phase()
    rows = corners()
    worst = min(rows, key=lambda r: r["safety"])
    all_journeys = [journey(r)[0] for r in rows]
    critical, history = journey(worst)
    estimate = stations[1]["mass_estimate_kg"]
    factor = stations[1]["effective_weight_factor_estimate"]
    estimate_case = calc(150, estimate, .044, 20, factor, .85, .8, 2)
    result = {
        "nominal_geometry_pass": not any(s["native_interferences_above_threshold"] for s in stations)
            and phases["nominal_geometric_pass"],
        "interference_volume_threshold_mm3": 1e-5,
        "station_readback": stations, "gear_phase_sweep": phases,
        "simulation": {
            "method": "Corrected contact-normal force model with 15 m of sliding tether; ideal speed controller",
            "corner_count": len(rows), "trips_completed": sum(j["reached_10m"] for j in all_journeys),
            "minimum_safety": worst["safety"], "worst_case": worst,
            "worst_case_journey": critical, "cad_estimate_case": {k: float(v) for k, v in estimate_case.items()},
            "verified_arm_mm": 165, "verified_gear_center_mm": 45, "drive_ratio": 1,
            "empirical_limits_pending": ["15 m drag <=6.62 N", "wheel rolling coefficient <=0.02",
                "assembled mass <=1.8 kg", "spring strength/curve", "motor low-speed thermal and control test"],
        },
    }
    manifest = load(REPO / "cad/solidworks/CURRENT_MODEL.json")
    result["original_baseline_hashes_unchanged"] = all(
        hashlib.sha256((REPO / item["path"]).read_bytes()).hexdigest() == item["sha256"]
        for item in manifest["files"])
    assert result["original_baseline_hashes_unchanged"]
    (ROOT / "native_v3_validation.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    with (ROOT / "native_v3_simulation.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(history[0]))
        writer.writeheader()
        writer.writerows(history)
    fig, axes = plt.subplots(2, 1, figsize=(8, 6), sharex=True, layout="constrained")
    time = [r["t_s"] for r in history]
    axes[0].plot(time, [r["x_m"] for r in history], color="#174c76")
    axes[0].set(ylabel="Travel (m)", title="Native V3 readback / adverse-case 15 m tether model")
    axes[1].plot(time, [r["drive_force_N"] for r in history], label="Demand", color="#135a70")
    axes[1].axhline(worst["capacity_N"], label="Available", color="#a4541a", linestyle="--")
    axes[1].set(xlabel="Time (s)", ylabel="Force (N)")
    axes[1].legend()
    for ax in axes:
        ax.grid(alpha=.25)
    fig.savefig(ROOT / "native_v3_simulation.png", dpi=160)
    report = [
        "# V3 管道机器人整机装配",
        "",
        "在 SolidWorks 2026 SP0 保存并重开核验。先打开 `V3_Robot_ID150.SLDASM` 查看整机。"
        "保持 `parts` 与装配文件在同一目录层级下。ID150 主装配默认隐藏试验管，可在树中显示。"
        "`V3_Robot_ID150.step` 是隐藏管道后另行抑制管道导出的交换文件。",
        "",
        "## 整体图和实体检查",
        "",
        "| 姿态 | V 角 | 整机 CAD 实例 | SolidWorks 原始干涉数 |",
        "|---|---:|---:|---:|",
    ]
    for s in stations:
        label = "φ140 内 130° 装管姿态" if s["station"] == "Insertion" else f"φ{s['nominal_pipe_id_mm']} 运行姿态"
        report.append(f"| {label} | {s['installed_angle_deg']:.2f}° | "
                      f"{s['native_components_robot']} | {len(s['native_interferences_raw'])} |")
    report += [
        "",
        "整机实例数不含试验管。检测包含管壁，轮面接触按相切处理。"
        "实体判定阈值为 0.00001 mm³，原始碰撞记录保存在各姿态审计文件内。"
        "齿轮按一齿距 8° 作 181 点反向转角检查，"
        f"最大二维交叠面积 {phases['max_profile_overlap_mm2']:.8f} mm²。"
        "四个 SLDASM 是固定姿态，几何证据覆盖这些姿态。活动配合和连续装管轨迹仍需建立。",
        "",
        "![ID150 等轴测](V3_Robot_ID150_view7.png)",
        "",
        "## 尺寸与复算",
        "",
        f"装配回读两侧支臂轴距 165 mm、齿轮中心距 45 mm、轴向齿宽 7 mm。"
        f"45T/45T、模数 1、压力角 20°。ID150 的分配质量估计为 {estimate:.3f} kg，"
        f"重力贡献系数估计为 {factor:.3f}。轮、电子和镜头按项目预算质量分配，整机实称仍待完成。",
        "",
        f"回读通过后重跑 {len(rows)} 组边界轨迹，{sum(j['reached_10m'] for j in all_journeys)} 组完成 10 m。"
        f"最低牵引比 {worst['safety']:.3f}，对应可用牵引力 {worst['capacity_N']:.2f} N、"
        f"需求 {worst['demand_N']:.2f} N。最不利组理想控制行程约 {critical['time_s']:.1f} s，"
        "目标速度 0.15 m/s，3 s 启动。按三轮接触总法向力计算滚阻。",
        "",
        "![牵引复算](native_v3_simulation.png)",
        "",
        "模型边界包含完整 15 m 拖线滑动，线束峰值拖曳力不超过 6.62 N，"
        "滚阻系数不超过 0.02，轮管摩擦系数至少 0.15，质量范围 1.4–1.8 kg。"
        "单台电机用用户确认的 158 g、0.2942 N·m 额定转矩。最不利连续能力取额定的 80%。"
        "两根扭簧名义合成刚度 0.044 N·m/°，索引预紧 20°。",
        "",
        "## 装配顺序",
        "",
        "1. 将主动轮的 D18 轮毂与轮圈止转面配合。将 D8 止转轴穿入轮毂，依照视图装配两侧轴承与 45T 轮轴齿轮。",
        "2. 以偏心止口定位电机到支臂法兰。电机壳、电机筒、编码器及输出轴为同一台采购电机的分项 CAD 体。"
        "  D6 扁位与电机齿轮配合，按标称 45 mm 中心距调整齿轮。",
        "3. 装入中央被动轮毂和轴承，再穿中央轴、弹簧导向及两侧支臂铰耳。"
        "  两根镜像扭簧的簧腿分别对应前后支臂定位槽。各姿态的弹簧文件表示同一对弹簧在对应载荷下的形状。",
        "4. 将电源舱、控制舱及盖板装到导轨，固定前端相机和后端拖线。"
        "  电源与信号跨铰链路径按相应姿态图布置。",
        "",
        "## 制造和实测待核对项",
        "",
        "- 全向轮的实物滚子、电子器件接插件和安装孔采用采购件图复核。模型中轮圈及板卡按装配尺寸建模。",
        "- 齿面为离散渐开线，计算侧隙目标约 0.10 mm。齿根刀具形式、制造公差、轴承保持及轴端止退需在零件定型时确定。",
        "- 弹簧导向、簧腿和安装槽已进入实体检查。材料、实际载荷曲线、永久变形和疲劳仍需验证。"
        "  单根弹簧峰值工作转矩约 3.51 N·m，建议试验转矩 4.21 N·m。",
        "- 实测 15 m 整束拖线峰值、轮系滚阻、整机重量和电机低速温升，再确认轨迹复算的适用条件。",
        "",
        "明细见 `native_v3_validation.json`、各姿态 `*_audit.json`、`V3_BOM_geometry.csv` 和 `native_v3_simulation.csv`。",
    ]
    (ROOT / "README.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print([(s["station"], len(s["native_interferences_above_threshold"]), s["mass_estimate_kg"]) for s in stations])
    print(phases)
    print("Simulation", len(rows), worst["safety"], critical["time_s"])


if __name__ == "__main__":
    main()
