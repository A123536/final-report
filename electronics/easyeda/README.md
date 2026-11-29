# 嘉立创 EDA 工程快照

[V3_2026-11-14.epro2](V3_2026-11-14.epro2) 由嘉立创 EDA 专业版 V4.1.97 使用「文件 → 另存为 → 工程另存为（本地）」导出。用专业版导入为本地工程即可查看两张已接线的原理图、外置模块参考页及对应 PCB 文档。

- Board1 的 P1 为主控载板首轮原理图，含 MOD1～MOD4、J2～J5 和电机反馈分压。导出前已读回并核对 100 个指定引脚端点。
- Board2 的 P1 为 AS5048A 关节小板，已接 3.3 V、GND 与四条 SPI2 线。PCB1 和 PCB2 的布局布线尚待开始。
- 主控原理图的 DRC 报告 MOD1～MOD4 缺少封装。这四个符号保持「转到 PCB＝否」。板端线束接口有独立封装，四个外置模块的封装确认与绑定仍待完成。
- 编码器供电、输出电平和实物线序待核对。ADC 接法假定 MiniF4 未焊可选 SPI Flash。

## 原理图和固件的引脚差异

当前归档保留原理图首版分配。仓库中的 [Final_project5.ioc](../../firmware/Final_project5/Final_project5.ioc) 是另一份配置阶段快照。以下信号在烧录并控制电机前要统一。

| 信号 | 此原理图 | Final_project5.ioc |
|---|---|---|
| M1_IN1 / M1_IN2 | PA10 / PB4 | PB8 / PB9 |
| M2_IN1 / M2_IN2 | PB5 / PB10 | PB10 / PB0 |
| MOTOR_EN | PB8 | PB1 |
| M1_NSF / M2_NSF | PA15 / PB3 | PB3 / PB4 |
| RS485_RSE | PB9 | PB5 |
| 补光控制 | 待分配 | PA10 |

接线和转板顺序见 [整机接线手册](../../design/整机接线手册.md) 和 [PCB 绘制流程图](../../design/PCB绘制流程.png)。
