# IR 单块资产索引

## 日常开发和试听

| 资产 | 位置与用途 |
| --- | --- |
| 制作、参数网格、验证与交付 | [IR 单块包制作流程与工具](IR单块包制作流程与工具.md) |
| Pack 与 Bank 格式 | [Pack 格式目录](pack-format/)，包含 Bank v1、v2、v3 的校验约定 |
| 制作与检测工具 | `tools/pack_tool.py` 校验和导出，`tools/prepare_bigsky_compact.py` 生成短 IR 与尾音参数，`tools/check_bigsky_compact.py` 验证尾音与导出试听 |
| Compact Adaptive 试听版 | `build/bigsky-adaptive-20261119/Preview/Start-Compact.cmd`，BigSky 包 60.9 MiB，使用独立库设置 |
| Compact 试听与测量 | `build/bigsky-adaptive-20261119/Listening-Final/`，上一 Compact 的十二组对照在 `build/bigsky-compact-20261118/Listening/`。[轻量混响记录](BigSky-Compact轻量混响.md) |
| 完整 IR 运行基线 | `Pedal Pack/BigSky/ir/` 用于源码工作区与重新生成 Compact。正式 0.70 和完整 IR 的试听位于 `release/Pedal-Lab-0.70/` |
| BigSky 面板素材 | `Pedal Pack/BigSky/visual/` 是运行印刷层，`authoring/`、两张俯视参考图用于重做和验收外观 |

工作区的完整 IR 和正式交付各自保持可直接加载。运行包、Compact 生成、Pack 校验和已有试听可直接使用现存数据。新设备仍需确定其采集映射、模式和目标音色。

## 源插件与历史材料

- 原版 BigSky VST3 由用户保存在自己的 VST 文件夹。重新采集时给探测工具传入那个 VST3 的路径。
- 项目内两份原材料 ZIP 已按用户要求删除，包括原始 144 组采集 WAV、原版 VST3 副本、补采和校准音频。校准设置、源参数快照、报告和脚本继续作为制作记录。需要历史原始音频的旧实验须重新采集。
- 0.70 的完整 A/B 试听从正式目录的 `previews/bigsky-listening/` 获取。工作区重复 WAV 已对照该目录逐份核验。旧 CPU 基准的临时渲染由日志、任务、输入和复测工具支撑。

## 2026-11-19 清理记录

330 个制作文件移入无损归档，归档内容逐份验证 SHA-256，原版 VST3 另做解包抽检。清除 50 份与正式版相同的试听 WAV 和 64 份旧性能渲染。扣除新增归档后净释放 **2,210,603,084 字节（2.06 GiB）**。正式 0.70、两版 Compact 运行包的哈希以及清理后的 Adaptive 工程恢复检查通过。

随后按用户要求删除两份原材料 ZIP，额外释放 **4,583,479,564 字节（4.27 GiB）**。历史归档清单仅供追溯。

- [原材料删除清单](maintenance/bigsky-source-purge-20261119.json)
- [原材料归档清单](maintenance/bigsky-authoring-closeout-20261119T044751295378Z.json)
- [试听去重清单](maintenance/bigsky-listening-duplicates-20261119T044227534898Z.json)
- [旧渲染清理清单](maintenance/ir-cleanup-20261119T044227746802Z.json)
