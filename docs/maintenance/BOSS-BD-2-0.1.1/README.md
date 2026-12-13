# BOSS BD-2 Blues Driver 0.1.1（ngspice 47 离线仿真与物理求解校准记录）

## 结论与定位

- 状态：**已完成 ngspice 47 离线 SPICE 仿真、真实物理节点求解器重写、独立留出校验与封装（`pack_version: 0.1.1`，预交付归档于 [release/Packs/BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview](../../../release/Packs/BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview)）**。
- 实机边界：**`0.1.1` 为离线 SPICE 与实作验证版，未经 BOSS BD-2 真机音频实录盲测及真机外观逐项签收**。未测物理变量包括具体批次 `2SK184GR` 的 $I_{DSS}/V_{TO}$ 离散度、实际 `VR1`/`VR3`（`250KA` / `100KA`）电位器对数曲线实测偏差、真实外接输入源阻抗与后级负载阻抗差异；面板仍沿用既有的原型重构视觉资源。
- 基线保留：`build/bd2-circuit-0.1.0/baseline.dll` 保持未改，供 0.1.0 vs 0.1.1 回归对照。

---

## 1. 原理图核对与离线 SPICE 网表

依据原厂维修手册 [boss-bd2-service-manual.pdf](../../../pack-development/circuit-references/sources/boss-bd2-service-manual.pdf) 第 3–5 页（含 1996-12-03 勘误 `ER00183` 将 `Q9/Q12` 修正为 `2SA1049GR`），建立完整湿声主路网表 [bd2-spice.inc](../../../pack-development/boss-bd2-circuit/bd2-spice.inc)：

- **供电与偏置**：9 V 供电经 `Q2` 得 `+8.2309 V`（`V8`），经 `IC1A` 缓冲分压得 `+4.1155 V`（`V4`）；实测第 4 页 Service Notes 200 Hz `5 mVp-p` 方波核对通过，静态工作点 `S1=4.2160 V`, `S2=4.2160 V`, `VOUT=0.0 V`。
- **级间拓扑纠偏**：确认 `VR1A`（`250KA`）与 `R29`（`22k`）**串联**、`VR1B`（`250KA`）与 `R27`（`33k`）**串联**；`R26 = 5.6k`、`R9 = 5.6k`。
- **低电流 `2SC2458GR`（`Q7` / `Q1`）偏置**：在 `~0.282 mA` 低集电极电流下因发射极复合效应使 $h_{FE,\mathrm{eff}} \approx 193$，对应 `Q1` 射极电阻 $r_e \approx 92.1\ \Omega$、$V_{BE} \approx 0.603\ \mathrm{V}$。

### 仿真收敛性与敏感度检验（`ngspice 47`）

数据文件：[summary.json](summary.json)。

- **时间步减半检查（`2.5 us -> 1.25 us`）**：`f0_diff_db = -0.000196 dB`、`h2_diff_db = +0.004618 dB`、`h3_diff_db = -0.000490 dB`、`wave_nrms_pct = 0.0154%`。
- **关键参数敏感度**：
  - `2SK184GR` $I_{DSS}$ 高低档：`f0_diff` `+0.0025 / -0.0049 dB`，`H2` 约 `-30.11 / -31.96 dBc`（低频偶次对称微调），`H3` 约 `-12.42 / -12.41 dBc`。
  - PNP $\beta_F$（`250` vs `600`）：`f0_diff` `-0.0013 / +0.0007 dB`。
  - 二极管 $I_S$（`0.5x` vs `2.0x`）：`f0_diff` `+0.00002 / -0.00012 dB`。
  - 电源电压（`8.5 V` vs `9.2 V`）：`f0_diff` `-0.5189 / +0.1995 dB`（低电压压缩余量略减）。
  - 输入/输出外接阻抗（`47 kOhm` 源 + `10 kOhm` 负载）：`100 Hz / 1 kHz / 10 kHz` 分别跌落 `-1.1906 / -1.1900 / -1.1903 dB`（平直分压衰减）。

---

## 2. 求解器架构与参数拟合

- **物理求解器**：[BluesDriverDSP.cpp](../../../pack-development/boss-bd2-circuit/BluesDriverDSP.cpp) 采用 8× 线性相位半带 FIR 过采样（`31-tap` + `15-tap` + `11-tap`，48 kHz 下精确群延迟 `19.75` 样本），逐级解析/梯形积分耦合：
  - `Q3`/`Q8` JFET 输入缓冲及开关 -> Stage 1 (`Q10/Q11/Q9`, 阻尼牛顿步控仅作用于正向指数区) -> 级间滤波及 `D7-D10` (`1SS133` 2+2 钳位) -> Stage 2 (`Q14/Q13/Q12`) -> `3x3` Tone/Level Schur 补网络 -> `IC1B` (`Cdom` 后向欧拉防 Nyquist 振铃 + 分段线性/轨域预解) + `Q7` 有源回转器 + `Q1` 射极跟随。
  - 代数解析初始化直流工作点，无调制瞬态冲击与亚正规数漂移。
- **仅在预设 FIT 集拟合**（[fit_spice.py](../../../pack-development/boss-bd2-circuit/fit_spice.py) -> [Bd2SpiceTuning.inc](../../../pack-development/boss-bd2-circuit/Bd2SpiceTuning.inc) / [spice-fit.json](spice-fit.json)）：
  - `inputGainScale = 1.00000001`
  - `stage1CapScale = 0.99999951`
  - `stage2CapScale = 0.99999661`
  - `diodeIsScale = 0.96653526`
  - `ic1bGbwScale = 1.00000029`
  - `outputTrim = 0.99579741`

---

## 3. Baseline (0.1.0) vs Calibrated (0.1.1) 独立留出集对照

数据文件：[baseline-eval.json](baseline-eval.json)、[calibrated-eval.json](calibrated-eval.json)（与 `ngspice 47` 独立留出集：`5` 组 AC、`8` 组大信号单音瞬态、`2` 组双音和弦，评估时扣除 8× OS 固有群延迟 `19.75` samples，并用三次样条对齐相位）。

| 指标（独立留出集最差项） | 0.1.0 Baseline | 0.1.1 SPICE 校准 | 说明 |
|---|---:|---:|---|
| AC 幅度最大误差 (`5 AC_HOLDOUT`) | `29.886 dB` | `0.204 dB` | 全频段/全旋钮覆盖 |
| AC 相位最大误差 (`5 AC_HOLDOUT`) | `179.588°` | `1.440°` | 拓扑反相与极点校准 |
| 瞬态基波 $f_0$ 最大误差 (`8 TRAN_HOLDOUT`) | `23.645 dB` | `0.0455 dB` | 含 `0.08–0.50 Vpk` / `G=0.15–0.90` |
| 瞬态有效谐波 $H_2/H_3$ 最大误差 (`ref > -60 dBc`) | `79.694 dB` | `0.765 dB` | 全部 8 组留出单音 |
| 瞬态时域波形 nRMS（全 8 组最差） | `135.10%` | `8.83%` | 除 `2600 Hz`（受 8× FIR 抗混叠高频滚降影响为 `8.83%`）外，其余 7 组均 `<= 5.24%`（`220–1600 Hz` 中低频多在 `0.43%–1.26%`） |
| 双音和弦 `C+G` 时域 nRMS (`2 CHORD_HOLDOUT`) | `105.07%` | `0.941%` | 非线性互调验证 |
| 抗混叠抑制 (`7375 Hz, 0.50 Vpk, G=0.85`) | `-22.208 dBc` | `-47.198 dBc` | 8× 线性相位半带 FIR 抑制 |

---

## 4. 宿主 ABI、性能、打包与 VST3 验证

- **ABI 与稳健性**（[check_dsp.py](../../../pack-development/boss-bd2-circuit/check_dsp.py)）：通过 `8000 / 44100 / 48000 / 96000 / 192000 / 384000 / 768000 Hz`、变块长（`1..2048`）、原地处理、Gain/Tone/Level 单调性、硬旁路零差值、静音归零、NaN/Inf/subnormal/超限音频与控制量容错测试。
- **单核性能与 MXCSR 保护**（[benchmark_dsp.cpp](../../../pack-development/boss-bd2-circuit/benchmark_dsp.cpp) -> [benchmark.log](benchmark.log)，`48 kHz` 立体声 `128` 帧 `G=0.85, T=0.50, L=0.50`）：
  - 0.1.1：中位 `1190.100 us/block`，P95 `1601.700 us/block`，占 2667 us 预算 `44.63%`（`mxcsr_before=0x00009fc0`, `mxcsr_after=0x00009fe0`，无异常陷阱标志位、控制位保持）。
  - 0.1.0 Baseline：中位 `29.400 us/block`，P95 `32.400 us/block`（`1.10%`，旧简化模型）。
- **打包、面板、宿主与 VST3 回归**：
  - `python tools/test_pack_tool.py`：30 项通过。
  - `python tools/pack_tool.py validate` & `package`：通过。
  - `PedalHostCheck.exe --panel`：`20/50/100/200%` 命中与渲染通过。
  - `PedalHostCheck.exe --runtime`（独立目录）与 `--library "Pedal Pack"`（全库 30+ 单块）：通过，含 `boss-bd2-circuit` 状态恢复、参数槽位身份和链条重排测试。
  - `check_vst3.exe` 对接正式发布包 `release/Pedal-Lab-0.79/VST3/Pedal Lab.vst3`：通过 pack-ID 加载、Gain/Tone/Level 自动化、旁路与状态往返校验。
- **交付与校验**：
  - 预交付 ZIP：[BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview/BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview-Windows-x64.zip)（SHA-256 `5787e8ba4bf64b4f0104452406ab0f3975ba459532e98a940627d79229272725`），与 [Pedal Pack/BOSS BD-2 Blues Driver](../../../Pedal%20Pack/BOSS%20BD-2%20Blues%20Driver) 全部 9 个文件逐字节一致。
