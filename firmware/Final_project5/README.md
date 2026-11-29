# STM32F411 低速试制固件

2026-11-29，基于保存的 2026-11-06 Final_project5 配置快照实现低速试制应用。保留 STM32Cube、HAL、CMSIS 和 FreeRTOS 的许可文件及启动期共享中断判空防护。source_snapshot.json 记录原始文件，tools/verify_sources.py 核对原快照完整性。

当前阶段为可构建、通过主机回归的台架候选。板端时序、电流标定、故障响应和带载行走需要实物验证。artifacts 内提供 ELF、BIN 和 HEX 候选文件，默认上电状态为 DISARMED。

## 已实现的应用

- 启动 ADC 循环 DMA、两路编码器、20 kHz PWM、TIM1 CC3 采样触发及 UART 循环 DMA。
- 六任务分别负责启动/串口恢复、健康与看门狗、测角、速度控制、通信和指示。标称轮询间隔分别为 10/5/20/5/2/50 ms。
- 采用 FreeRTOS 的 1 kHz 节拍管理应用超时，并检查 HAL 时基持续前进。关键任务或 HAL 时基异常会断能并等待看门狗复位。
- 两路速度 PI、20 ms 速度滤波、参考速度斜坡、占空比限幅和换向 20 ms 空白期。
- ADC/传感器过期、驱动故障、过流、编码器异常、堵转判据、通信过期及任务异常进入锁存故障状态。
- 栈溢出、内存分配失败及处理器故障入口立即切断电机使能。
- AS5048A 使用 Mode 1、16 位、约 781.25 kHz，检查偶校验、EF、OCF 和磁场诊断。错误读取可用数据有效位和 joint_status 识别。
- CRC16 帧、序号防重放、请求/响应遥测。DISARM 优先处理，STATUS 查询用于诊断，运动保活使用新序号的速度命令或 HEARTBEAT。

## 接线基准

引脚与仓库内的[整机接线手册](../../design/整机接线手册.md)的主控载板分配一致。[pinmap.json](pinmap.json) 和源码检查脚本保存对应关系。实际板卡仍需按丝印、原理图与导通测量逐项核对。

| 信号 | 引脚 |
|---|---|
| 电机 1 PWM / 电机 2 PWM | PA8 / PA9 |
| M1 IN1 / IN2 | PA10 / PB4 |
| M2 IN1 / IN2 | PB5 / PB10 |
| 共用 EN | PB8，默认低 |
| M1 SF / M2 SF | PA15 / PB3 |
| 编码器 1 A/B | PA0 / PA1 |
| 编码器 2 A/B | PB6 / PB7 |
| FB1 / FB2 | PA4 / PA5，经实际调理电路 |
| RS-485 TX/RX/RSE | PA2 / PA3 / PB9 |
| SPI2 CS/SCK/MISO/MOSI | PB12 / PB13 / PB14 / PB15 |

时钟沿用 25 MHz HSE、100 MHz SYSCLK。实物晶振、MiniF4 可选 SPI Flash、ADC 接口以及 SWD/SWO 设置均需与接线核对。D1、INV、SLEW 的跳线和逻辑电源按实际驱动板手册落实。

## 首版调试范围

软件参考速度上限为 0.05 m/s，占空比上限为 30%，参考速度斜率为 0.02 m/s²。低于 8% 的占空比请求保持关闭，ADC 触发点按最小有效脉宽的四分之一设置。FB 采样窗口、驱动状态取样和最小占空比需要示波器确认。

原始电流峰值按 16 次扫描窗口汇总。过流软件阈值依据实际电机和供电设定，配置上限为 2.5 A。正常阈值连续三个控制采样超限，或单次超过阈值 1.5 倍，会锁存过流。电流反馈只在相应有效驱动窗口内标记有效。有效位为零时，PC 工具将电流显示为 null。

通信过期阈值 500 ms。关节运行窗口初值 105°～126°，对应本项目运行姿态，需在实际管道中标定。130°锁定装管状态使用状态查询完成检查，装管和解锁流程在机械试制说明中执行。

这些数值是首版调试起点，实物响应、温升及整机性能在台架与短管测试中记录。

## 标定配置

复制 tools/calibration.template.json 为自己的测量配置。模板内的零值表示待填写，控制器会拒绝使能。

- counts_per_wheel_rev 为轮子转一圈的实际计数，包含编码器倍频、减速器及外置传动。
- encoder_sign 和 motor_sign 分别为两路 ±1，按统一前进方向检查。
- current_zero 为相同扫描处理下的 ADC 基线，amps_per_count 为表计校准后的换算系数，current_limit 为实物允许阈值。
- kp、ki 是待整定的 PI 系数。模板 2/4 作为调试起点。
- joint_offset_deg、joint_sign 用两个已知机械角确定。
- verified_checks 的六个位依次记录针脚/跳线、编码器、反馈电流、关节标定、采样窗口和电机方向检查。全部对应检查完成时为 63，标志位须与实物检查记录对应。

配置保存在 RAM，复位后重新加载。进入 ARM 需要有效配置、有效新鲜采样、允许的关节角度以及清除后的故障状态。

## 台架工具

PC 实际连接需要 pyserial。离线生成帧和查看源码校验使用标准库。

    python tools/prototype_control.py status --dry-run
    python tools/prototype_control.py status --port COM5
    python tools/prototype_control.py configure --port COM5 --config measured.json
    python tools/prototype_control.py run --port COM5 --config measured.json --speed 0.02 --duration 5
    python tools/prototype_control.py disarm --port COM5

先在电机功率断开的台架核对状态、ADC、原始角度及手动转轮计数。驱动方向、反馈换算和采样窗口在受控限流台架完成确认后，再使用测量配置进行短时低速测试。run 会持续发送速度请求，并在结束或异常时发送 DISARM。接线中断时由板端通信过期逻辑停机，实际停机响应需验收。

## 构建和回归

在包含 CMake、Ninja、Arm GNU 工具链的终端中运行。

    cmake --preset Debug
    cmake --build --preset Debug
    cmake --preset Release
    cmake --build --preset Release
    python tools/verify_sources.py
    python tests/test_host_protocol.py

纯 C 主机回归由 tests/test_robot_core.c 覆盖启动禁止使能、配置校验、斜坡限幅、超时、重放、传感器失效、过流、恢复、NaN、计数回绕和 CRC 流重同步。编译命令和结果保存在交付验证记录中。

本机可在本目录运行 `python tools/build_and_verify.py`，自动发现上述 CubeIDE 插件内工具，构建两种配置、导出 ELF/BIN/HEX 并执行严格 C 与 Python 回归。其他机器可使用 `--cube-plugins` 和 `--host-gcc` 指定工具，或配置 PATH。结果在 artifacts/build_validation.json；该脚本不连接硬件。artifacts/Debug 与 artifacts/Release 分别保存对应候选。源码快照只在原仓库可用时校验，脱离原仓库时 source_snapshot_available 会记录为 false。

## 协议

帧格式为 A5 5A、版本 1、类型、16 位小端序号、8 位载荷长度、载荷、16 位小端 CRC。CRC16/CCITT-FALSE 的计算范围为版本到载荷，初值 FFFF，多项式 1021。载荷最多 64 字节。

命令类型 1..7 依次为 HEARTBEAT、DISARM、ARM、SPEED、CLEAR、CONFIG、STATUS。SPEED 载荷为两个小端 float32，单位 m/s。CONFIG 64 字节布局由 tools/prototype_control.py 与 robot_config_decode 明确给出。

响应类型 0x80，载荷 64 字节。包含状态、锁存故障、有效位、命令结果、测角诊断、时间、两路速度/实际占空比/电流、机械角和原始角、四路原始 ADC、配置检查位、已接受序号以及 32/16 位编码器计数。

joint_status 低四位中 0 表示帧/磁场检查正常，1 为 SPI I/O 错误，2 为偶校验错误，3 为 EF，4 为偏置补偿尚未完成，5 为磁场或 CORDIC 诊断异常。高四位回读器件诊断寄存器的 11..8 位。数据有效位同时参与显示和控制判断。

AS5048A 协议及诊断依据器件手册，FB 有效驱动窗口依据驱动板资料。

- https://www.infineon.com/assets/row/public/documents/30/49/infineon-as5048a-as5048b-datasheet-en.pdf
- https://www.pololu.com/product/1213
