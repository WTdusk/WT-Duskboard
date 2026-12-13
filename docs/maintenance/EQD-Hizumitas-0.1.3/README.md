# EQD Hizumitas 0.1.3 主链校准预览

2026-11-26 · Windows x64 · Pedal Lab 0.79。运行包沿用 `eqd-hizumitas-circuit` 和 `gain`／`tone`／`aux1`，三个旋钮依次为 Sustain、Tone、Volume。

## 电路参考与拟合

仿真继续使用用户给出的 PCBWay Community PDF 第 2 页。图纸 SHA-256 为 `f5c35b6efc330b55dbcef34c056ac25853e722997464a01a4fb712f2aa24f8da`，网表 SHA-256 为 `f4da3b53e4f3c5da5894993b48ce035c060a4b311ca59261fceff52c9e851ec6`。ngspice 47 以 9 V 电源、10 kΩ 源、1 MΩ 负载以及通用 2N3904 和 1N4148 模型运行。完整链路比较按 1 V 峰值等于 1 FS 计算，逐版本移除固定的数字输出比例，以 B50K 线性电位器作为 SPICE 参考。捕获链电压、目标硬件修订及元件公差仍待实测。

重新拟合 Sustain 抽头曲线、负载带宽、两级二极管削波、集电极不对称和 Q4 大信号余量。Tone 至 Q4 的小信号参数继续使用 0.1.2 的结果。两级半带 IIR 使电路以 4 倍宿主采样率运行，每级采用两支三阶全通滤波器；系数由 0–90% 奈奎斯特带宽内的相对相位拟合得到。保留 10 ms 旋钮平滑、独立左右声道及干声旁路。

拟合读取 25 组 SPICE 瞬态及 10 个 NAM 旋钮组合。最终运行 DLL 另用八组完整 SPICE 工况及留出的 14 个 NAM 旋钮组合验证。SPICE 采用 1 µs 最大步长，在 125–175 ms 窗内比较。NAM Holdout 使用独立频率、电平和九音信号，采样 Volume 固定 5。

[源码与复现](../../../pack-development/eqd-hizumitas-circuit/README.md) · [预先设定的判据](../../../pack-development/eqd-hizumitas-circuit/drive-validation-plan.md)

## 验证结果

| 指标 | 0.1.2 | 0.1.3 | 判据 |
| --- | ---: | ---: | --- |
| 八组新 SPICE 留出，基频绝对误差中位数 | 4.21 dB | 2.49 dB | — |
| 八组新 SPICE 留出，基频最大绝对误差 | 20.16 dB | 13.34 dB | ≤4 dB |
| 八组新 SPICE 留出，显著 H3／H5 最大相对误差 | 18.23 dB | 4.90 dB | ≤8 dB |
| Tone 至 Output，30 Hz–18 kHz 最大幅度／相位误差 | 0.074 dB／1.29° | 0.074 dB／1.11° | ≤1 dB／10° |
| 48 kHz 高电平探针，非谐波能量 | −17.12 dBc | −32.16 dBc | 至少下降 3 dB |
| 14 个留出 NAM 旋钮组合，基频中位误差 | 1.90 dB | 1.82 dB | — |
| 14 个留出 NAM 旋钮组合，低 Sustain 弱信号 3.24–6.68 kHz 基频中位误差 | 3.98 dB | 3.09 dB | — |
| 14 个留出 NAM 旋钮组合，九音输出 RMS 中位误差 | 1.21 dB | 1.40 dB | — |

显著谐波定义为 SPICE 参考高于 −45 dBc。八组新留出的三组基频超差。最差工况为 Sustain 2.6、Tone 5.7、Volume 7.7、3.86 kHz／4.5 mV 峰值，DSP 比 SPICE 高 13.34 dB。原 0.1.2 的四组工况中，基频最差从 9.12 降至 2.77 dB，显著奇次谐波最差从 7.69 升至 9.82 dB。偶次谐波和九音输出电平仍有偏差。

在 4.54 kHz／140 mV 工况，SPICE 从 1 µs 减半至 0.5 µs 后 H1–H5 最大变化 0.008 dB。联合变动 β 为 150／350、二极管饱和电流为基准 0.5／2 倍时，基频最大变化 0.57 dB，H1–H5 最大变化 2.60 dB。混叠探针采用 7.6 kHz／0.11 FS，192 kHz 反查为 −41.12 → −84.01 dBc。

## 运行与交付

- 七档 ABI、不同块长、原地处理、极端信号与快扫、立体声、静音及旁路通过。48 kHz、双声道、128 帧的八轮交替基准中，块处理时长中位数从 93.5 增至 186.2 µs，含 Python ctypes 调用，约为两倍。结果是本机 DSP 探针的耗时。
- 30 项 Pack 工具检查、20／50／100／200% 面板命中、隔离 Library 和正式 0.79 VST3 的自动化及工程状态恢复通过。输出 ZIP 的八个文件逐字节核对，面板资产与 0.1.1 一致。
- 完整主链基频未过门槛，运行包以独立部分校准预览交付。项目 Library 的建模版为 0.1.1，适合继续用于现有工程。实机听感和电平仍待验证。

[独立预览目录](../../../release/Packs/EQD-Hizumitas-Circuit-0.1.3-Preview/) · [逐工况数据](drive-holdout.csv) · [拟合系数](drive-fit.json) · [本机性能数据](performance.json)

ZIP SHA-256 为 `bfc824bbdf60654cb7662d3f3751f90110c8deb98ffaf5337d98ec6e90049b1f`。
