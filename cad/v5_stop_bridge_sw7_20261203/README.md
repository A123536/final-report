# V5 止挡外桥和 SW7 装管工具修订

本轮以 [上一版机械审查包](../v5_mechanical_preparation_20261202/README.md)为对照。整机仍用于原生设计验证和无弹簧试配。轴系、加厚磁盖以及线束件沿用上一轮独立候选状态。

- [加强方案和放行条件](design_review.md)
- [建模参数改量](geometry_overrides.json)与[完整重建参数](parameters.json)
- [单销受载及工具尺寸链计算](design_screen.json)
- [改件工程图](native/drawings)
- [原生验证](native/native_geometry_validation.json)、[81 点扫角](native/motion_sweep_validation.json)与[锁具工具扫掠](native/native_lock_access.json)
- [φ150 整机](native/V5_Robot_ID150.SLDASM)与[130° 装管](native/V5_Robot_Insertion.SLDASM)

先运行 verify_design.py 生成参数并复算。沿用上一轮的 run_native.ps1，将 Stage 指向一个新的本地目录，将 Parameters 指向本目录的 parameters.json。按前轮相同的 SolidWorks 工程图环境，用本目录的 create_drawings.py 给生成后的模型出八张改件审查图。移动或分发模型时，装配与同级 parts/ 一起保留。
