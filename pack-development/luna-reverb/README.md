# Luna Reverb (0.1.3) 外观制作记录

- **日期**：2026-12-02
- **Pack ID**：`walrus-slo-dsp`（保持不变）
- **Pack 版本**：`0.1.2 → 0.1.3`（插件本体保持 `0.84`，`version.json` 未改）
- **原目录**：`Pedal Pack/Walrus Audio Slö [DSP Model]` → **现目录**：`Pedal Pack/Luna Reverb`
- **厂商署名**：`Pedal Lab Factory`
- **DSP 校验**：`runtime/windows-x64/SloDSP.dll` SHA-256 `2c68b3d374ed1ce2f03fab5639a7c95b24e590375ccc3b086c615f31090ff3e0`（逐字节不变）

## 设计语言（月相星盘 · 丝印天文仪器）

- **外壳规格**：`72.0 × 124.0 × 38.0 mm`，`edge=cast` 严格俯视压铸铝壳，`5.0 mm` 圆角（16 段/角），`2.8 mm` 顶面圆边倒角，镀镍侧插孔位于 `y=0.558`（右 `IN` / 左 `OUT`）。
- **漆面配方**：极夜靛蓝粉体喷涂（`body_top=#1e223d`、`body_bottom=#15182e`，`finish=powder`，`grain=0.19`，`seed=61907`）。
- **双专色路径丝印**：
  - 主色 `INK1`：冷月银白（`#dde6f4`）——刻度、文字、星盘轨道环、`DARK`/`RISE`/`DREAM` 拨档引线、上下弦月与厂牌底标。
  - 辅色 `INK2`：暖星光金（`#dfb668`），统一施加 `REG_X=+0.52 / REG_Y=-0.34` 套印偏置——中央新月徽记、斜倾黄道轨道、满月节点、最大刻度线、`MODE` 与 `AMBIENT REVERB` 副标。
  - 所有文字经 `tools/make_panel_artwork.py` 路径化（`GOTHICB.TTF` + `arialbd.ttf`），运行 SVG 零字体依赖。
- **硬件与宿主契约**：
  - 5 颗 `scalloped` 凹槽旋钮（月银帽面 `#dce2ec` + 曜石黑齿裙 `#12141c` + 极夜指针 `#141828`）：`DECAY`（`gain`）、`FILTER`（`tone`）、`MIX`（`mix`）、`X`（`aux1`）、`DEPTH`（`aux2`）。
  - 居中三档 `toggle3` 金属拨杆（`mode`：`Dark` / `Rise` / `Dream`），补偿 `UITheme` 左 45% 拨杆偏移使拨杆居于 `x=0.448`，右侧标注固定印刷档位名。
  - 底部双镀铬 3PDT 踩钉：`BYPASS`（`stomp`）与瞬时 `SUSTAIN`（`param1`，`momentary: true`），对应上方双金属灯座 LED（暖月金 `#f5e2a8` / 月光冰蓝 `#8ce2ff`）。
  - 副层参数 `param2`（`Mod Shape`）保留于 `pack.json` 宿主参数，不在正面虚构旋钮。

## 复现命令

```powershell
python "pack-development/luna-reverb/build_panel.py"
python tools/pack_tool.py validate "Pedal Pack/Luna Reverb"
python -m unittest discover -s tools -p test_pack_tool.py
python tools/pack_tool.py package "Pedal Pack/Luna Reverb" --output "release/Packs/Luna-Reverb-0.1.3"
```

## 预览与交付产物

- 前后对比：[before-after.png](../../build/previews/luna-reverb/before-after.png)
- 局部放大：[details.png](../../build/previews/luna-reverb/details.png)
- 木质板预览：[walrus-slo-dsp.png](../../build/previews/luna-reverb/library-check/walrus-slo-dsp.png)
- 独立运行包：[Luna-Reverb-0.1.3](../../release/Packs/Luna-Reverb-0.1.3)
