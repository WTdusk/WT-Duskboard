# Roland Dimension D 与 Juno-60 Chorus · Pack 0.1.0 Preview

2026-11-26。两款为 Pedal Lab 0.79 Windows x64 独立 DSP Model。Dimension D 提供 1–4 档，宿主 Switch 1 默认为 Stereo，置 On 时只取右输入并发送到两条 BBD 线。Juno-60 只提取合唱段，I、II、I+II 两个开关分别自动化。开启时用 L/R 等权平均连接原本单声道的合唱输入。I 和 II 输出反相调制的立体声，I+II 为同相调制、双路单声道。两键全灭或踏钉旁路时保留插件输入。

面板为俯视 `cast` 踏板原型。0.79 以一个四档选择器表示 Dimension D 的互锁模式键。Juno 的 I、II 使用 0.79 公共二态控件及丝印。两款的踏钉是 Pedal Lab 的旁路入口。机架与合成器尺寸、表头、后面板及原厂面板外观未复刻。

## 资料与电路边界

- **SDD-320 Dimension D**。原厂 Service Notes 初版，1979-10-30，1983-11-07 二印。第 3 页总图与第 4 页维修检查。两声道各一颗 MN3007，两相时钟；图面 LFO 周期为 4／4／2／2 s，40 Hz、1 Vpp 方波检查给出 8–12／5–10／6–9／6–9 ms。右输入 Mono 规则见原厂用户手册。[维修图](https://www.synfo.nl/servicemanuals/Roland/ROLAND_SDD-320_SERVICE_NOTES.pdf) · [操作手册](https://cdn.roland.com/assets/media/pdf/SDD-320_OM.pdf)
- **Juno-60**。原厂 Service Notes 初版，1983-04-10。印刷第 7 页 Panel Board B（PDF 第 25 页）和第 11 页 Chorus Board（PDF 第 5 页）。从 DIRECT SIG 开始，保留分路和 IC8 的 47 kΩ／39 kΩ 干湿输入电阻比例。两颗 MN3009。I/II 档采用公开单台分析的 0.513／0.863 Hz 和约 1.66–5.35 ms。I+II 采用该分析的 9.75 Hz 和 3.3–3.7 ms，维修图的双键时基标注与该结果有出入，本次以公开分析作为时钟先验。慢档为反相三角波，双键档用同相正弦近似圆化波形。[维修图](https://notebook.zoeblade.com/Downloads/Documentation/Roland/Juno-60_service_notes.pdf) · [单机分析](https://github.com/pendragon-andyh/Juno60/blob/master/Chorus/README.md)
- **BBD 时钟模型**。MN3007 1024 级、MN3009 256 级，两相时钟每周期传送两级；时钟采用标称扫幅换算的仿射 VCO，SPICE 积分时钟计数，实时模型保留连续传输历史并插值读取。电容电荷传递损耗、偏置过载、噪声和时钟泄漏需要额外器件仿真或实测。[Panasonic BBD 资料](https://www.ka-electronics.com/images/pdf/Panasonic_BBD.pdf)
- **小信号假设**。网表以信号偏置为零点，发射极跟随器使用单位增益受控源。Dimension D 省略 NE570 动态，以中带归一化；C120、C133 等周边读值和 Q101–Q104 的缓冲拓扑采用近似，输出湿声矩阵采用估计的近端增益 0.20（Mode 4 为 0.36）和反相低通串音。该增益及 Mode 4 混合量尚未用真机或完整开关网表复核。平衡接口、终端和电源未建模。Juno 跳过上游 VCA/HPF、模拟门限与 BBD 削波。没有测得两台的 FS 对应电压。全部对照基于上述局部模型。

本地维修 PDF 存于 `本地参考图纸/Roland`。SDD-320 SHA-256 为 `07fe3463cb7b0d3dd37752aefa0e01688de59d072a49e6b38d3efb03f724e9ea`，Juno-60 为 `360705ca87344260b0b1987a5b66e4cd284c11142c1c49dc99c7bb77578a15a4`。

## 仿真、拟合和留出

- ngspice 47 跑 RC 基准、零偏小信号工作点、20 Hz–22 kHz 复数 AC、7 档各两种时钟步长（40/20 µs）、两个模拟通路的五音瞬态（3/1.5 µs）及所列电容联合 ±10% 灵敏度。滤波使用偶数 AC 点做最小二乘，奇数点 20 Hz–8.5 kHz 留出。合成交叉验证用独立频率与不同通道相位。时钟系数取第一周期，留出后续完整周期并减半步长复算。小信号电路的阶次可由低阶有理式重建，AC 拟合误差主要来自数值精度。
- 预设门槛为留出 AC ≤0.25 dB／3°，湿声波形归一化 RMS ≤4%，载波附近边带带内能量 ≤0.5 dB，延迟扫幅端点 ≤0.035 ms、减半步长端点变化 ≤0.015 ms。瞬态参考用独立音频探针，分段 AC 对照 ≤2.5%，减半步长 ≤0.2%。
- 48 kHz 以 173、461、809、1597 Hz 留出实际编译 DLL。基线使用固定中心延迟、无拟合滤波；新版使用拟合 IIR（双线性变换）和按时钟积分的插值延迟，不作逐例对齐或增益校正。报告湿声指标以免干声稀释误差。边带是同窗横向比较，包含有限分析窗的泄漏。

| 指标 | Dimension D | Juno-60 Chorus |
| --- | ---: | ---: |
| 基线 → 拟合，逐档最大湿声归一化 RMS | 132.31% → 0.216% | 131.45% → 0.365% |
| 最大边带能量误差 | 0.0012 dB | 0.0029 dB |
| 最大延迟扫幅端点误差 | 0.0125 ms | 0.0272 ms |
| 五音瞬态对照最大 RMS 误差 | 0.746% | 0.225% |
| 所列电容联合 ±10% 的最大幅频变化（150 Hz–6 kHz） | 0.449 dB | 0.054 dB |

留出门槛覆盖已建的滤波与延迟子模型。Dimension D 的 NE570／输出矩阵和两款 BBD 的器件非理想特性尚无完整验证，两款均保留 **部分校准预览**。数值表是与仿真的偏差。现场听感及外观仍待真机 A/B。

逐档数据见 [SPICE](calibration.json)、[DLL](dsp-validation.json) 和 [电容灵敏度](component-sensitivity.json)。[Pack SHA-256](deliveries.json) 记录独立 ZIP 和各运行资产的哈希。

## 验证收尾（2026-11-26）

用户确认验证完成并授权清理。本次范围为 `pack-development/roland-choruses` 与 `build/roland-choruses`，涵盖专属 C++ 源码、网表、脚本、原始仿真波形、图纸渲染、测试程序和构建暂存。清理后无法直接重跑原始实验或重编译这两个 Pack。

原始小信号网表的 SHA-256 分别为 Dimension D `284aa86d0871e9c0dbc5116eb28cb5fbfe763f927bbe44767dbca0278e1d255a`，Juno-60 `a32aef13cb58d47271040c6f8a2a7cae4bff061c6b81d78377a02efab68eab03`。[拟合系数](Calibration.h) 和逐档数据留在本归档。项目通用 ngspice 47 的 RC 冒烟测试得到截止点增益 0.7071068，阶跃一个时间常数后 0.632120 V。

项目 Library 的每份 Pack 共八个文件，均已与独立 ZIP 逐字节复核。安装时将 ZIP 展开的单块文件夹放入当前 Library 根目录。[Dimension D 交付目录](../../../release/Packs/Roland-Dimension-D-SDD-320-0.1.0-Preview) · [Juno-60 Chorus 交付目录](../../../release/Packs/Roland-Juno-60-Chorus-0.1.0-Preview)

ABI 单测覆盖 8／32／44.1／48／96／192／768 kHz、不同块长、快速自动化、原地处理、静音、异常输入和旁路。正式 0.79 VST3 另测立体声输出、模式自动化、右输入 Mono、双键 I+II、旁路和工程状态恢复。当前 Standalone 使用与正式插件共用的 Pack ABI，宿主运行检查另见 [日志](runtime.log)。
