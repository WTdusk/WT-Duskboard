# Paul Cochrane Timmy V2 0.1.1 SPICE 仿真校准

2026-11-28。稳定 ID `paul-cochrane-timmy-v2-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 Aion FX Termina v1.0.1（[timmy-termina.pdf](../../../pack-development/circuit-references/sources/timmy-termina.pdf) 第 3–6 页）所载 Timmy V2 原版元件表与原理图（省略 Termina 衍生 Bass Trim，按第 5 页说明采用原版 `R3 = 3.3 kΩ`，并保持 V2 原版顺时针增大阻值的 Bass / Treble 削减方向），在 ngspice 47 建立完整湿声网表 [timmy-spice.inc](../../../pack-development/paul-cochrane-timmy-v2-circuit/timmy-spice.inc)。供电 `9.0 V` 经 `D1 (1N5817)` 与 `R11 (100 Ω)` 得到 `VA`，经 `R9 (8.2 kΩ) / R10 (10 kΩ) + C9 (47 µF)` 得到非对称偏置 `VB`（静态 `VA = 8.630 V`、`VB = 4.742 V`），标称源／负载 `10 kΩ / 1 MΩ`。

信号链包含：输入级（`RPD = 2.2 MΩ`、`C1 = 39 nF`、`R1 = 510 kΩ → VB`、`C2 = 47 pF → GND`）、`IC1A`（`JRC4559D` 标称 `4 MHz` 非反相增益级，削波前 `R3 = 3.3 kΩ` 串联 `C4 = 39 nF || (50 kΩ C Bass + C5 = 1 µF) → VB`，反馈回路为 `C3 = 100 pF || (R2 = 3.3 kΩ + 1 MΩ A Gain)` 并联三档 `1N914` 削波网络：Up 为 `D6 || (D2+D3)` 对 `D4+D5` 的 1v2 非对称、Center 为 2v2 四管对称、Down 为 `D3 || D4` 的 1v1 两管对称）、削波后无源 Treble 削减（`50 kΩ B + R5 = 1 kΩ` 与 `C6 = 10 nF → GND`）、`IC1B`（`R7 = 10 kΩ → VB`、`R6 = 10 kΩ || C7 = 2.2 nF` 的 2× 高频缓降级），以及 `C8 = 1 µF` 与 `25 kΩ A` Volume（顶部并联 `R8 = 18 kΩ` 修正阻值曲线）。公开资料不含具体序列号实机的原厂图，运放（JRC4559D / LM1458N）与二极管离散度通过灵敏度分析标注。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`v9 = 9.0 V`、`va = 8.630 V`、`vb = u1_p = u1_m = u1_out = u2_p = u2_m = u2_out = 4.742 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后（Up 档、Gain `0.90`、Bass `0.25`、Treble `0.15`、`500 Hz / 0.22 Vpk`），基频变化 `+0.0000637 dB`、`H2/H3` 变化 `+0.000213 / +0.000672 dBc`，波形 nRMS `0.00639%`。灵敏度分析（Up 档、Gain `0.75`、Bass `0.40`、Treble `0.20`、`1000 Hz / 0.15 Vpk`）：`1N914 Is` 减半／加倍使基频变化 `+0.553 / -0.591 dB`、`H2` 变化 `+0.026 / +0.018 dBc`、`H3` 变化 `+0.182 / -0.218 dBc`；运放切换至 `LM1458N`（`1 MHz GBW`）使基频变化 `+0.0006 dB`、`H2/H3` 变化 `+0.066 / -0.057 dBc`；供电扫 `8.3–9.2 V` 变化 `< 0.0002 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 分别下降 `2.78 / 2.78 / 2.85 dB`。

## 实时建模与独立留出

实时 DSP（[TimmyDSP.cpp](../../../pack-development/paul-cochrane-timmy-v2-circuit/TimmyDSP.cpp)）重写为：8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 下内部 `384 kHz`，群延迟 `72.25` samples）+ 输入级预求逆 2×2 梯形 MNA + `IC1A` 有限带宽 `JRC4559D`（后向欧拉 `Cdom` 与非对称软膝轨压 `+2.69 V / -3.54 V`）、削波前 `Bass` 网络、三档 `1N914` 削波（利用对称分压恒等式化简为精确 1D 区间牛顿-二分求解）及 `Treble` 负载耦合 + `IC1B` 闭式/软轨压求解与 `C8 / 25 kΩ A || 18 kΩ` 输出网络 + 全通路动态共享 `VB` 节点（`C9 = 47 µF || 8.2 kΩ || 10 kΩ`）。

纯物理标称参数（[TimmySpiceTuning.inc](../../../pack-development/paul-cochrane-timmy-v2-circuit/TimmySpiceTuning.inc) 全为 `1.0`，零拟合偏移）在未参与拟合的 6 组 AC、9 组瞬态（覆盖 Up / Center / Down 三档）、3 组衰减双音和弦及 2 组高频混叠探针上独立验收（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 11.880 dB | 0.129 dB |
| AC 相位 | ≤ 10° | 363.90° | 0.487° |
| 单音基频 | ≤ 0.40 dB | 5.319 dB | 0.00085 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 5.802 dB | 0.073 dB |
| 单音波形 nRMS | ≤ 5.0% | 110.59% | 0.302% |
| 双音和弦波形 nRMS | ≤ 5.0% | 31.69% | 0.046% |
| 高频非谐波杂散 | ≤ −45 dBc | −25.63 dBc | −55.55 dBc |

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入、快速自动化与五控件单调性含 Clip 三档）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 五控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `1050.850 µs`、P95 `1194.425 µs`（占 `2666.67 µs` 块预算 `39.41%`）。
- 独立 ZIP 位于 [Paul-Cochrane-Timmy-V2-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/Paul-Cochrane-Timmy-V2-Circuit-0.1.1-SPICE-Preview/Paul-Cochrane-Timmy-V2-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `092184cc96d454d35ac748d704daedf96eb1e7f098f092f11df0bf128ea1e806`，与 `Pedal Pack/Paul Cochrane Timmy V2` 八文件逐字节一致。真机听感、运放/二极管批次离散度及外观签收仍待验收。
