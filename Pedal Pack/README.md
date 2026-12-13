# Pedal Pack 单块库

本目录存放 WT Duskboard 的开源单块效果器包（Pedal Pack），每个单块保留独立的子目录。在插件中点击 **Library → Refresh** 即可扫描加载。

## 收录范围

- **原厂原创与工具单块（11 款）**：`Chromatic Tuner`、`Noise Gate`、`IR Loader`、`NAM Loader`、`Contour EQ Pack`、`Crestfall Compressor Pack`、`Glasswake Flanger Pack`、`Interval Phaser Pack`、`Shoreveil Reverb Pack`、`Stillspan Chorus Pack`、`Tidelight Delay`。
- **独立建模单块（29 款已放行）**：覆盖 Overdrive、Distortion / Fuzz、Boost / Compressor、Modulation、Delay / Reverb / Pitch 等类别，均为独立电路物理建模（SPICE 校准）或纯 C++17 数字算法实现，配备原创矢量面板丝印。

> 说明：本开源库不包含任何第三方 `.nam` 神经采样模型或 `.wav` 脉冲响应文件。如需加载您自备的 `.nam` 或 `.wav` IR 文件，请使用内建的 **NAM Loader** 与 **IR Loader** 单块。

## 管理与校验

- 新增单块请放入本目录下的独立子文件夹，并确保 `pack.json` 保持稳定 `id`。
- 校验单块包格式与资源完整性：

```powershell
python tools/pack_tool.py validate "Pedal Pack/<PackFolder>"
```

- 完整格式规范见 [单块Pack制作规范v1.md](../docs/单块Pack制作规范v1.md)。
