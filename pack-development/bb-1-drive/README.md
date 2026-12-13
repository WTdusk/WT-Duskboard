# BB-1 Drive 0.1.2 外观与去标迁移制作记录

- **日期**：2026-12-01
- **Pack ID（保持不变）**：`marshall-blues-breaker-circuit`
- **Pack 版本**：`0.1.1 → 0.1.2`（`version.json` 未改动，正式插件仍为 `0.84`）
- **Library 目录**：`Pedal Pack/BB-1 Drive`（原 `Pedal Pack/Marshall Blues Breaker (Circuit Model)`）
- **厂商署名**：`Pedal Lab Factory`

## 设计语言（用户选定方案 B：Midnight Cobalt Tactical Instrument）

- **壳体**：`72 × 120 × 36 mm` 严格俯视压铸铝壳（`edge=cast`、`finish=powder`、`bevel_mm=2.8`、5 mm 16 段圆角），深午夜蓝粉体底漆 `#1c2d48 → #15233a`（`grain=0.22`，`seed=5202`）。
- **硬件**：2 上 1 下三角布局（`GAIN`、`VOLUME`、`TONE`）棱纹深色旋钮（`fluted`），同高镀镍侧插孔（`side_jacks.y = 0.550`），暗枪灰金属灯座 + 冰蓝 LED（`#38d4ff`），镀铬 3PDT 踩钉（`footswitch_size=0.195`，约 14.04 mm）。
- **丝印**：`labels=artwork` 全路径无字体依赖（由 `tools/make_panel_artwork.py` 自 `pack-development/bb-1-drive/panel.json` 生成，字体为本地离线 Century Gothic Bold + Arial Bold）。双专色冰白 `#bfe0f7` + 信号橙 `#eb6a34`（第 2 专色套印偏置 `REG_X=+0.45, REG_Y=-0.30`），包含 `UNIT // BB-1` 顶栏、递增点阵刻度、`BB-1 DRIVE` 左竖条铭牌、左下斜杠标、`IN/OUT` 标识与 `PEDAL LAB FACTORY` 底标。

## 复现与验证

```powershell
python pack-development/bb-1-drive/build_bb1_panel.py
python tools/pack_tool.py validate "Pedal Pack/BB-1 Drive"
python -m unittest discover -s tools -p test_pack_tool.py
```

- **DSP 完整性**：`BluesBreakerDSP.dll` SHA-256 保持 `b5f82fe8ba99c656ab1be8397d5c47a6200283ef6cf22f98da7222be3847a58d` 逐字节不变，宿主参数槽位 `gain` / `tone` / `aux1` 未变。
- **预览图**：[三方案对比](../../build/previews/bb-1-drive-concepts/bb1-concepts-lineup.png) · [前后对比](../../build/previews/bb-1-drive/before-after.png) · [2× 俯视预览](../../build/previews/bb-1-drive/panel/front-2x.png)
- **独立运行包**：[BB-1-Drive-0.1.2](../../release/Packs/BB-1-Drive-0.1.2)（8 文件与 `Pedal Pack/BB-1 Drive` 逐字节一致）。
