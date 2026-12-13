# Fulltone OCD v2 0.1.1 SPICE 仿真校准

2026-11-27。稳定 ID `fulltone-ocd-v2-circuit`，目标宿主 Pedal Lab 0.79（`version.json` 未改动）。

## 电路与离线实验

依据 `build/ocd-v2-circuit-0.1.0/ggg-ocdist-1.png`（JD Sleep General Guitar Gadgets 2018-07-28 重绘），并交叉核对 `本地参考图纸/Fulltone/OCD 2.pdf`（PCB）、`OCD 3.gif`（Stratotrasto Rev 4）、`OCD 1.pdf`（Handmades 2008）与 `build/ocd-v2-circuit-0.1.0/circuit-study.pdf`（DAFx26），建立完整湿声网表 [ocd-spice.inc](../../../pack-development/fulltone-ocd-v2-circuit/ocd-spice.inc)。供电 `9.0 V`，`10 kΩ / 10 kΩ + 22 µF` 分压偏置 `Vb`，标称源／负载 `10 kΩ / 1 MΩ`。

信号链包含：输入耦合（`1 MΩ / 22 nF / 10 kΩ / 470 kΩ → Vb`）、`IC1a`（`TL082` 同相过载级，`68 nF + 2.2 kΩ` 对地支路、`18 kΩ + 500 kΩ A` 对数 Drive 与并联 `220 pF` 反馈）、削波级（`10 kΩ` 串阻、`1 nF` 对 `Vb` 电容、`Q1/Q2 2N7000` 栅源短接体二极管与 `D3 1N34A` 锗二极管构成非对称削波、`10 kΩ` 隔离电阻）、`IC1b`（`TL082` 同相后级增益，`100 nF + 39 kΩ` 对地与 `150 kΩ || 220 pF` 反馈），以及输出级（`1 µF` 耦合、LP `33 kΩ`／HP `33 kΩ || 22 kΩ = 13.2 kΩ` 切换、`47 nF + 10 kΩ B` 线性 Tone 与 `500 kΩ A` 对数 Volume）。不同参考图在 `C1`（`20/22 nF`）、`C3`（`68/100 nF`）、`C4`（`1/10 nF`）与 Drive 电位器（`500 kΩ / 1 MΩ`）上的版本差异已记录并通过灵敏度分析评估；真机增强旁路缓冲未计入湿声网表。

ngspice 47 RC 冒烟通过（截止点 `0.7071068`、阶跃一时间常数 `0.632120 V`）。主电路 DC 工作点：`vp = 9.0 V`、`vb = u1a_p = u1a_m = u1a_out = v_clip = u1b_p = u1b_m = u1b_out = 4.5 V`、`n_q2s = 4.5 V`、`tone_node = out = 0.0 V`。固定主步长 `2.604 µs` 减半至 `1.302 µs` 后（HP、Drive `0.85`、`1200 Hz / 0.15 Vpk`），基频变化 `+0.000532 dB`、`H2/H3` 变化 `-0.0021 / +0.0036 dBc`，波形 nRMS `0.0511%`。灵敏度分析（LP、Drive `0.70`、`1000 Hz / 0.15 Vpk`）：`2N7000` 体二极管 `Is` 减半／加倍使基频变化 `+0.280 / -0.290 dB`、`H2` 变化 `-0.165 / +0.174 dBc`；`1N34A Is` 减半／加倍使基频变化 `+0.213 / -0.217 dB`、`H2` 变化 `+0.671 / -0.753 dBc`；供电扫 `8.3–9.2 V` 使基频变化 `-0.095 / +0.023 dB`、`H2` 变化 `-0.441 / +0.148 dBc`；切换至 DAFx26/OCD1 电容（`C3=100 nF, C4=10 nF`）使基频变化 `-0.049 dB`、`H2/H3` 变化 `+0.925 / -0.404 dBc`；改为 `47 kΩ` 源／`10 kΩ` 负载后，受无源 `500 kΩ` Volume 电位器输出阻抗影响，100 Hz、1 kHz、10 kHz 均下降约 `20.0 dB`。

## 实时建模与独立留出

实时 DSP（[OcdDSP.cpp](../../../pack-development/fulltone-ocd-v2-circuit/OcdDSP.cpp)）重写为：8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 下内部 `384 kHz`，群延迟 `72.25` samples）+ 输入级预求逆 3×3 梯形 MNA（`R3 = 470 kΩ` 接入动态虚地 `vB`）+ `IC1a` 有限带宽 `TL082`（`Cdom` 后向欧拉与 `±2.8 V` 软膝轨压）+ 削波级耦合 2×2 牛顿求解（`Q1/Q2 2N7000` 体二极管与 `D3 1N34A` 含 `Rs`、并联 `45 pF` 寄生电容及 `22 µF / 5 kΩ` 动态虚地 `Vb` 纹波）+ `IC1b` 有限带宽 `TL082` 与 4×4 预求逆 HP/LP、Tone、Volume 输出网络。

纯物理标称参数（[OcdSpiceTuning.inc](../../../pack-development/fulltone-ocd-v2-circuit/OcdSpiceTuning.inc) 全为 `1.0`，零拟合偏移）在未参与拟合的 6 组 AC、8 组瞬态（含 `Drive = 0.85 / 0.95 / 1.00` 及 LP/HP 双模式）、2 组衰减双音和弦及 2 组高频混叠探针上独立验收，全部通过预定门槛（逐组数据见 [0.1.0 基线](baseline-final.json) 与 [0.1.1 留出](calibrated-final.json)）：

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度（30 Hz–12 kHz） | ≤ 0.75 dB | 16.465 dB | 0.369 dB |
| AC 相位 | ≤ 10° | 467.83° | 1.070° |
| 单音基频 | ≤ 0.40 dB | 10.582 dB | 0.008 dB |
| 有效谐波（> −52 dBc） | ≤ 5.0 dB | 29.987 dB | 0.341 dB |
| 单音波形 nRMS | ≤ 5.0% | 135.69% | 0.989% |
| 双音和弦波形 nRMS | ≤ 5.0% | 67.38% | 0.104% |
| 高频非谐波杂散 | ≤ −45 dBc | −29.33 dBc | −52.24 dBc |

## 运行与交付

- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、旁路干声、NaN/Inf/极端输入、快速自动化与四控件单调性）、30 项 `pack_tool` 单测与清单校验、20/50/100/200% 面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归，以及正式 `0.79` VST3 四控件自动化、旁路与状态往返检验。
- 48 kHz 立体声 128 帧单核性能：中位 `863.750 µs`、P95 `947.120 µs`（占 `2666.67 µs` 块预算 `32.39%`）。
- 独立 ZIP 位于 [Fulltone-OCD-v2-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip](../../../release/Packs/Fulltone-OCD-v2-Circuit-0.1.1-SPICE-Preview/Fulltone-OCD-v2-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip)，SHA-256 `83ba011af8e9041c20f4927934f7412037dfaa0af5a849918f6003b323f1e583`，与 `Pedal Pack/Fulltone OCD v2` 八文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。
