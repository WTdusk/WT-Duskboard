# Behringer Centaur Overdrive 0.1.1 SPICE 仿真校准

2026-11-28。稳定 ID `behringer-centaur-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 Klon Centaur 家族公开原理图 Aion FX Refractor v2.0.1（[klon-centaur-refractor.pdf](../../../pack-development/circuit-references/sources/klon-centaur-refractor.pdf) 第 3–8 页），在 ngspice 47 建立完整湿声网表 [centaur-spice.inc](../../../pack-development/behringer-centaur-circuit/centaur-spice.inc)。供电包含 `VA = +9.0 V`（供给 `IC1` `TL072`）、电荷泵倍压/反相轨 `VB = +16.8 V / -VA = -8.8 V`（供给 `IC2` `TL072`）及 `R29/R30 = 27 kΩ + C18 = 47 µF` 分压偏置 `VR = 4.5 V`，标称源／负载 `10 kΩ / 1 MΩ`。

信号链包含：`IC1A` 单位增益输入缓冲（`RPD = 2 MΩ`、`R1 = 10 kΩ`、`C1 = 100 nF`、`R2 = 2 MΩ → VR`）、三路并行分配（低频清音支路 `C3 = 100 nF → R7 = 1.5 kΩ → C16 = 1 µF → R19 = 15 kΩ`；双联 `100 kΩ B` `GAIN B` 清音混叠支路 `R5 = 5.1 kΩ || C4 = 68 nF → R8/C6/R9 → GAIN B → R15+C11 / R17 / R18+C12`；`GAIN A` 驱动支路 `R6 = 10 kΩ || C5 = 68 nF → IC1B` 非反相中频提升与 `R12 = 422 kΩ || C8 = 390 pF`）、反并联锗二极管硬削波（`C9 = 1 µF → R13 = 1 kΩ → 2× 1N34A` 标称 `0.35 V @ 5 mA` → `C10 = 1 µF → R16 = 47 kΩ`）、电荷泵高压 `IC2A` 求和放大（`R20 = 392 kΩ || C13 = 820 pF`）、`IC2B` 有源 Treble 架式均衡（`R22/R24 = 100 kΩ`、`R21 = 1.8 kΩ`、`10 kΩ B` Treble、`R23 = 4.7 kΩ`、`C14 = 3.9 nF`）及 `C15 = 4.7 µF → R25 = 560 Ω → 10 kΩ B` Output。Behringer 量产件与原版 Klon 在二极管（锗 / BAT41 肖特基 / 硅）及电荷泵轨压上的离散度通过灵敏度分析标注。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`VA = 9.0 V`、`VB = +16.8 V`、`VN = -8.8 V`、`VR = u1a = u1b = u2a = u2b = 4.500 V`、`v_clip = 0.0 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后（Gain `0.95`、Treble `0.60`、`500 Hz / 0.22 Vpk`），基频变化 `-0.0000462 dB`、`H3` 变化 `-0.000355 dBc`，波形 nRMS `0.00174%`。灵敏度分析（Gain `0.80`、Treble `0.60`、Output `0.55`、`1000 Hz / 0.18 Vpk`）：`BAT41` 肖特基相对 `1N34A` 锗管基频变化 `+0.194 dB`、`H3` 变化 `+1.233 dBc`；`1N914` 硅管基频提高 `+6.727 dB`；`1N34A Is` 减半／加倍使基频变化 `+0.824 / -0.914 dB`；电荷泵轨压扫 `+18/-9 V` 与 `+15/-7.5 V` 及供电 `8.3 V` 下基频变化 `< 0.00001 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 均平坦下降 `2.32 dB`。

## 实时建模与独立留出

实时 DSP（[CentaurDSP.cpp](../../../pack-development/behringer-centaur-circuit/CentaurDSP.cpp)）重写为：8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 下内部 `384 kHz`，群延迟 `72.25` samples）+ 输入缓冲 2×2 MNA + `Path A/C` 与 `Path B (GAIN B)` 预求逆 3×3 MNA + `IC1B` 有限带宽 `TL072` 与无积分饱和 `DRAIL`（`±3.0 V`）1D 区间牛顿求解 + 反并联 `1N34A` 硬削波 1D 区间牛顿-二分求解 + `IC2A` 电荷泵高压（`+10.8 V / -11.8 V`）求和放大 + `IC2B` 有源 Treble 预求逆 3×3 MNA 与 `C15/R25/10 kΩ B` 输出网络 + 全通路动态共享 `VR`（`C18 = 47 µF`）节点。

纯物理标称参数（[CentaurSpiceTuning.inc](../../../pack-development/behringer-centaur-circuit/CentaurSpiceTuning.inc) 全为 `1.0`，零拟合偏移）在未参与拟合的 5 组 AC、8 组瞬态、2 组衰减双音和弦及 2 组高频混叠探针上独立验收（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 15.611 dB | 0.382 dB |
| AC 相位 | ≤ 10° | 73.73° | 5.458° |
| 单音基频 | ≤ 0.40 dB | 9.618 dB | 0.174 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 7.161 dB | 0.289 dB |
| 单音波形 nRMS | ≤ 5.0% | 109.36% | 3.291% |
| 双音和弦波形 nRMS | ≤ 5.0% | 92.24% | 0.942% |
| 高频非谐波杂散 | ≤ −45 dBc | −21.30 dBc | −47.95 dBc |

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入、快速自动化与三控件单调性）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 三控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `1272.450 µs`、P95 `1546.325 µs`（占 `2666.67 µs` 块预算 `47.72%`）。
- 独立 ZIP 位于 [Behringer-Centaur-Overdrive-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/Behringer-Centaur-Overdrive-Circuit-0.1.1-SPICE-Preview/Behringer-Centaur-Overdrive-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `9c020fff692f9de11bb2cb42b135b2cd9c38a368a41335bbcfb237ee28ac6ba8`，与 `Pedal Pack/Behringer Centaur Overdrive` 八文件逐字节一致。真机听感、二极管/电荷泵批次离散度及外观签收仍待验收。
