# BOSS OD-3 OverDrive 0.1.1（ngspice 47 离线仿真与物理求解校准记录）

## 结论与定位

- 状态：**已完成 ngspice 47 离线 SPICE 仿真、物理节点求解器重写、独立留出校验与封装（`pack_version: 0.1.1`，预交付归档于 [release/Packs/BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview](../../../release/Packs/BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview)）**。
- 实机边界：**`0.1.1` 为离线 SPICE 与实作验证版，未经 BOSS OD-3 真机音频盲测及真机外观签收**。未测物理变量包括具体批次 `2SK184-GR` $I_{DSS}/V_{TO}$ 离散度、`1N4001` 结电容批次差异、`100kA Drive` / `10kB Tone` / `100kB Level` 电位器实测曲线及外接源/负载阻抗；面板沿用既有原型重建资源。
- 基线保留：`build/od3-circuit-0.1.0/baseline.dll` 保持未改，供 0.1.0 vs 0.1.1 对照。

---

## 1. 原理图核对与离线 SPICE 网表

依据本地原理图 `本地参考图纸/Boss/Distortion/OD-3 OverDrive.pdf`（J. Luja 2002 Rev 2），建立完整湿声网表 [od3-spice.inc](../../../pack-development/boss-od3-circuit/od3-spice.inc)：

- **图纸关键核对与修正**：
  1. **IC1A（`1/2 M5218AL`）同相放大纠偏**：Rev 2 重绘图将 `R25 (47k)` 误连至反相端（会造成 `-16.8 dB` 衰减且令 `C14 (10uF) + R24 (1k)` 处于虚地无效）；按实机增益（`Drive=0` 时约 `+10 dB`、9:00–10:00 达单位增益）、`R23 (150k)` 对 `VB` 偏置及广为验证的 `C14` 低频裁剪特性，修正为同相放大（`C15 -> R25 (47k) -> +` 与 `R23 (150k)` 偏置至 `VB`，`R15 (6.8k)` 反馈与 `R24 (1k) + C14 (10uF)` 对地，提供 `+17.8 dB` 增益）。
  2. **Q15 级 `C24 (0.47uF)` 串联隔直与 `D6/D7 (1N4001)` 结电容**：确认 `C24 (0.47uF)` 串联在 `D6/D7` 与 `Q15` 漏极之间以保持 `Q15` 静态工作点（`q15_g = 0 V`, `q15_d = 6.194 V`），且 `1N4001` 的 `2 × 25.8 pF` 结电容经 `Q15` 米勒倍增后显著影响 `5–10 kHz` 滚降。
  3. **Tone（`10kB`）方向修正**：修正 0.1.0 版本 Tone 电位器高端/低端反接问题（`Tone` 顺时针增大向 `C13 (33nF)` 靠拢变亮）。
- **静态工作点（`ngspice 47`）**：`V9 = 9.000 V`、`VB = 4.4815 V`、`Q8s = 5.0183 V`、`Q10s = 5.0183 V`、`Q13g = 4.5000 V`、`Q14g = nA = 4.5940 V`、`Qs = 5.1298 V`、`Q13d = 8.3463 V`、`Q15g = 0.000 V`、`Q15s = 0.6174 V`、`Q15d = 6.1935 V`、`ICA/ICB = 4.4815 V`、`Q1b = 4.3137 V`、`Q1e = 3.7255 V`、`Vout = 0.0 V`。

### 仿真收敛性与敏感度检验（`ngspice 47`）

数据文件：[summary.json](summary.json)。

- **时间步减半（`2.60 us -> 1.30 us`）**：`f0_diff_db = +0.000113 dB`、`h2_diff_db = +0.00329 dB`、`h3_diff_db = +0.00101 dB`、`wave_nrms_pct = 0.0149%`。
- **关键参数敏感度**：
  - `2SK184-GR` $I_{DSS}$ 低/高档：`f0_diff` `-0.0356 / +0.0824 dB`，`H2` `-57.44 / -61.84 dBc`，`H3` `-14.67 / -14.56 dBc`。
  - `2SA1048` PNP $\beta_F$（`150` vs `400`）：`f0_diff` `-0.0034 / +0.0023 dB`。
  - `D6/D7` 替换为 `1N914`：`f0_diff = +1.196 dB`（确认 `1N4001` 导通压降与结电容对第二级削波余量的可观测影响）。
  - 电源电压（`8.5 V` vs `9.2 V`）：`f0_diff` `-0.0065 / +0.0024 dB`。
  - 外接源/负载阻抗（`47 kOhm` 源 + `10 kOhm` 负载）：`100 Hz / 1 kHz / 10 kHz` 跌落 `-1.252 / -1.248 / -1.248 dB`。

---

## 2. 物理求解器与参数拟合

- **物理求解器**：[Od3DSP.cpp](../../../pack-development/boss-od3-circuit/Od3DSP.cpp) 采用 4× 线性相位半带 FIR 过采样（`31-tap` + `15-tap`，48 kHz 下精确群延迟 `18.5` 样本），含：
  - 自洽代数直流初始化（联立求解 `VB` 与 `Q1` 基极偏置电流，零上电冲击）。
  - `Q8` -> `Q9 (150 Ohm)` -> `Q10` + 桥接前置整形 `[vs10, vg13]` 直接 2×2 牛顿耦合求解（消除 `C30/C22` 子采样滞后）与 `D9/D12 (1N914)` 钳位。
  - Stage 1 差分 `Q13/Q14` + `Q11 (2SA1048)` + `D10/D11 (1N914)` + `100kA Drive` 4×4 耦合求解。
  - Stage 2 共源 `Q15` + `D6/D7 (1N4001 含 51.6 pF 结电容)` + `C24 (0.47uF)` + `Cgd (4 pF)` 4×4 耦合求解。
  - 预求逆 `IC1A / IC1B (M5218AL)` 运放级（后向欧拉 `Cdom` 与轨域钳位）及无抵消误差 `Tone (10kB) + Level (100kB) + Q4 + Q1 (2SC2458G)` 精确 `Q1` 基极阻抗耦合（修复 `Level = 1.0` 时 `C6` 负载失真）。
- **仅在预设 FIT 集拟合**（[fit_spice.py](../../../pack-development/boss-od3-circuit/fit_spice.py) -> [Od3SpiceTuning.inc](../../../pack-development/boss-od3-circuit/Od3SpiceTuning.inc) / [spice-fit.json](spice-fit.json)）：
  - `inputGainScale = 1.00032`、`drvTaperPow = 0.99520`、`d914IsScale = 1.00252`、`d4001IsScale = 1.00134`、`opGbwScale = 0.99954`、`outputTrim = 0.99986`（全部落在 `±0.5%` 物理微调区间）。

---

## 3. Baseline (0.1.0) vs Calibrated (0.1.1) 独立留出集对照

数据文件：[baseline-eval.json](baseline-eval.json)、[calibrated-eval.json](calibrated-eval.json)（与 `ngspice 47` 独立留出集：`5` 组 AC `30 Hz–15 kHz` 相干多音、`8` 组大信号单音瞬态、`2` 组双音和弦，扣除 4× OS 群延迟 `18.5` samples）。

| 指标（独立留出集最差项） | 0.1.0 Baseline | 0.1.1 SPICE 校准 | 说明 |
|---|---:|---:|---|
| AC 幅度最大误差 (`5 AC_HOLDOUT`, `30 Hz–15 kHz`) | `22.187 dB` | `0.338 dB` | 含 Tone/Level/Drive 组合 |
| AC 相位最大误差 (`5 AC_HOLDOUT`, `30 Hz–15 kHz`) | `68.559°` | `3.105°` | 全频段相位对齐 |
| 瞬态基波 $f_0$ 最大误差 (`8 TRAN_HOLDOUT`) | `5.056 dB` | `0.0109 dB` | `0.08–0.50 Vpk` / `G=0.15–0.90` |
| 瞬态有效谐波 $H_2/H_3$ 最大误差 (`ref > -60 dBc`) | `31.802 dB` | `0.166 dB` | 全部 8 组留出单音 |
| 瞬态时域波形 nRMS（全 8 组最差） | `114.80%` | `0.677%` | 全频段均 `< 0.7%` |
| 双音和弦 `C+G` 时域 nRMS (`2 CHORD_HOLDOUT`) | `42.37%` | `0.778%` | 非线性互调验证 |
| 抗混叠抑制 (`7375 Hz, 0.50 Vpk, G=0.85`) | `-38.449 dBc` | `-33.305 dBc` | 4× 线性相位 FIR（`192 kHz`） |

---

## 4. 宿主 ABI、性能、打包与 VST3 验证

- **ABI 与稳健性**（[check_dsp.py](../../../pack-development/boss-od3-circuit/check_dsp.py)）：通过 `8000..768000 Hz` 七采样率、变块长、原地处理、三旋钮单调性（含修复后的 Tone 方向）、硬旁路零差值、静音归零与非法输入容错测试。
- **单核性能与 MXCSR 保护**（[benchmark_dsp.cpp](../../../pack-development/boss-od3-circuit/benchmark_dsp.cpp) -> [benchmark.log](benchmark.log)，`48 kHz` 立体声 `128` 帧 `G=0.85, T=0.50, L=0.50`）：
  - 0.1.1：中位 `1276.600 us/block`，P95 `1713.600 us/block`，占 2667 us 预算 `47.87%`（`mxcsr_before=0x00009fc0`, `mxcsr_after=0x00009fe0`，无异常陷阱、控制位保持）。
  - 0.1.0 Baseline：中位 `45.600 us/block`，P95 `74.200 us/block`（`1.71%`，旧简化近似模型）。
- **打包、面板、宿主与 VST3 回归**：
  - `pack_tool.py validate` & `package`：通过。
  - `PedalHostCheck.exe --panel`：`20/50/100/200%` 命中与渲染通过。
  - `PedalHostCheck.exe --runtime`（独立目录）与 `--library "Pedal Pack"`（全库）：通过。
  - `check_vst3.exe` 对接正式发布包 `release/Pedal-Lab-0.79/VST3/Pedal Lab.vst3`：通过 pack-ID 加载、Drive/Tone/Level 自动化、旁路与状态往返检验。
- **交付与校验**：
  - 预交付 ZIP：[BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview/BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview-Windows-x64.zip)（SHA-256 `3d2236f5ae6860401ab1d181259589257bf7c0d22cca400fa254a880dfee2263`），与 [Pedal Pack/BOSS OD-3 OverDrive](../../../Pedal%20Pack/BOSS%20OD-3%20OverDrive) 全部 9 个文件逐字节一致。
