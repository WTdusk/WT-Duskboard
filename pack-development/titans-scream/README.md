# Titan’s Scream 0.1.4

面板以用户提供的《伊阿珀托斯 (For Titan's Scream)》为构图和色调参考。画面由手绘矢量山脊、山谷、裂岩和风线组成，0.1.4 改用苔藓绿粉体漆、深松绿主线和浅橄榄绿远景。原图文件不随运行包分发。保留原 70 × 125 × 52 mm 面板尺寸、三旋钮布局、LED 与矩形踏键，继续使用俯视 `cast` 配方。外观待用户签收。

在项目根目录运行生成器。字体路径可用 `--fonts` 指定，默认使用 Windows 安装的 Arial Bold 和 Arial Narrow Bold。字体文件不随包分发。

```powershell
python pack-development/titans-scream/build_panel.py "Pedal Pack/Ibanez TS808"
```

Library 显示名为 Titan’s Scream，厂商为 Pedal Lab Factory，沿用目录 `Pedal Pack/Ibanez TS808`、稳定 ID `ibanez-ts808-circuit` 和原生控件定义。0.1.2 的 SPICE 校准继续适用。`Ts808DSP.dll` SHA-256 为 `7491ace3dc0434c0a40d77c828f6717de5b3230bed5ab682db22fbb6a89baa23`。

0.1.4 已通过 20/50/100/200% 面板命中、隔离宿主 DSP 及控件状态恢复、独立 ZIP 与 Library 文件哈希校验。ZIP SHA-256 为 `ba538da4881bbfb0bbda4fc3ca631d53cd1eeadc91c8ec2945d237b5792cce13`。0.1.3 暖砂色版的运行包仍可用于回看。
