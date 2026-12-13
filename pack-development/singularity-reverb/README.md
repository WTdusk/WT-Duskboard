# Singularity Reverb 0.1.2

2026-12-02 用户已验收原创外观。原 `Pedal Pack/Eventide Blackhole [DSP Model]` 已迁至 `Pedal Pack/Singularity Reverb`，厂商为 Pedal Lab Factory，效果分类为 Reverb。

## 外观与兼容性

- `114 × 122 × 40 mm` 深渊曜黑粉体压铸壳，5 mm 圆角。星光冰青与视界钴紫蓝双专色路径丝印描绘引力透镜、前景吸积盘和光子环。正面保留六枚旋钮、两枚带金属灯圈的 LED 和 Bypass / Freeze 双脚钉。
- 保留 ID `eventide-blackhole-dsp`、逐字节一致的 `native` 定义和原 `LICENSE`。八项原生控件为 Mix、Gravity、Feedback、Size、Lo、Hi、Freeze 和 Mod Depth。Mod Depth 保留宿主自动化，正面不设旋钮。
- DSP 未改动。`runtime/windows-x64/BlackholeDSP.dll` SHA-256 为 `feb0db63cb2de90c7ad707be3378da46728e966f32d443be41859401203f499d`。`version.json` 字节一致，插件版本保持 `0.84`。

## 构建与本地交付

以下命令适用于旧包仍在原路径的工作区。默认模式生成 SVG 配方、候选包和预览。验收后，`--install` 将候选包安装至 Library，并同时导出 `release/Packs/Singularity-Reverb-0.1.2`。脚本验证文件字节与宿主回归后清理旧包的临时回滚副本。

```powershell
python pack-development/singularity-reverb/build_panel.py
python pack-development/singularity-reverb/build_panel.py --install
python tools/pack_tool.py validate "Pedal Pack/Singularity Reverb"
```

## 验证结果

| 检查 | 退出码 | 结果 |
| --- | ---: | --- |
| `build_panel.py --install` | 0 | Library 迁移与独立运行包导出完成 |
| `pack_tool.py validate` | 0 | Library 与独立运行包各通过 7 项运行资源校验 |
| `python -m unittest discover -s tools -p test_pack_tool.py` | 0 | 32 项通过 |
| `PedalHostCheck --panel` | 0 | 20/50/100/200% 面板命中、重绘稳定及跨型号 ID 复用通过 |
| `PedalHostCheck --runtime` | 0 | 隔离运行的音频、视觉元数据及独立控件恢复通过 |
| `PedalHostCheck --library` | 0 | 53 包回归通过，覆盖旧工程恢复、请求取消与多单块音频链 |
| SHA-256 与文件比对 | 0 | Library、导出、候选及隔离副本的 9 个文件逐字节一致 |
| Windows ACL 与读取验证 | 0 | Library、独立运行包、制作和预览目录均继承权限，当前本地用户账号可读取全部文件 |

面板元数据仍为 `fidelity: prototype`。本轮验收范围为原创外观。

- [前后对比](../../build/previews/singularity-reverb/before-after.png) · [局部放大](../../build/previews/singularity-reverb/details.png) · [安装后面板](../../build/previews/singularity-reverb/panel-final/front-2x.png) · [木质板预览](../../build/previews/singularity-reverb/library-check/eventide-blackhole-dsp.png)
- [独立运行包](../../release/Packs/Singularity-Reverb-0.1.2) · [9 文件 SHA-256](../../build/previews/singularity-reverb/sha256.txt) · [安装日志](../../build/previews/singularity-reverb/install.log) · [开源发布清单](../../docs/开源发布清单.md)
