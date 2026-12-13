### EQD Hizumitas 0.1.4 分级 SPICE 对照预览（2026-11-26）

- 使用原 PCBWay 第 2 页网表、ngspice 47、10 kΩ 源和 1 MΩ 负载，在 Sustain 0.1／0.3／0.5／0.8 下分级 AC 扫描。在 350–6500 Hz 拟合 Q1、Q2、Q3 等效单极点，得到 1002／2154／1409 Hz，增益 6.30／13.45／20.44。输出比例继续使用 0.3531215。
- 已编译 DLL 在原 3.86 kHz 弱输入工况的基频误差从 13.34 降至 3.29 dB。另做四组新瞬态留出，基频最差 13.44→4.47 dB，三组仍超 4 dB，显著奇次谐波最差 11.02→10.92 dB。48 kHz 混叠探针 −32.16→−47.49 dBc。
- 14 档留出 NAM 的低 Sustain 弱高频中位误差 3.09→7.15 dB，九音 RMS 1.40→1.30 dB。作为可隔离试听的部分校准实验，项目 Library 建模版使用 0.1.1。真机和吉他 DI 听感待验证。
- 七档 ABI、隔离宿主、面板命中、正式 0.79 VST3 自动化、旁路、状态恢复及 ZIP 八文件逐字节校验通过。独立运行包在 release/Packs/EQD-Hizumitas-Circuit-0.1.4-Preview。实验源码、编译命令及仿真输出在 build/hizumitas-input-study。

[逐组留出](results.csv) · [NAM 对照](holdout-nam-positions.csv)
