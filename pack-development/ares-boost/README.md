# Ares Boost 0.1.5

中性白色 `edge=cast` 粉体壳，把用户提供的《阿瑞斯.png》中的盔冠、长矛与盾牌提取成深棕矢量丝印。铜棕色回纹和 BOOST 字样采用同一套印偏移。Level 旋钮略上移，LED 为插画留出空间，保留原来的踩钉、壳体尺寸和宿主参数绑定。参考原图保存在用户本机，未收入运行包。

复现时，将本地图和 Ares Boost Pack 的工作副本传给生成器。依赖 Pillow、NumPy、ContourPy、fontTools 和 Windows Arial Bold。使用 `PedalHostCheck --panel` 生成正面图，取 `front-1x.png` 为缩略图，再用 `pack_tool.py package` 生成运行目录和校验清单。

```powershell
python pack-development/ares-boost/build_panel.py <reference.png> <pack-folder>
```

项目 Library 保留原目录与稳定 ID `eqd-arrows`。`native` 与 0.1.3 相同，`ArrowsDSP.dll` 的 SHA-256 为 `f87dc6ab6b03f2d7e3feb0361b205b324a2ae14f1009e3a8cc37a8b1f52c4b31`。沿用 0.1.3 的 SPICE 校准，外观为 `prototype`。运行包为 `release/Packs/Ares-Boost-0.1.5`，参考图的公开分发权尚未核验。

白底版通过 20/50/100/200% 面板命中、隔离原生运行及状态恢复、运行目录和 ZIP 哈希校验。ZIP SHA-256 为 `90511c18c681aef602ed87427ac8c9794af6c2d815af0850e61da2a5adc81b09`。
