# EarthQuaker Devices Arrows 0.1.3 SPICE 校准记录

2026-11-27 · Windows x64 · Pedal Lab 0.79（兼容 0.76+ Native ABI v1）

## 1. 图纸依据与电路假设

- 参考图纸：`pack-development/circuit-references/sources/arrows-pcbway-schematic.png`（SHA-256 `50BFC37B54E5193B616E1D2C0A24F030E2D77CAAE316289A51C7ABC07C1DE811`）与 `pack-development/circuit-references/sources/arrows-amentum.pdf` 第 3 页（SHA-256 `C114DD9B3545B4E15F06CCB33C179657CC384F72E4FEC536FB1F2C6F587D7496`），两者信号通路完全一致。
- 标称仿真条件：ngspice 47、9.0 V 供电（经 47 Ω 串联电阻与 4.7 kΩ / LED 支路后 `VA = 8.920 V`）、10 kΩ 源阻抗、1 MΩ 外部负载、数字 `1.0 FS = 1.0 Vpk`、27 °C。
- 晶体管模型：2N5089 Gummel-Poon 标称参数（`IS=5.911e-15`、`ISE=5.911e-15`、`NE=1.345`、`BF=700`、`BR=1.281`、`VAF=62.37`、`CJE=19.73 pF`、`CJC=7.393 pF`、`RE=0.6 Ω`）。真机晶体管批次 β、电位器实际曲线与实测听感属于待确认项。

## 2. 离线 SPICE 核对与灵敏度

- 直流工作点：`VA = 8.920 V`、`VB = 0.874 V`、`VE = 0.250 V`、`VC = 6.993 V`、`VBE = 0.624 V`、`VCE = 6.743 V`、`IE = 0.193 mA`、`VOUT = 0.000 V`。
- 半步长复核（`Level = 1.0`, `1 kHz`, `1.0 Vpk`，最大步长由 2 µs 减半至 1 µs）：基频变化 `+0.00028 dB`，二次谐波变化 `+0.00036 dB`，波形归一化 RMS 差异 `0.0046%`。
- 器件与阻抗灵敏度（`Level = 1.0`, `1 kHz`, `0.55 Vpk`）：
  - `BF = 400`：基频 `−1.39 dB`，H2 由 `−13.10` 变为 `−10.42 dBc`。
  - `BF = 1000`：基频 `+0.62 dB`，H2 变为 `−14.81 dBc`。
  - 供电 `8.5 V / 9.2 V`：基频分别变化 `−0.40 dB / +0.15 dB`。
  - 47 kΩ 源阻抗 + 10 kΩ 外部负载：100 Hz / 1 kHz / 10 kHz 小信号增益分别下降 `−19.36 / −8.68 / −6.86 dB`。

## 3. 实时算法改造与独立留出结果

- 0.1.3 以精确的 3 节点 2N5089 Gummel-Poon 梯形离散电路求解器取代 0.1.2 的静态二阶多项式与经验 72 Hz 极点近似：完整保留 4.7 nF 输入耦合电容在大信号饱和时的动态偏置漂移、10 MΩ 集电极-基极反馈、100 pF + 有效密勒高频滚降，以及 B10k 电位器与 10 nF / (100 kΩ // 1 MΩ) 负载的精确 Schur 补耦合；48 kHz 下采用 4× 15-tap 线性相位半带 FIR 过采样（96 kHz 为 2×，≥192 kHz 为 1×）。
- 拟合前预先划分：AC 拟合 4 档（0.20/0.50/0.80/1.00）、AC 留出 3 档（0.10/0.35/0.65）；瞬态拟合 8 组、瞬态独立留出 7 组；三音衰减拨弦和弦留出 2 组（`Level = 0.50 / 0.95`）。AC 对比 30 Hz–15 kHz（扣除已知 10.5 样本过采样群延迟），瞬态按基频相位对齐并保留绝对电平与谐波差异。

| 独立留出最差误差 | 0.1.2 基线 | 0.1.3 SPICE 模型 | 预定门槛 |
| --- | ---: | ---: | ---: |
| 小信号 AC 幅度（30 Hz–15 kHz） | 8.77 dB | 0.378 dB | ≤ 0.50 dB |
| 小信号 AC 相位（30 Hz–15 kHz） | 29.31° | 1.30° | ≤ 5.0° |
| 瞬态基频 | 7.93 dB | 0.059 dB | ≤ 0.75 dB |
| 有效谐波（H2/H3 ≥ −40 dBc） | 147.26 dB | 0.310 dB | ≤ 2.50 dB |
| 瞬态单音波形 nRMS | 138.68% | 1.05% | ≤ 8.0% |
| 三音拨弦和弦 nRMS | 71.19% | 0.66% | ≤ 6.0% |
| 48 kHz 高频混叠（7375 Hz, 0.8 Vpk） | −59.80 dBc | −50.74 dBc | ≤ −50.0 dBc |

## 4. 实时性、宿主回归与交付

- 7 档采样率（8 / 44.1 / 48 / 96 / 192 / 384 / 768 kHz）的分块一致性、in-place、自动化、旁路、静音平衡态归零与 NaN/Inf/次正规/超量程输入检查全部通过。
- 48 kHz 双声道 128 帧块本机单次调用耗时中位数 `416.3 µs`、P95 `498.2 µs`（占 2667 µs 帧周期约 15.6%，非 DAW 整体占用保证）。
- 面板 20/50/100/200% 命中、`pack_tool.py validate/package`、隔离库 `PedalHostCheck --runtime` 及项目全库回归全部通过。
- 交付位置：`release/Packs/EQD-Arrows-0.1.3-SPICE-Preview/EarthQuaker-Devices-Arrows-0.1.3-SPICE-Preview-Windows-x64.zip`（SHA-256 `63882dfa5be445cb7e836e94992d71a760dcd4a97ca437237ce660c320e7d8eb`），`ArrowsDSP.dll` SHA-256 `f87dc6ab6b03f2d7e3feb0361b205b324a2ae14f1009e3a8cc37a8b1f52c4b31`。ZIP、隔离库与项目 Library `Pedal Pack/EarthQuaker Devices Arrows` 的 8 个文件逐字节一致（稳定 ID `eqd-arrows` 与 `gain` 槽位不变，插件正式版本仍为 0.79）。
- 逐组数据：[基线对照](baseline-eval.json) · [0.1.3 留出结果](calibrated-eval.json) · [DC 与灵敏度](summary.json) · [开发源码与网表](../../../pack-development/eqd-arrows/)
- 真机听感、实际供电余量与外观仍待实机验收。
