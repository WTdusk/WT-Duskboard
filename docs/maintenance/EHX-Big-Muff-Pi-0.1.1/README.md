# EHX Big Muff Pi (Circuit Model) 0.1.1 SPICE 仿真校准记录

- **日期**：2026-11-27
- **Pack ID**：`ehx-big-muff-pi-circuit`
- **Pack 版本**：`0.1.0 -> 0.1.1`（`version.json` 保持 `0.79` 不变）
- **控件槽位**：`gain`（Sustain）、`tone`（Tone）、`aux1`（Volume）
- **参考图纸**：[Big Muff.PDF](../../../本地参考图纸/Electro-Harmonix/Big%20Muff.PDF) 第 1 页（Tonepad Gran Mango 3.1416 Rev.1, Stock Big Muff）

## 1. 离线 SPICE 仿真基准（ngspice 47）

网表：[big-muff-spice.inc](../../../pack-development/ehx-big-muff-pi-circuit/big-muff-spice.inc)

- **拓扑**：`Rsrc=10k`、`Rpd=1M`、`Q1–Q4`（`2N5088`）、`D1–D4`（`1N914`）、四级共射（Q1 输入放大、Q2/Q3 反馈二极管削波、被动分路 Tone、Q4 恢复级）与 100kA Sustain/Volume、100kB Tone、1M 负载。
- **DC 工作点**：
  - `q1_b = 0.6708384 V`, `q1_c = 4.043842 V`, `q1_e = 0.03237022 V`
  - `q2_b = 0.6708384 V`, `q2_c = 4.043842 V`, `q2_e = 0.03237022 V`
  - `q3_b = 0.6680871 V`, `q3_c = 4.018501 V`, `q3_e = 0.03086052 V`
  - `q4_b = 1.777959 V`, `q4_c = 3.885005 V`, `q4_e = 1.126924 V`, `out = 0.0 V`
- **步长稳定性复核**（`2.604 µs -> 1.302 µs`）：`f0_diff_db = +0.000177 dB`，`wave_nrms_pct = 0.114%`。
- **器件与供电灵敏度**：
  - `diode_is_half / double`：`+0.672 / -0.738 dB`
  - `q_bf_400 / 1200`：`-0.149 / +0.050 dB`
  - `vsup_8p3 / 9p2`：`-0.057 / +0.013 dB`
  - `ac_47k_src_10k_load`（100 / 1k / 10k Hz）：`-11.69 / -11.93 / -12.09 dB`

## 2. 实时 DSP 架构与拟合

源码：[MuffDSP.cpp](../../../pack-development/ehx-big-muff-pi-circuit/MuffDSP.cpp)，拟合参数：[MuffSpiceTuning.inc](../../../pack-development/ehx-big-muff-pi-circuit/MuffSpiceTuning.inc)

- 采用 8× 线性相位半带 FIR 过采样（`63-tap Kaiser β=3.5 + 31-tap + 31-tap`，48 kHz 群延迟 `42.25` samples）。
- 全通路采用梯形离散化与牛顿-拉夫逊求解器：`Q1–Q3` 共用 `2N5088` Ebers-Moll（含 `Ise/Ne`、厄尔利效应、米勒电容 `500 pF` 与串联 `0.1 µF + 2× 1N914` 削波求解器），并计入 `Q3` 对被动 Tone（`239 kΩ` 直流负载）及 `C12`（随 `Tone` 初始化直流工作点）的耦合；`Q4` 采用非线性 2×2 牛顿求解。
- 仅在 10 组 `tran_fit` 上运行有界坐标搜索（[fit_spice.py](../../../pack-development/ehx-big-muff-pi-circuit/fit_spice.py)）：
  - `inputScale = 0.98875`, `outputScale = 0.99625`, `diodeIsScale = 1.0`, `bjtBfScale = 1.1375`。

## 3. 独立留出组验收对比

| 指标 | 0.1.0 基线最差 | 0.1.1 校准最差 | 验收门槛 | 结果 |
| --- | --- | --- | --- | --- |
| AC 幅度误差 (`ac_mag_db`) | 51.90 dB | **0.2123 dB** | ≤ 0.75 dB | PASS |
| AC 相位误差 (`ac_phase_deg`) | 207.72° | **0.7685°** | ≤ 10.0° | PASS |
| 瞬态基频误差 (`tran_f0_db`) | 8.18 dB | **0.0271 dB** | ≤ 0.40 dB | PASS |
| 有效谐波误差 (`tran_eff_harm_db`) | 55.41 dB | **0.1917 dB** | ≤ 5.0 dB | PASS |
| 单音波形 nRMS (`tran_wave_nrms_pct`) | 176.97% | **4.9966%** | ≤ 5.0% | PASS |
| 双音和弦 nRMS (`chord_nrms_pct`) | 108.01% | **0.6354%** | ≤ 5.0% | PASS |
| 48 kHz 混叠探针 (`aliasing_dbc`) | -17.51 dBc | **-85.72 dBc** | ≤ -45.0 dBc | PASS |

## 4. 工程验证与交付产物

- **ABI / DSP**：`check_dsp.py` 通过（8–768 kHz、静音、旁路、Sustain/Tone/Volume 响应、NaN/Inf 恢复）。
- **CPU 基准**：`benchmark_dsp.exe`（48 kHz 立体声 128 帧单核）：0.1.1 中位 `3779.900 µs`（P95 `4566.800 µs`，占预算 `141.75%`，MXCSR `0x00009fc0 -> 0x00009fe0` 无异常陷阱；因 8× 全 4 级 BJT 牛顿求解计算量高于 0.1.0 经验曲线 `27.700 µs / 1.04%`，后续可按需评估进一步向量化或局部简化）。
- **打包与宿主回归**：`PedalHostCheck --visual`（20/50/100/200%）、`test_pack_tool.py`（30 tests）、`pack_tool.py validate/package`、`PedalHostCheck --library "Pedal Pack"`（全部 43 个 Pack）与 `0.79` VST3 自动化/旁路/状态往返检验（`check_vst3.exe`）全部通过。
- **独立交付 ZIP**：`release/Packs/EHX-Big-Muff-Pi-Circuit-0.1.1-SPICE-Preview/EHX-Big-Muff-Pi-Circuit-0.1.1-SPICE-Preview.zip`，SHA-256 `85f53cff20b9754dc096b555feb4bea13899c4b7b3d1191da1ae95598b66d473`，已与 `Pedal Pack/EHX Big Muff Pi (Circuit Model)` 逐字节校验一致。
- **待验收项**：真机听感、实际元件离散度与外观仍待签收。
