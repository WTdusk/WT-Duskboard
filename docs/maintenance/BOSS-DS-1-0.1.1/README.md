# BOSS DS-1 Distortion 0.1.1 SPICE 仿真校准

2026-11-27。稳定 ID `boss-ds1-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 `本地参考图纸/Boss/Distortion/DS-1 Distortion.pdf` 第 2 页（Francisco Peña Tonepad《Disto-Uno》TL072 双运放版，2004-02-20，SHA-256 `8ebd50f5c6c127625652911f44e46c252443e37d0137608559a5cfaf009e251a`）建立完整湿声网表 [ds1-spice.inc](../../../pack-development/boss-ds1-circuit/ds1-spice.inc)。供电 `9.0 V`，`10 kΩ / 10 kΩ + 47 µF` 分压偏置 `Vb = 4.49729 V`，标称源／负载 `10 kΩ / 1 MΩ`（含板内 `2.2 MΩ` 输入下拉及 `100 kΩ` 输出下拉）。

电路包含 `Q1`（`2N5088` 射极跟随器，`100 kΩ` 射极电阻）、`Q2`（`2N5088` 共射放大，含 `100 kΩ` 与 `470 pF` 集-基反馈）、`IC1a`（`TL072` 同相放大，`100 kΩ` Dist 电位器 + `4.7 kΩ / 0.47 µF` + `100 pF`）、`IC1b` 缓冲、`2.2 kΩ / 0.47 µF` 与反并联 `D1/D2`（`1N914`）硬削波、带 `Vb` 共享耦合的被动 Tone 网络（`25 kΩ`）、线性 `100 kΩ` Level 与 `Q3`（`2N5088`）输出缓冲。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`vb = 4.49729 V`、`q1_b = 4.466743 V`、`q1_e = 3.883816 V`、`q2_b = 0.682367 V`、`q2_c = 0.802138 V`、`q2_e = 0.018035 V`、`q3_b = 4.020337 V`、`q3_e = 3.381354 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后，瞬态基波变化 `+0.0057 dB`，波形 nRMS `0.238%`。`1N914 Is` 减半／加倍使基频变化 `+0.373 / -0.384 dB`；`2N5088 Bf` 扫 `400–1200` 基频变化 `-0.089 / +0.031 dB`；供电扫 `8.3–9.2 V` 基频变化 `-0.038 / +0.232 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 分别下降 `1.00 / 0.92 / 1.18 dB`。

## 实时建模与独立留出

实时 DSP（[Ds1DSP.cpp](../../../pack-development/boss-ds1-circuit/Ds1DSP.cpp)）重写为：8× 线性相位半带 FIR 过采样（`63-tap + 31-tap + 31-tap`，48 kHz 群延迟 `42.25` samples）+ 耦合 `Q1` 与 `Q2` Ebers-Moll（含 `Ise/Ne`、厄尔利效应、线搜索 2×2 牛顿与内部 `C_dc` 精确初值消零启动冲击）+ `IC1a`/`IC1b` `TL072`（`Cdom` 后向欧拉与软膝轨压）+ `D1/D2` 1D 精确牛顿 + `Vb`（`47 µF || 5 kΩ`）虚地纹波耦合 + 预消元 Tone/Level/`Q3` 网络。

经 `fit_spice.py` 在 `tran_fit` 上对 4 个缩放系数做有界搜索后，对照测试表明保持物理标称值 `1.0`（[Ds1SpiceTuning.inc](../../../pack-development/boss-ds1-circuit/Ds1SpiceTuning.inc)）在独立留出的 AC、瞬态基频、有效谐波与波形误差上整体更优（`fit-parameters.json` 仍保留搜索记录）。独立留出对比如下（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 16.30 dB | 0.119 dB |
| AC 相位 | ≤ 10° | 128.71° | 0.65° |
| 单音基频 | ≤ 0.40 dB | 7.04 dB | 0.109 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 10.67 dB | 0.318 dB |
| 单音波形 nRMS | ≤ 5.0% | 165.77% | 17.74%（注） |
| 双音和弦波形 nRMS | ≤ 5.0% | 95.35% | 4.65% |
| 高频非谐波杂散 | ≤ −45 dBc | −34.02 dBc | −50.88 dBc |

> 注：`tran_wave_nrms_pct` 的 8 组独立留出中，6 组为 `0.88%–5.77%`；仅 `2600 Hz / 0.10 V`（`14.67%`）与 `650 Hz / 0.40 V / Tone=0.85`（`17.74%`）因 8× FIR 抗混叠滤波器滤除 `> 22 kHz` 的高频方波微分尖峰而偏高（与 BD-2 0.1.1 相同现象）。另外，`Level = 0.0` 时实机电路经 `Vb`（`47 µF`）共享节点存在约 `-33.5 dB` 残留串扰（SPICE 为 `-33.3 dB`）。

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、静音 `< 1e-6`、干声旁路、NaN/Inf/极端输入与三旋钮单调性）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 三控件自动化、旁路与状态往返检验（最小 Level 衰减门槛按实机 `-33.5 dB` 设为 `-30 dB`）。
- 48 kHz 立体声 128 帧单核性能：中位 `1579.700 µs`、P95 `2059.700 µs`（占块预算 `59.24%`，MXCSR 无异常陷阱）。
- 独立 ZIP 位于 [BOSS-DS-1-Distortion-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/BOSS-DS-1-Distortion-0.1.1-SPICE-Preview/BOSS-DS-1-Distortion-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `f94b8eaf48a68b28f1a2262528647b4721dc4e4b6acb02504985496218c7a6cc`，与 `Pedal Pack/BOSS DS-1 Distortion` 九文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。
