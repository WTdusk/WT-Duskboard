# Nobels ODR-1 (Circuit) 0.1.1 SPICE 预览校准

2026-11-27。稳定 ID `nobels-odr1-circuit`，目标宿主 Pedal Lab 0.79。

## 电路与离线实验

原厂 `本地参考图纸/Nobels/Overdrive.pdf` 第 1 页，Rev.5，2000-12-07。图纸 SHA-256 `505e44de72fd7698239a76b56056b3cda36e4507ecf7ed7670ecab2c23a2fd79`。按原图把 Drive 的 1.8 kΩ R14 接在滑臂与反相输入端之间，另一段电位器串接至运放输出。半电源偏置通过 15 kΩ 分压及 100+47 µF 去耦参与求解。C13 在 Rev.5 为 2.2 µF。兼容既有 `sw1` 的 Bass Cut 采用 C13=0.47 µF 的假设方案，实际 BC 版电路和元件值待真机确认。两控制开关导通电阻固定为 150 Ω，4558、两种晶体管与 1N4148 使用估计参数。供电为 9 V，标称源／负载为 10 kΩ／1 MΩ。

ngspice 47 RC 冒烟通过，截止点比值 0.7071068，阶跃一时间常数 0.632120 V。主电路 DC 半电源为 4.469231 V，Q1 源极 1.366837 V，Q2 发射极 3.239640 V，输出为 0 V。固定主步长 2.604 µs 减半后，瞬态基波变化 0.000083 dB，波形 nRMS 0.01098%。削波二极管 Is 减半／加倍使基频变化 +0.658／−0.714 dB。Q2 β 扫 150–500、供电扫 8.5–9.2 V 的同一探针基频变化均小于 0.03 dB。改为 47 kΩ 源／10 kΩ 负载后，100 Hz、1 kHz、10 kHz 分别下降约 0.31、0.30、0.30 dB。详见 [SPICE 日志](spice-run.log)。

## 实时建模与独立留出

实时模型联立 Spectrum、Level、输出和半电源偏置。驱动级保留有限带宽、反馈削波和两条频率相关回流路径，第二级使用带负载的对地削波。输入为 JFET 跟随器近似，Q2 用静态工作点的小信号模型。极端输入的保护限幅与开关瞬态仍采用简化模型。最终用 63／31／31 taps 的 8× 线性相位半带 FIR，群延迟 42.25 个宿主样本，48 kHz 约 0.88 ms。

仅用 10 组预设瞬态拟合缩放系数，7 组 AC 用于检查拓扑和响应。目标函数从 1.9872 降至 0.4896。4× 版本先后在两组独立测试暴露混叠超差，因此改为 8×，然后使用第三组未参与调参的控件与信号组合验收。AC 使用相干小信号多音，瞬态从 20 ms 开始测量并以最小二乘提取 H2/H3，双音和弦从零时刻分析。统一扣除固定 FIR 延迟，逐组对比使用相同输入和电平。主要误差均为留出最差值。混叠为三个高频正弦的最大带内非谐波杂散，排除落在通带内的正常谐波。逐组数据见 [0.1.0 基线](baseline-final.json)、[0.1.1 留出](calibrated-final.json) 和 [拟合参数](fit-parameters.json)。

| 指标 | 门槛 | 0.1.0 | 0.1.1 |
| --- | ---: | ---: | ---: |
| AC 幅度，30 Hz–12 kHz | ≤0.75 dB | 14.85 dB | 0.094 dB |
| AC 相位 | ≤10° | 44.95° | 0.75° |
| 单音基频 | ≤0.40 dB | 9.25 dB | 0.023 dB |
| H2/H3，参考高于 −52 dBc | ≤5 dB | 26.89 dB | 1.25 dB |
| 单音波形 nRMS | ≤5% | 192.56% | 1.15% |
| 双音波形 nRMS | ≤5% | 149.88% | 0.48% |
| 高频非谐波杂散 | ≤−45 dBc | −2.96 dBc | −47.07 dBc |

## 运行与交付

ABI 检查覆盖 8–768 kHz、变块长、原地处理、快速调参、非法输入与干声旁路。233 项 DSP 检查、30 项 Pack 工具测试、四档面板命中、隔离库、项目全库和正式 0.79 VST3 的四控件自动化及状态往返均通过。48 kHz、128 帧立体声单核固定参数中位 1.274 ms、P95 1.652 ms，中位占块预算 47.78%。密集 Spectrum 自动化的单独 ABI 测试中位为 2.313 ms。旧版本固定参数基准中位为 0.063 ms。数据见 [基准日志](benchmark.log)、[DSP 检查](dsp-tests.json) 、[项目全库日志](library.log)和 [VST3 日志](vst3.log)。真机听感和面板签收仍待验证。

本地 ZIP 与项目 Library 的九个文件逐字节一致。SHA-256 `7bb418846f88cf1e7e5c01415957328dc971006dae6627f9669f4099de879bc8`。[Windows x64 ZIP](../../../release/Packs/Nobels-ODR-1-Circuit-0.1.1-SPICE-Preview/Nobels-ODR-1-Circuit-0.1.1-SPICE-Preview-Windows-x64.zip)

## 复现

从工作区根目录运行下列命令。标准 Python 需有 NumPy，编译脚本依赖本机 VS 18 x64。

```powershell
$d = 'pack-development/nobels-odr1-circuit'
$w = 'build/odr1-circuit-0.1.1'
python "$d/spice_sim.py"
cmd /d /c 'pack-development\nobels-odr1-circuit\build_spice.cmd fit'
python "$d/fit_spice.py" "$w/OdrFit.dll" "$w/spice/summary.json" "$w/fit-parameters.json"
cmd /d /c 'pack-development\nobels-odr1-circuit\build_spice.cmd'
python "$d/calibrate_spice.py" "$w/OdrDSP.dll" --delay 42.25 --group final --out "$w/calibrated-final.json"
python "$d/check_dsp.py" "$w/OdrDSP.dll"
```
