# Corridor Compressor 0.1.2

2026-12-02 用户验收。原 `EarthQuaker Devices The Warden (Circuit Model)` 已迁至 `Pedal Pack/Corridor Compressor`，厂商为 Pedal Lab Factory，效果分类为 Compressor。

## 外观与兼容性

- `66 × 120 × 38 mm` 天蓝色粉体压铸壳，5 mm 圆角，正面无侧插孔及 IN/OUT 标识。两排深色滚花旋钮配转路径的 Century Gothic Bold 标签。
- 原创「The Optical Corridor」使用深蓝 `#0e2438` 与冰蓝 `#b8e6f8` 两种平涂专色。五道拱门、侧廊和横向光带向金色 LED 汇聚。前景光带在踩钉两侧留空，冷色镍钢灯圈由独立硬件图层绘制。底标为 CORRIDOR / COMPRESSOR。
- 保留 Pack ID `eqd-the-warden-circuit` 与完整的 `native` 定义。控件顺序为 `param1` Tone、`param2` Attack、`param3` Release、`param4` Level、`param5` Ratio、`param6` Sustain。
- 原光学压缩器 DSP 逐字节保留。`runtime/windows-x64/WardenDSP.dll` SHA-256 为 `0F06848AC5E2705B09BFB968C9A9D05ADA190B30ABC9D848F50F1197C6F8EC5A`。插件 `version.json` 保持 `0.84`。

## 构建与本地交付

以下命令从迁移前的旧包运行。迁移后的旧包保留在 [install.log](../../build/previews/corridor-compressor/install.log) 所列回滚目录中。

```powershell
python pack-development/corridor-compressor/build_panel.py
# 预览验收后安装
python pack-development/corridor-compressor/build_panel.py --install
python tools/pack_tool.py package "Pedal Pack/Corridor Compressor" --output "release/Packs/Corridor-Compressor-0.1.2"
```

安装在 Library 内复制候选包，再同目录改名，使目标及子项继承 Windows ACL。导出工具重写 `pack.json` 并按新字节生成 `checksums.json`。核对清单与重算哈希后，将这两个文件恢复为 Library 原始字节，再对导出目录重新校验。

## 验证结果

| 检查 | 退出码 | 结果 |
| --- | ---: | --- |
| 安装与导出 | 0 | Library 旧路径已移除，保留回滚副本。新目录及全部子项通过 ACL 继承检查 |
| `pack_tool.py validate` | 0 | Library 与独立运行包均通过，分别识别 7 项运行资源 |
| `python -m unittest discover -s tools -p test_pack_tool.py` | 0 | 32 项通过 |
| `PedalHostCheck --panel` | 0 | 20/50/100/200% 命中、重复绘制稳定及跨型号 ID 复用通过 |
| `PedalHostCheck --runtime` | 0 | 验证最终导出的隔离副本，模型音频、视觉元数据及独立控件恢复通过 |
| `PedalHostCheck --library` | 0 | 53 个 Pack，以及旧工程恢复、快速请求取消与多单块链回归通过 |
| 文件完整性 | 0 | Library、候选与独立运行包的 9 个文件逐字节一致 |

面板保留 `fidelity: prototype`，校验器输出 `NOTE Visual likeness is a prototype; hardware/reference sign-off required`。本次验收针对原创外观。

- [前后对比](../../build/previews/corridor-compressor/before-after.png) · [局部放大](../../build/previews/corridor-compressor/details.png) · [安装后面板](../../build/previews/corridor-compressor/panel-final/front-2x.png) · [木质板预览](../../build/previews/corridor-compressor/library-check/eqd-the-warden-circuit.png)
- [独立运行包](../../release/Packs/Corridor-Compressor-0.1.2) · [9 文件 SHA-256](../../build/previews/corridor-compressor/sha256.txt) · [验证日志](../../build/previews/corridor-compressor) · [开源发布清单](../../docs/开源发布清单.md)
