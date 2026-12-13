# Druid Delay (0.1.1) 外观制作记录

- 发布日期为 2026-12-02。原 `Pedal Pack/Walrus Audio Fable [DSP Model]`（0.1.0）已迁至 `Pedal Pack/Druid Delay`。Library 中仅保留一个 `walrus-fable-dsp`。
- 厂商为 `Pedal Lab Factory`，分类为 `Delay` / `Granular`。8 项 `native` 控件的定义与顺序逐字节保留，`FableDSP.dll` SHA-256 为 `097a61a5014305de790277802d7b3d2667ce8513bdafc2e1e1aebb3853ad66c2`。插件版本为 `0.84`。

## 设计

- `93 × 123 × 38 mm` 鼠尾草绿粉体压铸壳，5 mm 圆角（16 段/角），2.8 mm 倒角。两排深森林色扇贝纹旋钮保留 5 档 Program 印刷及命中区。中央铜金色 LED 和镀铬踩钉下方印有 `DRUID / GRANULAR DELAY`。
- 原创林地与水面使用深松靛 `#182e2f`、日照苔绿 `#a4cc88`、赭金 `#ebd07c` 三专色。三种笔触尺度刻画鹿角状枝干、左上受光树冠和逐渐收窄的倒影。LED 金属灯圈使用中性色渐变。所有文字已转路径。终版 SVG 含 682 笔、700 条路径，共 161,886 字节。
- `Description.txt` 使用开源发布清单第四节的中英双语模板。`LICENSE` 保留 DaisySeedProjects 及 Mutable Instruments 的第三方署名与 MIT 条款。

## 构建与本地交付

以下命令从迁移前的旧包运行。迁移后的旧包备份路径记录在 `build/previews/druid-delay/install.log`。

```powershell
python pack-development/druid-delay/build_panel.py
# 预览验收后执行安装
python pack-development/druid-delay/build_panel.py --install
python tools/pack_tool.py package "Pedal Pack/Druid Delay" --output "release/Packs/Druid-Delay-0.1.1"
```

`--install` 先在 Library 内复制候选目录以继承 Windows ACL，再同目录改名。导出工具会重写 `pack.json` 和 `checksums.json`。核对清单语义一致后，本次以 Library 原始字节覆盖导出目录中的这两个文件，再执行校验与隔离运行。

## 验证结果

| 检查 | 退出码 | 结果 |
| --- | ---: | --- |
| 生成预览、安装、导出 | 0 | 审阅通过的 SVG 哈希保持一致 |
| `pack_tool.py validate` | 0 | Library 与独立运行包均通过 |
| `python -m unittest discover -s tools -p test_pack_tool.py` | 0 | 32 项通过 |
| `PedalHostCheck --panel` | 0 | 20/50/100/200% 命中与重绘稳定性通过 |
| `PedalHostCheck --runtime` | 0 | 从最终导出包隔离运行，音频与控件恢复通过 |
| `PedalHostCheck --library` | 0 | 全库回归通过并生成木质板预览 |
| 文件完整性 | 0 | Library 与导出包的全部 8 个文件逐字节一致，原 `native` 与 DLL 对照通过 |

用户已通过外观评审，本地交付待用户签收。开源发布清单条目待用户确认。

- [前后对比](../../build/previews/druid-delay/before-after.png) · [局部放大](../../build/previews/druid-delay/details.png) · [安装后面板](../../build/previews/druid-delay/installed-panel/front-2x.png) · [木质板预览](../../build/previews/druid-delay/library-check/walrus-fable-dsp.png)
- [独立运行包](../../release/Packs/Druid-Delay-0.1.1) · [8 文件 SHA-256](../../build/previews/druid-delay/sha256.txt) · [验证日志](../../build/previews/druid-delay)
