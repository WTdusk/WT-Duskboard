# Ibanez TS808 (Circuit Model) 0.1.2 SPICE 仿真校准

2026-11-27。稳定 ID `ibanez-ts808-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 `本地参考图纸/Ibanez/TS-808 (Original).pdf`（Steve Cerutti 重绘，SHA-256 `fcc1f627d65ae15c49b3f7f23220a31b146cb6d6cadc0732dce79555145154e0`，与 `ts808-cerutti-schematic.pdf` 一致），并交叉核对 `本地参考图纸/Ibanez/TS-9 _ TS-808.PDF`（Tonepad El Griton 2.2）与 `aion-stratus-schematic.pdf`（Aion FX Stratus 第 6 页），建立完整湿声网表 [ts808-spice.inc](../../../pack-development/ibanez-ts808-circuit/ts808-spice.inc)。供电 `9.0 V`，`10 kΩ / 10 kΩ + 47 µF` 分压偏置 `Vr`，标称源／负载 `10 kΩ / 1 MΩ`。

信号链包含：`Q1`（`2SC1815` 射极跟随缓冲，`20 nF / 1 kΩ / 510 kΩ / 10 kΩ` 与 `1 µF / 10 kΩ` 耦合）、`IC1a`（`JRC4558D` 同相过载级，`4.7 kΩ + 47 nF` 反相支路、`51 kΩ + 500 kΩ A` 对数 Overdrive、并联 `51 pF` 与反并联 `2× 1N914` 软削波）、`IC1b`（`JRC4558D` 有源 Tone，`1 kΩ / 10 kΩ / 220 nF` 输入低通、`20 kΩ W` 曲线 Tone 电位器、抽头 `220 nF + 220 Ω` 对地及 `1 kΩ` 反馈），以及 `1 µF + 1 kΩ + B100K` 线性 Level、`Q2`（`2SC1815` 输出缓冲）与 TS-808 标志性 `100 Ω / 10 µF / 10 kΩ` 输出级。电子旁路 JFET（`2SK30A`）未计入湿声网表；不同参考图的 `C1`（`20/22/27 nF`）及电位器曲线（`500kA/B`、`20kW/B`、`100kB/A`）差异已在记录中标明。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`vp = 9.0 V`、`vr = 4.4849 V`、`q1_b = q2_b = 3.7138 V`、`q1_e = q2_e = 3.1000 V`、`u1a/u1b = 4.4849 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后，瞬态基波变化 `+0.000192 dB`，波形 nRMS `0.00766%`。灵敏度分析：`1N914 Is` 减半／加倍使基频变化 `+0.415 / -0.435 dB`；`2SC1815 Bf` 扫 `100–400` 使基频变化 `-0.266 / +0.138 dB`；供电扫 `8.3–9.2 V` 使基频变化 `-0.020 / +0.005 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 分别下降 `1.06 / 1.11 / 1.11 dB`。

## 实时建模与独立留出

实时 DSP（[Ts808DSP.cpp](../../../pack-development/ibanez-ts808-circuit/Ts808DSP.cpp)）重写为：16× 线性相位半带 FIR 过采样（`63-tap + 31-tap + 31-tap + 15-tap`，48 kHz 群延迟 `43.125` samples）+ `Q1` 预求逆 3×3 梯形 MNA + `IC1a` 有限带宽 `JRC4558D`（`Cdom` 后向欧拉、软膝轨压与 `Rout = 50 Ω`）及 `2× 1N914`（含 `Rs` 与 `2× Cjo`）精确 1D 区间牛顿求解 + `IC1b` 预求逆 4×4 有源 Tone 网络 + `Level`/`Q2`/输出负载预求逆 5×5 网络。

纯物理标称参数（[Ts808SpiceTuning.inc](../../../pack-development/ibanez-ts808-circuit/Ts808SpiceTuning.inc) 全为 `1.0`，无需拟合偏移）在未参与拟合的 5 组 AC、8 组瞬态、2 组衰减双音和弦及 2 组高频混叠探针上独立验收，全部通过预定门槛（逐组数据见 [0.1.1 基线](baseline-final.json) 与 [0.1.2 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.1 | 0.1.2 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 8.875 dB | 0.333 dB |
| AC 相位 | ≤ 10° | 380.16° | 2.284° |
| 单音基频 | ≤ 0.40 dB | 3.551 dB | 0.021 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 4.610 dB | 0.032 dB |
| 单音波形 nRMS | ≤ 5.0% | 165.80% | 0.547% |
| 双音和弦波形 nRMS | ≤ 5.0% | 53.02% | 0.871% |
| 高频非谐波杂散 | ≤ −45 dBc | −10.57 dBc | −77.92 dBc |

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入、快速自动化与三旋钮单调性）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 三控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `508.000 µs`、P95 `662.400 µs`（占块预算 `19.05%`，MXCSR 无异常陷阱）。
- 独立 ZIP 位于 [Ibanez-TS808-Circuit-0.1.2-SPICE-Preview-Windows-x64.zip](../../../release/Packs/Ibanez-TS808-Circuit-0.1.2-SPICE-Preview/Ibanez-TS808-Circuit-0.1.2-SPICE-Preview-Windows-x64.zip)，SHA-256 `c35bc5b8303ab595a43d39a8a5cb3a6f3af9f832cce5208ae67d347643cb08ce`，与 `Pedal Pack/Ibanez TS808` 九文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。
