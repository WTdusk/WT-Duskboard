# Vemuram Jan Ray 0.1.1 SPICE 仿真校准

2026-11-28。稳定 ID `vemuram-jan-ray-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 Aion FX Termina v1.0.1（[timmy-termina.pdf](../../../pack-development/circuit-references/sources/timmy-termina.pdf) 第 3–6 页 Jan Ray 元件对照表）并交叉核对 Music Circuits Jan Ray Build Doc V1.0 与既有控件映射，在 ngspice 47 建立完整湿声网表 [jan-ray-spice.inc](../../../pack-development/vemuram-jan-ray-circuit/jan-ray-spice.inc)。供电 `9.0 V` 经 `D1 (1N5817)` 与 `R11 (100 Ω)` 得到 `VA`，经 `R9 (9.1 kΩ) / R10 (7.5 kΩ) + C9 (47 µF)` 得到非对称偏置 `VB`（静态 `VA = 8.659 V`、`VB = 3.912 V`），标称源／负载 `10 kΩ / 1 MΩ`。

信号链包含：输入级（`RPD = 2.2 MΩ`、`C1 = 47 nF`、`R1 = 1 MΩ → VB`、`C2 = 22 pF → GND`）、`IC1A`（`LM1458N` 标称 `1.0 MHz` 非反相增益级，削波前 `R3 = 9.1 kΩ || (R4 = 680 Ω + 10 kΩ B SAT 微调，逆时针增大饱和)` 串联 `C4 = 39 nF || (50 kΩ B Bass 顺时针增低频 + C5 = 1 µF) → VB`，反馈回路为 `C3 = 47 pF || (R2 = 3.3 kΩ + 500 kΩ B Gain)` 并联固定四管对称 `1N914` 削波 `D2+D3 || D4+D5`）、削波后无源 Treble（`10 kΩ B 顺时针增高频 + R5 = 1.2 kΩ` 与 `C6 = 47 nF → GND`）、`IC1B`（`R7 = 3.3 kΩ → VB`、`R6 = 3.3 kΩ || C7 = 150 pF` 的 2× 级），以及 `C8 = 1 µF` 与 `10 kΩ B` Volume（无 `R8`）。不同批次元件变体（`R2 = 33 kΩ`、`C4 = 33 nF`、`JRC4559D`）通过灵敏度分析标注。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`v9 = 9.0 V`、`va = 8.659 V`、`vb = u1_p = u1_m = u1_out = u2_p = u2_m = u2_out = 3.912 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后（Gain `0.85`、SAT `0.05`、`500 Hz / 0.22 Vpk`），基频变化 `+0.0000480 dB`、`H3` 变化 `+0.000562 dBc`，波形 nRMS `0.00408%`。灵敏度分析（Gain `0.70`、Bass `0.60`、Treble `0.65`、SAT `0.25`、`1000 Hz / 0.15 Vpk`）：`1N914 Is` 减半／加倍使基频变化 `+0.581 / -0.623 dB`、`H3` 变化 `+0.139 / -0.166 dBc`；运放切换至 `JRC4559D`（`4 MHz`）使基频变化 `-0.014 dB`、`H3` 变化 `+0.074 dBc`；`R2 = 33 kΩ` 变体基频变化 `+0.010 dB`、`C4 = 33 nF` 变体基频变化 `-0.150 dB`；供电扫 `8.3–9.2 V` 基频变化 `< 0.00001 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 分别下降 `2.40 / 2.36 / 2.43 dB`。

## 实时建模与独立留出

实时 DSP（[JanRayDSP.cpp](../../../pack-development/vemuram-jan-ray-circuit/JanRayDSP.cpp)）重写为：8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 下内部 `384 kHz`，群延迟 `72.25` samples）+ 输入级预求逆 2×2 梯形 MNA + `IC1A` 有限带宽 `LM1458N`（后向欧拉 `Cdom` 与非对称软膝轨压 `+3.55 V / -2.71 V`）、削波前 `SAT/Bass` 并联网络、对称四管 `1N914` 精确 1D 区间牛顿-二分求解与 `Treble` 负载耦合 + `IC1B` 闭式/软轨压求解与 `C8 / 10 kΩ B` 输出网络 + 全通路动态共享 `VB` 节点（`C9 = 47 µF || 9.1 kΩ || 7.5 kΩ`）。

纯物理标称参数（[JanRaySpiceTuning.inc](../../../pack-development/vemuram-jan-ray-circuit/JanRaySpiceTuning.inc) 全为 `1.0`，零拟合偏移）在未参与拟合的 6 组 AC、8 组瞬态、2 组衰减双音和弦及 2 组高频混叠探针上独立验收（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 10.041 dB | 0.335 dB |
| AC 相位 | ≤ 10° | 334.82° | 4.199° |
| 单音基频 | ≤ 0.40 dB | 9.538 dB | 0.0033 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 11.460 dB | 0.126 dB |
| 单音波形 nRMS | ≤ 5.0% | 94.62% | 0.927% |
| 双音和弦波形 nRMS | ≤ 5.0% | 68.62% | 0.033% |
| 高频非谐波杂散 | ≤ −45 dBc | −26.65 dBc | −58.35 dBc |

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入、快速自动化与五控件单调性含 SAT 微调）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 五控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `918.450 µs`、P95 `1191.095 µs`（占 `2666.67 µs` 块预算 `34.44%`）。
- 独立 ZIP 位于 [Vemuram-Jan-Ray-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/Vemuram-Jan-Ray-Circuit-0.1.1-SPICE-Preview/Vemuram-Jan-Ray-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `39fecaac953e2da1be52d530beac295255d21c7db64f7761c966892d1f8113ce`，与 `Pedal Pack/Vemuram Jan Ray` 八文件逐字节一致。真机听感、不同批次 `R2/C4` 变体离散度及外观签收仍待验收。
