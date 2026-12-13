# EQD Palisades 0.1.2 校准归档

2026-11-24，用户确认该单块完成。最终交付为 Windows x64 独立 Pack 0.1.2，适用 Pedal Lab 0.79。保留运行包、原始参考资料、逐组对照、拟合扫描、校验清单及通用 ngspice 环境。[最终交付目录](../../../release/Packs/EQD-Palisades-Circuit-0.1.2-Preview)

## 资料与仿真假设

以用户提供的原理图第 1 页及正面照片为依据。PCB 修订未确认。图中输入缓冲晶体管按 NPN 射极跟随器处理。使用 ngspice 47、9 V 电源、100 Ω 供电串阻、10 kΩ 信号源和 1 MΩ 输出负载。五档带宽电容为 33 nF、68 nF、220 nF、1 µF、10 µF。[原始图纸](../../../本地参考图纸/临时图纸存放/EQD-Palisades.pdf)

BAT41、2N7000、1N4148 分别采用 Vishay、onsemi、NXP 模型。MPSA18、MPSA13、1N916、保护用 1N4001 及型号不明的绿色和红外 LED 使用估算。TI LM833 宏模型在该 9 V 瞬态仿真中未收敛，最终参考采用 15 MHz 增益带宽、0.5 µA 输入偏置的简化模型。0.1.2 在主极点加入有界约束。约束电阻按 10、100、1000 Ω 做敏感性对照，采用 100 Ω 名义值。网表和器件文件的指纹随独立复验计划保存。[复验计划与源文件指纹](../../../release/Packs/EQD-Palisades-Circuit-0.1.2-Preview/verify-plan.json)

## 校准与验收

Voice 1 用 8 组瞬态拟合实时模型的有效摆幅，取 −2.85 V / +2.73 V。冻结 DLL 后做 6 组 AC、10 组瞬态留出。两版共用更新后的 SPICE 参考，按 48 kHz 与固定 16 样本延迟对齐。默认瞬态最大步长为 1 µs，两组缩到 0.25 µs 后波形变化均低于 0.007%。拟合条件另存于 [fit-plan.json](fit-plan.json)。

最终最大误差为幅度 0.59 dB、相位 9.73°、RMS 1.04 dB、基频 1.11 dB、H2–H5 5.39 dB、波形 14.82%，均通过预设门槛。波形误差中位数为 4.96%。通过宿主音频、独立状态恢复、四档缩放命中及 ABI 检查。实机 9 V 过载恢复和面板相似度尚未测量。Boost 量固定中点，Normal/Bright 固定 Normal，Buffer 固定 Off。[逐组结果](../../../release/Packs/EQD-Palisades-Circuit-0.1.2-Preview/verify.csv)

最终 ZIP 的 SHA-256 为 `a94750308b6073e9c9c13bf14d0fa0e41b8c8f9c907649e7786712852312f04a`。0.1.0 和 0.1.1 的已交付预览留作历史记录，三个交付目录均已复核外部及 ZIP 内部哈希。[最终校验清单](../../../release/Packs/EQD-Palisades-Circuit-0.1.2-Preview/SHA256SUMS.txt)

本次清理范围涵盖单块专属源代码、网表、实验脚本、暂存库、构建缓存和原始仿真波形。旧交付说明中的开发路径仅供追溯。从本归档重跑该实验需要重新搭建网表和脚本。安装使用 0.1.2 ZIP 解压后的 Pack。
