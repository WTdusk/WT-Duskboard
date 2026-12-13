# EQD Plumes 0.1.0 电路模型校准

2026-11-26 · Windows x64 · Pedal Lab 0.79 · Pack ID `eqd-plumes-circuit`

## 图纸与建模

- 用户提供的 [PCBWay Community PDF](../../../本地参考图纸/临时图纸存放/EQD_Plumes_schematic_PCBWay%20Community.pdf) 第 1 页为 PCB 布局，第 2 页为电路图。实物 PCB 修订未确认。PDF SHA-256 为 `b8eb26b038e57d2c6a6fcf75981e43fc2c984bb392d3bb638ced74211b8cb203`。[正面照片](../../../本地参考图纸/EarthQuaker%20Devices/Plumes/Plumes-front-user.png) SHA-256 为 `52d8a254ca5928e7bf519c4e4e992b4409904de091caf38d24a85297dbd45c25`。
- 按图建输入 TL072 缓冲、非反相增益、带负载的有源 Tone、B100K Level 和 TL072 输出缓冲。增益回路保留 47 kΩ／A1M、56 pF 与 2.7 kΩ／1 µF。档位顺序经原厂说明交叉核对，依次为对称红 LED、无二极管增益、非对称 1N4148。Silicon 档由两只串联管导通正反馈支路电流，另一只反向导通。图纸输入端 1 MΩ 下拉与原厂标称 10 MΩ 存在差异，仿真取图纸连接，保留耦合电容后的 10 MΩ 输入偏置。 [EarthQuaker Devices Plumes](https://www.earthquakerdevices.com/plumes/)
- 固定 10 kΩ 源、1 MΩ 外部负载，数字 1.0 对应电路的 1 V 峰值。A1M 估计 50% 行程对应 10% 电阻，W20K 采用线性近似，B100K 线性。TL072 使用典型 3 MHz GBW、13 V/µs 和估计的 1.5 V 轨内余量。9 V 经 1N5817 保护，TC1044S 用反相后的平均电压和估计的 80 Ω 等效电源阻抗建模。 [TI TL072](https://www.ti.com/product/TL072) · [Microchip TC1044S](https://www.microchip.com/en-us/product/TC1044S)
- ngspice 47 的 RC 冒烟测试为 0.7071068 和 0.632120 V。接通态正负电源为 +8.642 和 −8.194 V，四级音频节点与耦合后的输出直流约 0 V。独立留出两个强输入 Boost 档工况确实触及约 −6.695／+7.143 V 的运放一级限幅。电荷泵的开关瞬态、纹波、继电器和噪声未建模。
- DSP 采用梯形积分，显式求解反馈网络、Tone 电位器与输出负载。对称 LED 和非对称硅管的 I–V 来自 5 mV 步长的 ngspice DC 扫描。基线共用 I–V 和相同拓扑，采用 ±7.5 V 限幅且省略二极管等效电容。新版从偏置实验提取上下限幅，再以 9 组拟合设置中的复数 AC 对照提取等效支路电容，结果为 LED 60.000 pF、Silicon 6.000 pF。16 倍过采样使用项目既有半带实现，4 ms 平滑连续控件。 [验证计划](../../../pack-development/eqd-plumes-circuit/validation-plan.md)

## 独立留出

48 kHz 输出。30 Hz–18 kHz AC 比较去除过采样链响应。瞬态将 SPICE 限带，再按固定 5.418 个采样点对齐。谐波比较 H2–H5 中高于基频 −35 dBc 且低于奈奎斯特频率的成分，电平未做逐例匹配。

| 12 组控件留出和 3 组拨弦探针 | 基线最差 | 0.1.0 最差 | 门槛 |
| --- | ---: | ---: | ---: |
| 幅频 | 4.99 dB | 0.027 dB | 1 dB |
| 相位 | 16.46° | 0.613° | 8° |
| 基频绝对误差 | 0.712 dB | 0.021 dB | 1.5 dB |
| 主要谐波绝对误差 | 31.97 dB | 0.441 dB | 5 dB |
| 单音波形归一化 RMS 残差 | 18.75% | 14.14% | 15% |
| 拨弦 RMS 电平误差 | 0.447 dB | 0.0004 dB | 1.5 dB |
| 拨弦波形归一化 RMS 残差 | 9.53% | 0.249% | 15% |

单音残差最大的是 2.269 kHz、0.21 V 峰值的 Boost 限幅工况，基频只差 0.006 dB。合成拨弦探针使用同一五分音衰减包络，在三个整组控件设置下分别与 SPICE 对照。

- 两组最大时间步从 1 µs 减半到 0.5 µs，基频最大变化 0.00018 dB。LED 饱和电流扫 2e−16／5e−18／1e−19 A，探针基频相对名义值 −1.02／0／+0.78 dB。Boost 限幅余量改为 1.0／2.0 V 时基频相对变化 +0.60／−0.65 dB。
- 在 AC 样例中，源阻抗提高至 50 kΩ，100 Hz／1 kHz／10 kHz 分别衰减 0.37／0.37／0.72 dB。负载换成 100 kΩ，三个点变化约 −0.008 dB。压力测试在七档采样率、1–1024 帧、双声道、快速块间自动化和 ±5 V 输入下输出有限。双声道旁路输出与输入相同。
- 48 kHz、7.375 kHz、0.30 V 峰值的最大带内非谐波谱线为 LED −83.71 dBc、Boost −69.40 dBc、Silicon −79.91 dBc。48 kHz、128 帧、双声道、LED 稳态 ABI 本机回调测得中位数 1.102 ms、P95 1.313 ms。
- 正式 0.79 VST3 通过独立 Library 加载、四控件自动化、三档切换、旁路与工程状态恢复。42 个 Pack 的全库宿主回归、30 项 Pack 工具测试和面板四档缩放命中通过。面板使用 `cast` 和共用硬件，基于照片重描金色同心圆和标志。拨杆、金属踏钉、LED 外圈和顶边插孔按现有渲染器近似，壳体深度为估算。音色和外观仍需实机验收。

[校准系数](calibration.json) · [逐组对照](comparison.csv) · [拨弦指标](chord-comparison.csv) · [时间步及器件灵敏度](transient-sensitivity.csv) · [源／负载灵敏度](load-sensitivity.csv)

## 交付与复现

- [独立 ZIP、面板和 SHA-256](../../../release/Packs/EQD-Plumes-Circuit-0.1.0-Preview)。项目 Library 中显示为 `EarthQuaker Devices Plumes (Preview)`。ZIP 和 Library 的八文件均逐字节对照。DLL SHA-256 `248975877cb67562beed71ce5ad823f7feaa7f964940e4c9494250474c733734`，ZIP SHA-256 `491f997614ecae90fed0a2540c20b24b75db872f95dd4f8f820b6e407f0bb69b`。
- [开发源码](../../../pack-development/eqd-plumes-circuit/) 和 [原始仿真及宿主日志](../../../build/plumes-circuit-0.1.0/) 保留在本地。下列命令从项目根目录执行。Windows x64 编译脚本使用本机 Visual Studio Community，Python 依赖 NumPy、SciPy、Pillow、ContourPy、fontTools。

```powershell
python pack-development/eqd-plumes-circuit/simulate.py
python pack-development/eqd-plumes-circuit/fit.py
& pack-development/eqd-plumes-circuit/compile.cmd
python pack-development/eqd-plumes-circuit/simulate.py --hold
python pack-development/eqd-plumes-circuit/validate.py
python pack-development/eqd-plumes-circuit/validate.py --runtime
python pack-development/eqd-plumes-circuit/prepare_pack.py
```

用 HostCheck 的 `--panel` 从暂存包渲染 `front-2x.png`，裁至非透明区域后最长边缩为 480 px，写入暂存的 `thumbnail.png`。使用 `tools/pack_tool.py package` 导出到空的隔离 Library，再用 `--runtime` 检查。VST3 测试用 `compile-vst-check.cmd` 构建，设置仅供子进程使用的 `PEDAL_LAB_SETTINGS_DIR` 和其中的 `library-path.txt`，再对 0.79 发布包运行检查。
