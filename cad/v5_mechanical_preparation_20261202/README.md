# V5 机械制造准备

基于分支 `A123536/cad-modeling` 的 `c3ce9de`。本目录用于供应商审查、无弹簧配合试装及继续冻结实物接口。加载状态为 **HOLD**。原 V5 试制候选、V4 和 2026-10-13 归档作为对照。四个模型状态继续使用 φ140～160 直管、165 mm 臂距、45T/45T 直接啮合、130° 装管方案。视觉和外置控制盒约束沿用原 V5。

## 目录入口

- [可调参数](parameters.json)区分已有设计值、计算用公差和待测量的实物输入。实物栏以 null 表示尚未获得的证据。
- [尺寸链与源文件复核](tolerance_and_source_validation.json)由 [verify_preparation.py](verify_preparation.py)复算。单位 mm。区间采用极值叠加，尺寸误差取最不利组合。
- [制造与试装审查](manufacturing_review.md)包含轴承定位、传扭与装拆顺序、止挡、装管锁和测角保持件。[18 张 GB/T 第一角图样](native/drawings)包含 SLDDRW、PDF 与规格 JSON。[图样检查记录](native/drawings/drawing_generation_summary.json)列出未建立关联的标注，相关候选尺寸仍须在冻结后补齐。
- [φ150 固定姿态](native/V5_Robot_ID150.SLDASM)、[130° 装管姿态](native/V5_Robot_Insertion.SLDASM)、[关节运动装配](native/V5_Robot_Motion.SLDASM)、[主动轮轴系](native/M5_Driven_Wheel_Stack.SLDASM)和[中央被动轮轴系](native/M5_Passive_Wheel_Stack.SLDASM)共用 native/parts。
- [实体干涉](native/native_geometry_validation.json)、[81 点扫角](native/motion_sweep_validation.json)、[异目录引用重开](native/native_copy_reopen.json)和[阶段状态](progress.json)保存原生复核证据。
- [最小实测清单](measurements.csv)用于锁定实际轮毂、轴承、传感器和紧固件尺寸。先填供方图号、批次和实测，再更新参数、模型及图纸。
- [首批打印与线束试配](print_and_harness.md)给出五组网格对应的过程检查、导向和独立回收绳受力设计。

## 复核结论

| 工序 | 结果 | 仍需证据 |
|---|---|---|
| V4 / 归档 / V5 | 140 项 V4 哈希、50 项归档文件及原始 ZIP、97 项 V5 原生文件哈希一致。V4 旧清单中的 3 项 Git 忽略的 Python 缓存单列。 | 复算脚本保留源清单与工作树。 |
| V5 原版原生重开 | 独立副本中重开 15 装配和 3 图纸，原生重建与同目录 parts 引用通过，运动装配读回 83 个配合。 | 本轮结构的结论以新候选的报告为准。 |
| 轴系 | 轴、键、轴端止退、两类座肩及卡槽均已建立候选几何。主动轮轴系与中央轮轴系用独立原生总成检查。 | 轮毂外形、轴承配合、挡圈和马达接口及负载验证。 |
| 锁板和中央轴 | 原锁板公差下最小 −0.05，偏置增加 0.50 后 +0.45。原轴与磁杯最坏 −0.165，缩短 0.45 后 +0.285，最坏正 Y 后耳支承 2.155。 | 安装实测、切换至候选轴后的承载及耐久。 |
| 止挡 | 增加外桥光杆支承、退刀段与尾槽。等分载荷下外桥局部初筛约 282 MPa，单销先碰时约 563 MPa，高于臂材采购屈服下限。 | 止挡须解决双销均载或按单销加强。拔牙、圆角应力及撞击验收。 |
| 打印 | 5 STL 和 5 3MF 读取通过，全部为毫米级封闭单实体，数量共 8。 | 选工艺、切片预览、配合试片、两夹座保持力。 |

## 版本使用

装管锁与止挡候选的四姿态原生装配继承原 V5 的轮系与磁铁组件布局。独立轴系、加厚保持盖和线束固定件用于冻结接口及试装审查，在组合进整机后须重跑四姿态、81 点原生配合扫描、两套五位置锁定行程、独立目录引用和入管工具可达性验证。整机只有在经批准的最终轴承、轮毂和紧固件进入模型并完成实际台架验证后才可加载。

本机使用 SolidWorks 2026 SP0（Interop 34.0.0）、Python 3.14.6。复算全部离线数据时运行 `python -B cad/v5_mechanical_preparation_20261202/verify_preparation.py`。重新出 CAD 使用 `run_native.ps1 -Stage <新的本地目录> -Drawings`，关闭该工件的已有 SolidWorks 文档后再执行。出图脚本需要 SolidWorks 工程图技能及其依赖 jsonschema 和 PyMuPDF。同名模型依赖由生成脚本写至新目录。
