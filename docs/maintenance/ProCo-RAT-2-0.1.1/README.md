# ProCo RAT 2 [DSP Model] 0.1.1 SPICE 仿真校准

2026-11-27。稳定 ID `proco-rat2-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 Aion FX Helios（RAT 家族重绘）与 ElectroSmash ProCo RAT 元件表，并交叉核对仓库内 `pack-development/circuit-references/sources/life-pedal-parentheses.pdf` 第 3 页（LM308 核心段），建立完整湿声网表 [rat2-spice.inc](../../../pack-development/proco-rat2-circuit/rat2-spice.inc)。供电 `9.0 V`，`100 kΩ / 100 kΩ + 4.7 µF` 分压偏置 `Vb`，标称源／负载 `10 kΩ / 1 MΩ`。

信号链包含：输入级（`1 MΩ / 22 nF / 1 kΩ / 1 nF / 1 MΩ → Vb`）、`IC1`（`LM308` 压摆率受限非反相增益级，外接 `30 pF` 补偿电容对应标称 `0.30 V/µs`、`47 Ω + 2.2 µF || 560 Ω + 4.7 µF` 双 RC 接地支路、`100 kΩ A` Distortion 与 `100 pF` 反馈）、硬削波级（`4.7 µF / 1 kΩ` 与反并联 `2× 1N914` 对地）、无源反向 Filter（`1.5 kΩ + 100 kΩ A` 串阻接 `3.3 nF || 1 MΩ` 对地，顺时针增大阻抗使声音更暗），以及 `Q1`（`2N5458` JFET 源极跟随输出缓冲，`10 kΩ` 源极电阻）、`1 µF` 隔直与 `100 kΩ A` Volume。公开资料不含目标批次的原厂维修图，不同年代运放（LM308 / OP07）与 JFET 离散度差异通过灵敏度分析标注。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`vp = 9.0 V`、`vb = u1_p = u1_m = u1_out = 4.5 V`、`v_clip ≈ 0 V`、`v_filt ≈ 0 V`、`q1_s = 2.0878 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后（Dist `0.95`、Filter `0.30`、`500 Hz / 0.22 Vpk`），基频变化 `+0.0000175 dB`、`H2/H3` 变化 `+0.086 / +0.00013 dBc`，波形 nRMS `0.0379%`。灵敏度分析（Dist `0.80`、Filter `0.35`、`1000 Hz / 0.15 Vpk`）：`1N914 Is` 减半／加倍使基频变化 `+0.416 / -0.437 dB`；压摆率扫 `0.15–0.60 V/µs`（慢 LM308 至 OP07 级）使基频变化 `-0.015 / +0.008 dB`、`H2` 变化 `-0.222 / -0.746 dBc`；`2N5458 Vto` 扫 `-1.5 V / -4.0 V` 使基频变化 `-0.290 / +0.193 dB`、`H2` 变化 `+4.29 / -2.50 dBc`；供电扫 `8.3–9.2 V` 使基频变化 `-0.085 / +0.023 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 分别下降 `10.58 / 10.85 / 18.08 dB`。

## 实时建模与独立留出

实时 DSP（[RatDSP.cpp](../../../pack-development/proco-rat2-circuit/RatDSP.cpp)）重写为：8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 下内部 `384 kHz`，群延迟 `72.25` samples）+ 输入级预求逆 3×3 梯形 MNA + `LM308` 压摆率受限（`tanh` 跨导饱和 + 梯形 `30 pF` 补偿 + `±3.0 V` 软膝轨压）1D 牛顿求解 + 反并联 `2× 1N914`（含 `Rs` 与 `8 pF` 结电容）与无源 Filter 戴维南耦合 1D 牛顿求解 + `2N5458` 精确静态点交流偏移 `dvS` 1D 牛顿求解与 `100 kΩ A` Volume 输出网络。

纯物理标称参数（[RatSpiceTuning.inc](../../../pack-development/proco-rat2-circuit/RatSpiceTuning.inc) 全为 `1.0`，零拟合偏移）在未参与拟合的 5 组 AC、8 组瞬态、2 组衰减双音和弦及 2 组高频混叠探针上独立验收（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 31.386 dB | 0.447 dB |
| AC 相位 | ≤ 10° | 340.85° | 1.249° |
| 单音基频 | ≤ 0.40 dB | 8.898 dB | 0.009 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 16.458 dB | 0.753 dB |
| 单音波形 nRMS | ≤ 5.0% | 104.74% | 5.65%（除 2600 Hz 外 7 组 `0.009%–1.08%`） |
| 双音和弦波形 nRMS | ≤ 5.0% | 77.29% | 0.853% |
| 高频非谐波杂散 | ≤ −45 dBc | −20.23 dBc | −45.16 dBc |

注：`2600 Hz / Filter=0.15` 强硬削波留出组受 8× FIR 抗混叠滤除 `> 22.7 kHz` 奇次谐波影响，波形 nRMS 为 `5.65%`（该组基频仅差 `0.009 dB`、H3 差 `0.18 dB`），其余 7 组瞬态留出波形 nRMS 均在 `0.009%–1.08%` 之间。

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入、快速自动化与三控件单调性）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 三控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `1115.850 µs`、P95 `1255.565 µs`（占 `2666.67 µs` 块预算 `41.84%`）。
- 独立 ZIP 位于 [ProCo-RAT-2-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/ProCo-RAT-2-Circuit-0.1.1-SPICE-Preview/ProCo-RAT-2-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `4c0e47068b3131f06ab939c26193304a92d0c83a39663b17bc080d83e4fe064f`，与 `Pedal Pack/ProCo RAT 2 [DSP Model]` 八文件逐字节一致。真机听感、LM308/OP07 与 JFET 批次离散度及外观签收仍待验收。
