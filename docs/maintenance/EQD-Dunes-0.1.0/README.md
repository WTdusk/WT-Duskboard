# EQD Dunes 0.1.0 电路模型校准

2026-11-26 · Windows x64 · Pedal Lab 0.79 · Pack ID `eqd-dunes-circuit`

## 资料与实现

- 使用用户提供的 [PedalPCB Oasis Rev. 02.12.20](../../../本地参考图纸/临时图纸存放/Oasis(EQD%20Dunes).pdf) 第二页及 BOM。保留该图和 [正面照片](../../../本地参考图纸/EarthQuaker%20Devices/Dunes/Dunes-front-user.png)。PDF SHA-256 为 `94679ea120ce078fd1850c8cbe053cb5893698120e1d4d142710d9edfa45e141`。照片 SHA-256 为 `31cdd5ecdc461590a305e8b9da75b714878ea0b3ecff9d47baf442d019529e3c`。
- 信号链依次为 MPSA18 输入缓冲、LM833 增益级、带负载的有源 Tone、线性 B100K Volume、MPSA18 输出缓冲。Voice 按面板顺序为 MOSFET、None、非对称 Silicon。MOSFET 档保留两只 2N7000 与红 LED 的连接，Silicon 档使用正向单管和反向双管。None 档由运放的电源余量决定过载。Bandwidth 的 Stock 与 Full Range 分别为 220 nF 和 10 µF。Normal/Bright 分别为 150 nF 和 68 nF。面板控制和方向以原厂说明交叉核对。[EarthQuaker Devices Dunes](https://www.earthquakerdevices.com/dunes)
- 固定 10 kΩ 电压源与 1 MΩ 外部负载，1 数字满幅单位对应电路的 1 V 峰值。A500K 在 50% 行程按 10% 电阻设定，实物电位器曲线待测。器件估值、9 V 保护二极管、双 RC 电源与参考网均在 [SPICE 源码](../../../pack-development/eqd-dunes-circuit/) 内。LM833 用典型 16 MHz GBW、7 V/µs 及估计的输出摆幅和回授恢复。图纸供电低于 TI 数据表的标称最低总电源，需用实机确认余量与恢复。[TI LM833](https://www.ti.com/product/LM833)
- ngspice 47 的 RC 冒烟测试为 0.7071068 和 0.632120 V。接通态工作点 VCC 8.668 V、VREF 4.330 V、MPSA18 发射极 3.457 V、输出耦合电容后为 0 V。仿真从 DC 工作点进入交流与瞬态。接通继电器、电源启动和整机噪声未覆盖。
- 9 组训练工况独立拟合前后缓冲等效参数及两条削波支路的高频结电容。2N7000/LED、1N4148 的静态 I–V 从 ngspice DC 扫描提取。保留按 R16、R17 和 C10 计算的虚拟地，实时施加 Bandwidth、R19、Volume 回路的反馈电流。采用梯形积分和单调分段求解，双声道 16 倍过采样。基线共享 I–V 和运放余量，使用初始缓冲估值、近似理想虚拟地和标称 47 pF。具体系数、静态表和输入已归档。

## 独立对照

交流在 30 Hz–18 kHz 比较，除去纯过采样链响应。瞬态参考先限带，统一按 5.418 个 48 kHz 采样点对齐。谐波比较限于奈奎斯特带内且高于参考基频 −35 dBc 的 H2–H5。最终验证采用 12 组整档留出及 3 个合成拨弦探针。门槛见 [验证计划](../../../pack-development/eqd-dunes-circuit/validation-plan.md)。

| 12 组留出指标 | 基线最差 | 0.1.0 最差 | 门槛 |
| --- | ---: | ---: | ---: |
| 幅频 | 14.64 dB | 0.32 dB | 1 dB |
| 相位 | 57.07° | 5.56° | 8° |
| 基频绝对误差 | 0.51 dB | 0.09 dB | 2 dB |
| 主要谐波绝对误差 | 2.42 dB | 1.34 dB | 6 dB |
| 单音归一化波形 RMS 残差 | 44.72% | 10.95% | 15% |
| 合成拨弦 RMS 电平误差 | 1.52 dB | 0.052 dB | 2 dB |
| 合成拨弦归一化波形 RMS 残差 | 61.30% | 5.16% | 15% |

- 两组最大时间步从 1 µs 减半到 0.5 µs，基频最大变化小于 0.00010 dB。2N7000 阈值扫 1.2／1.8／2.5 V 的同工况基频相对名义值为 −2.55／0／+0.16 dB。运放上下余量改为 2.0 或 1.1 V 时，无二极管档基频变化 −1.68／+1.14 dB。示例工况用 100 kΩ 负载的变化约 −0.016 dB，源阻抗提高到 50 kΩ 带来约 0.61–0.96 dB 衰减。
- 48 kHz、7.375 kHz、0.30 V 峰值的带内最强非谐波谱线为 MOSFET −59.67 dBc、None −63.24 dBc、Silicon −67.06 dBc。4 倍对照最差 −30.14 dBc。最终 DLL 在本机实测 128 帧、双声道、48 kHz 原生 ABI 的处理时长中位数 0.950 ms、P95 1.138 ms。
- ABI 通过 32–192 kHz 七档、1–1024 帧、极端输入、块间扫参、立体声独立与干声旁路。通过隔离 Library、有源面板的 20／50／100／200% 命中和正式 0.79 VST3 六控件自动化、旁路与工程恢复。Volume 最小值对 VST3 合成输入的交流能量衰减 40.66 dB。

48 kHz 对照门槛通过。由于未实测 9 V 运放过载恢复、2N7000/LED 批次和真机扫参，交付标为仿真校准预览。外观复用公共实体控件，保留照片的沙丘图样和控制布局。共用三档拨杆的尺寸、顶边插孔和 LED 外圈仍有视觉近似。

[逐组留出数据](fresh-comparison.csv) · [拨弦结果](chord-comparison.csv) · [器件及步长灵敏度](transient-sensitivity.csv) · [初次留出复验](comparison.csv)

## 交付与复现

- [独立 ZIP、面板图与 SHA-256](../../../release/Packs/EQD-Dunes-Circuit-0.1.0-Preview)。项目 Library 目录为 `Pedal Pack/EarthQuaker Devices Dunes (Preview)`。ZIP 和 Library 均核对八个文件。DLL SHA-256 为 `12c8ad083d4a9bfc5c73aafcda4cd3e575dc236fc7a7f62e4f96fe63aff62dad`。ZIP SHA-256 为 `e5159458c4997f06cf66797d6b514a9e2dfb3de7110fd40bf0565db355bbb548`。
- 从项目根目录运行如下命令。编译用本机 Visual Studio x64，绘制面板用本机 Arial。原始 ngspice 输出、VST3 日志和隔离 Library 在 `build/dunes`。重建 Pack 时先把已验证的缩略图放入 `build/dunes/stage`，再运行 `prepare_pack.py` 和 `tools/pack_tool.py`。

```powershell
python pack-development/eqd-dunes-circuit/simulate.py
python pack-development/eqd-dunes-circuit/fit.py
& pack-development/eqd-dunes-circuit/compile.cmd
python pack-development/eqd-dunes-circuit/simulate.py --fresh
python pack-development/eqd-dunes-circuit/validate.py --fresh
python pack-development/eqd-dunes-circuit/validate.py --runtime
```
