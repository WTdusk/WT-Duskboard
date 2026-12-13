# Deepsea Reverb (0.1.2) 外观制作记录

- **日期** 2026-12-02
- **Pack ID** `walrus-fathom-dsp`
- **Pack 版本** `0.1.1 → 0.1.2`（插件本体 `0.84`）
- **目录迁移** `Pedal Pack/Walrus Audio Fathom [DSP Model]` → `Pedal Pack/Deepsea Reverb`
- **厂商署名** `Pedal Lab Factory`
- **DSP 校验** `runtime/windows-x64/FathomDSP.dll` 迁移前后与导出包的 SHA-256 均为 `34601e6898e0b1347084a72c356315d2405ed0e3bf35279891d454581f47ce93`。

## 设计语言（深海等深线 · 声呐屏）

- **外壳规格** `72.0 × 124.0 × 38.0 mm`，`edge=cast` 严格俯视压铸壳，`5.0 mm` 圆角（16 段/角），`2.8 mm` 顶面倒角，镀镍侧插孔位于 `y=0.562`。
- **漆面配方** 沿用原 Fathom 深海青蓝粉体色（`body_top=#0e5d77`、`body_bottom=#084459`，`finish=powder`，`grain=0.19`）。0.84 支持 `0..65535` 的纹理种子，因此制作脚本把设计种子 `73421` 映射为 `seed=7885`。
- **双专色路径丝印**
  - 主色 `INK1` 沿用原 Fathom 的浅海沫白（`#cde2dc`），用于全部文字、声呐距离环与十字准线、非主向方位刻度及外侧等深线。
  - 辅色 `INK2` 取自原 Fathom 水层的浅海青（`#4e9eb3`），统一施加 `REG_X=+0.48 / REG_Y=-0.32` 套印偏置，用于声呐扫描线、回波、目标点、主向刻度与次级等深线。
  - `tools/make_panel_artwork.py` 将所有文字转换为路径（`GOTHICB.TTF` + `arialbd.ttf`），运行 SVG 零字体依赖。渐变仅用于两颗机械加工灯座。
  - 顶缘留白。旋钮、拨杆和踩钉区仅保留功能文字。双灯之间采用收窄的 `DEEPSEA` 标题及同色的 `MULTI REVERB` 副标。
- **硬件与宿主契约**
  - 4 颗 `knurled` 滚花旋钮（帽面 `#16181c`、裙边 `#0a0b0e`、指针 `#eef1f6`）控制 `DECAY`（`gain`）、`DAMPEN`（`tone`）、`MIX`（`mix`）与 `X`（`aux1`）。
  - `PROGRAM`（`mode`）为四档旋钮（`Hall` / `Plate` / `Lo-Fi` / `Sonar`），行程 `[230°, 490°]`，`H` / `P` / `L` / `S` 的点击区域由印刷位置计算。
  - `MOD`（`param1`）为三档 `toggle3` 金属拨杆（`Hi` / `Med` / `Lo`），补偿 `UITheme` 左 45% 拨杆偏移使拨杆位于 `x=0.448`，右侧固定印刷三档名称。
  - 双镀铬 3PDT 踩钉为 `BYPASS`（`stomp`）和瞬时 `SUSTAIN`（`param2`，`Off` / `Sustain`，`momentary: true`）。双金属灯座 LED 分别绑定 `enabled`（原 Fathom 暖黄 `#f3dd5a`）和 `param2`（海冰青 `#8ce2ef`）。7 项原生宿主参数定义与原包一致。

## 复现命令

```powershell
python "pack-development/deepsea-reverb/build_panel.py"
python tools/pack_tool.py validate "Pedal Pack/Deepsea Reverb"
python -m unittest discover -s tools -p test_pack_tool.py
python tools/pack_tool.py package "Pedal Pack/Deepsea Reverb" --output "release/Packs/Deepsea-Reverb-0.1.2"
```

隔离运行回归使用导出包的副本。将导出目录作为唯一单块复制到空的 `build/previews/deepsea-reverb/runtime-stage` 后执行下列命令。运行回归通过，导出包 8 个文件的 SHA-256 与 Library 源文件逐项一致。

```powershell
& "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe" --runtime "build/previews/deepsea-reverb/runtime-stage" "build/previews/deepsea-reverb/runtime-check"
```

## 预览与交付产物

- 前后对比 [before-after.png](../../build/previews/deepsea-reverb/before-after.png)
- 局部放大 [details.png](../../build/previews/deepsea-reverb/details.png)
- 木质板预览 [walrus-fathom-dsp.png](../../build/previews/deepsea-reverb/library-check/walrus-fathom-dsp.png)
- 独立运行包 [Deepsea-Reverb-0.1.2](../../release/Packs/Deepsea-Reverb-0.1.2)
