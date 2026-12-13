# The Warden 0.1.1 仿真校准归档

保留的是最终对照数据，不是可运行的开发工程。`experimental-after.csv` 与 `shipping-before.csv` 为九组 1 kHz 阶跃的逐窗对照（0.1.1 / 正式 0.1.0）；`holdout-comparison.csv` 为三组未参与调参的 500 Hz、1 kHz、2 kHz 阶跃逐窗对照。留出共 21 个 RMS 时间窗，绝对误差中位数由 4.999 降至 0.230 dB，最大值由 12.434 降至 1.288 dB。

仿真使用本地 ngspice 47。用户图纸为主资料，第三方 [Delegate 参考图](../../../本地参考图纸/EarthQuaker%20Devices/Delegate-reference.pdf) 第 3 页用于补全；未确认与具体原厂修订一致。仿真假设包括理想 16 V/8 V 供电、近似运放和 LED/LDR 动态，不含电荷泵纹波。只验证所测条件下的 RMS 动态，不代表全频响、相位、吉他输入或真机精度。

通过六种采样率、面板命中、隔离加载和 0.79 VST3 参数恢复、自动化及旁路。本机单实例默认设置、48 kHz/128 帧立体声每块中位 20.6 µs，含测试调用开销，不是 DAW 占用率。
