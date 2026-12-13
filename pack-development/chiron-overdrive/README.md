# Chiron Overdrive 0.1.2

采用经典 Klon Centaur 宽壳比例，面板配方为 168 × 127 × 51 mm。暖象牙粉体底漆搭配深棕喀戎版画与铜棕回纹。左半保留人物、弓箭和马身，右半布置 Gain、Treble、Output、LED 与踏钉。用户本机的《喀戎.png》是制版源。运行包仅带透明 SVG 路径，公开分发权尚未核验。

```powershell
python pack-development/chiron-overdrive/build_panel.py <reference.png> <pack-folder>
```

生成器依赖 Pillow、NumPy、ContourPy、fontTools 与 Windows 的 Arial Bold、Georgia Bold。使用 `PedalHostCheck --panel` 检查俯视效果和四档命中，取 `front-1x.png` 作缩略图，再使用 `pack_tool.py package` 生成独立运行包。

项目 Library 保留原目录及稳定 ID `behringer-centaur-circuit`。宿主控件定义与 0.1.1 一致，沿用该版的 SPICE 校准。`CentaurDSP.dll` SHA-256 为 `820f7ab4eb85ab8e20fbda9b89e34d51182b2779c21b4511a3e741928e40bbd3`。Pack 校验、32 项工具单测、20/50/100/200% 命中及隔离原生运行回归通过。面板保留 `prototype`，供用户确认外观。
