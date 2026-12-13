# Tape Clean Boost 0.1.2

## 面板

- 原 Xotic EP Booster 模型的原创去标面板，Library 厂商为 Pedal Lab Factory，效果类型保持 Boost，Pack ID 保持 `xotic-ep-booster-circuit`。
- 按 Xotic EP Booster [原厂产品页](https://www.xotic.us/effects/ep-booster/)与 [2011 年 4 月说明书](https://xotic.us/manuals/pdf/EP_Booster_manual.pdf)确认的外形尺寸和控件类别：38 × 89 × 38 mm，单增益旋钮、状态灯及旁路踩钉，音色 DIP 在壳内。未测量真机，也不把原创外壳、颜色、丝印或硬件位点称作原厂复刻；视觉 `fidelity` 保留 `prototype`。
- 暖象牙粉体压铸壳，复用 `edge=cast` 左上光与确定性漆面；深青黑滚花旋钮、琥珀灯、镀铬踩钉。磁带卷盘在透明 SVG 中由深青与氧化红实色图形构成；刻度、字标均为矢量路径，不依赖运行字体。磁带图案无独立交互。

## 复现与交付

把基线 Pack 复制到独立的暂存目录（不复制旧 `checksums.json`），用安装了 `fonttools` 的 Python 生成面板。脚本使用 Windows 自带 Arial Bold 和 Consolas Bold，字体本身不进入 Pack。

```powershell
python pack-development/tape-clean-boost/build_panel.py <staged-pack>
& build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe --panel <staged-pack> <preview-dir>
# 用 front-1x.png 替换暂存 Pack 的 thumbnail.png，再封装并生成新哈希。
python tools/pack_tool.py package <staged-pack> --output <new-output-folder>
```

- [俯视 2×](../../build/previews/tape-clean-boost/panel/front-2x.png) · [木质板实际宿主预览](../../build/previews/tape-clean-boost/host/xotic-ep-booster-circuit.png) · [本地运行包](../../release/Packs/Tape-Clean-Boost-0.1.2)。不要将多个旧新版本同时放在同一 Library 根目录。
- `native` 完整契约未变，`gain` 继续绑定面板旋钮，`mode` 继续承载 Flat/Bass 宿主状态。`EPBoosterDSP.dll` SHA-256：`9726d3cec0b34dc4894737936a5554d2048138a462ee9e470e1cdec4ffe00b11`。不重跑或重新宣称旧校准结论。
- Pack 校验、32 项 Pack 工具单测、20/50/100/200% 控件命中、隔离 Library 的音频与隐蔽开关状态恢复、全库宿主回归（含移动路径恢复）均通过；Library 与独立运行包 8 个文件逐字节一致。插件仍为 0.84，仅本地交付，待用户确认外观。
