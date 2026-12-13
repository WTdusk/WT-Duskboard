# Marshall Blues Breaker (Circuit Model) 0.1.1 SPICE 仿真校准

2026-11-27。稳定 ID `marshall-blues-breaker-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 `本地参考图纸/Marshall/Blues Breaker.PDF`（Tonepad Blues Bkr Rev.1，2003-11-22，SHA-256 `2d325322e3b3a7bd3306f7654c90cb767b19c82901c75f9243c298998c8ff086`）建立完整湿声网表 [blues-breaker-spice.inc](../../../pack-development/marshall-blues-breaker-circuit/blues-breaker-spice.inc)。供电 `9.0 V`，`47 kΩ / 47 kΩ + 100 µF` 分压偏置 `Vb = 4.5 V`，标称源／负载 `10 kΩ / 1 MΩ`（含板内 `2.2 MΩ` 输入下拉及 `1 MΩ` 输出下拉）。

两级运放采用 `TL072_SEC`（`GBW = 3 MHz`、`Rout = 50 Ω`、`DRAIL` 钳位）；`Gain` 为 `100 kΩ` 线性双工位连接（`IC1a` 反馈与级间 `0.1 µF + 10 kΩ` 串联），`IC1b` 反馈为 `220 kΩ` 并联 `6.8 kΩ + 4× 1N914`（反向并联双串），`Tone` 为带 `0.01 µF` 对 `Vb` 及 `6.8 kΩ + 0.01 µF` 负载的 `25 kΩ` 线性网络，`Volume` 为 `100 kΩ` 对数电位器（12 点约 10%）。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点 `vp = 9.0 V`、`vb = u1a_p = u1a_m = u1a_out = u1b_m = u1b_out = tone_node = vol_w = 4.5 V`、`out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后，瞬态基波变化 `+0.000265 dB`，波形 nRMS `0.0109%`。`1N914 Is` 减半／加倍使基频变化 `+0.436 / -0.460 dB`；供电扫 `8.3–9.2 V` 在标称削波工况基频变化 `< 1e-7 dB`；改为 `47 kΩ` 源／`10 kΩ` 负载后，100 Hz、1 kHz、10 kHz 分别下降 `8.28 / 5.97 / 5.91 dB`。

## 实时建模与独立留出

实时 DSP（[BluesBreakerDSP.cpp](../../../pack-development/marshall-blues-breaker-circuit/BluesBreakerDSP.cpp)）重写为：16× 线性相位半带 FIR 过采样（`63-tap + 31-tap + 31-tap + 15-tap`，48 kHz 群延迟 `43.125` samples）+ `IC1a` 2×2 线性联立求解（含 `Cdom` 后向欧拉有限带宽与软膝轨压钳位）+ `IC1b` 耦合 1D 精确牛顿二极管求解 + 预消元 Tone/Volume/输出负载网络。

仅在 10 组预设 `tran_fit` 工况下对 4 个有界缩放系数做坐标搜索，仅 `inputScale` 微调至 `1.001875`，其余保持 `1.0`（[fit-parameters.json](fit-parameters.json)）。在未参与拟合的 5 组 AC、8 组瞬态、2 组衰减双音和弦及 2 组高频混叠探针上独立验收，全部通过预定门槛（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 21.59 dB | 0.064 dB |
| AC 相位 | ≤ 10° | 72.88° | 3.69° |
| 单音基频 | ≤ 0.40 dB | 20.47 dB | 0.017 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 25.39 dB | 0.040 dB |
| 单音波形 nRMS | ≤ 5.0% | 970.65% | 0.876% |
| 双音和弦波形 nRMS | ≤ 5.0% | 833.42% | 0.256% |
| 高频非谐波杂散 | ≤ −45 dBc | −11.23 dBc | −50.96 dBc |

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入与三旋钮单调性）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 三控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `659.100 µs`、P95 `1015.800 µs`（占块预算 `24.72%`，MXCSR 无异常陷阱）。
- 独立 ZIP 位于 [Marshall-Blues-Breaker-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/Marshall-Blues-Breaker-0.1.1-SPICE-Preview/Marshall-Blues-Breaker-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `30ae54f10c8165fc44ea43bae8f22073e7af469749dd0c258266071413612d56`，与 `Pedal Pack/Marshall Blues Breaker (Circuit Model)` 八文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。
