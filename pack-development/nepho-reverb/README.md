# Nepho Reverb 0.1.3 外观更新

2026-12-02 将最终字标版安装到 `Pedal Pack/Nepho Reverb`，并替换本地独立运行包 `release/Packs/Nepho-Reverb-0.1.3`。厂商为 Pedal Lab Factory，分类为 Reverb。**用户已验收**，开源发布清单已同步勾选。

## 外观与兼容性

- `build_panel.py` 直接读取 `release/Packs/Strymon-BigSky-DSP-0.1.2-Preview/Strymon-BigSky-DSP-0.1.2-Preview-Windows-x64.zip`，逐字节保留原版 `visual/visual.json`。沿用 `172 × 121 × 45 mm` 外壳、`2.2 mm` 倒角、`edge=cast`、`finish=sparkle` 与 `seed=12011`。原有 6 颗旋钮布局、12 档 TYPE、绿色 LED（`#B7DD46`）及踩钉均保留。面板无侧插孔和 IN/OUT 文字。
- SVG 仅替换 `strymon.` 与 `BigSky` 两条路径，其余字样与云层图案逐字节保留。`REVERB` 使用 Arial Bold 加字距，`Nepho` 使用 Arial Bold Italic，两者均以原色 `#E1ECE4` 转为路径。最终 SVG 无 `<text>` 元素，缩略图保留 `192 × 141` 像素画布。
- 稳定 ID `strymon-bigsky-dsp`、全部 6 项控件的原始 `native` JSON 与 `BigSkyDSP.dll` 均与 0.1.2 归档逐字节一致。根目录 `version.json` 仍为 `0.84`。

## 复现命令

```powershell
python pack-development/nepho-reverb/build_panel.py --stage-only
python pack-development/nepho-reverb/build_panel.py --install
python tools/pack_tool.py validate "Pedal Pack/Nepho Reverb"
python -m unittest discover -s tools -p test_pack_tool.py
python tools/pack_tool.py package "Pedal Pack/Nepho Reverb" --output "build/previews/nepho-reverb/reexport-candidate"
```

`package --output` 使用新目录。校验 8 个文件的 SHA-256 后，将候选包作为唯一单块复制到空的 `runtime-stage` 并运行隔离测试。通过后将原导出目录移到预览目录备份，再将候选包移至 `release/Packs/Nepho-Reverb-0.1.3`。

```powershell
& "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe" --runtime "build/previews/nepho-reverb/reexport-qpkl4lv6/runtime-stage" "build/previews/nepho-reverb/reexport-qpkl4lv6/runtime-check"
& "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe" --library "Pedal Pack" "build/previews/nepho-reverb/library-check"
```

## 验证记录

- 安装、校验、打包、单测、隔离运行和全库回归退出码均为 `0`。Pack 校验通过 6 个运行资源，保留 `fidelity=prototype` 提示。32 项单测全部通过。新旧面板通过 20/50/100/200% 命中测试。
- 安装包与发布包 8 个文件的 SHA-256 逐项一致。`BigSkyDSP.dll` 为 `2028a2925ef33a135507b19b6fe189a2babf3dc3850ffd26a6c102359eeb5402`，`version.json` 为 `283df6aa7b16d9ef89fbc02d1365c91987a6d71c0877ee1204a17f14092f0df8`。`visual/visual.json` 为 `bca467cf21b79361ca0ba3e6f4fd8be333b5a6cec85fc125b3647e758c6260fd`，与归档一致。

## 预览与交付产物

- [前后对比](../../build/previews/nepho-reverb/before-after.png)
- [字标与云层局部](../../build/previews/nepho-reverb/details.png)
- [正视面板 2×](../../build/previews/nepho-reverb/panel/front-2x.png)
- [木质板预览](../../build/previews/nepho-reverb/library-check/strymon-bigsky-dsp.png)
- [独立运行包](../../release/Packs/Nepho-Reverb-0.1.3)
