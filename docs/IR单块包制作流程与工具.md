# 基于 IR 的单块包：原理、流程与可复用工具

更新：2026-11-19。本文记录现有 IR 制作流程、BigSky Compact v3 的复现入口与各阶段验收方式。正式插件版本为 0.70。

## 1. 原理与适用范围

IR（脉冲响应）记录设备收到短脉冲后随时间输出的声音。对于线性、时不变系统，任意输入都可以用该响应卷积得到输出：

`y[n] = Σ h[k] · x[n-k]`

这条路线直接测量设备的响应，不需要先训练 NAM，也不需要蒸馏。它适合固定滤波、箱体、静态空间响应及混响的静态部分。旋钮可调时，采集若干参数位置的 IR，再在邻近位置之间平滑插值。

立体声不能简单把左右混成单声道。本项目使用两次独立输入激励，得到四条路径：

`yL = hLL * xL + hRL * xR`

`yR = hLR * xL + hRR * xR`

文件顺序为 **LL、RL、LR、RR**，本项目名称的第一个字母表示输入，第二个表示输出。因此右输入到左输出是 RL。不要套用其他软件相反的矩阵命名习惯。

静态 IR 无法完整描述输入相关包络、失真、压缩、持续变化的调制、音高移调或无限反馈。BigSky 的 Swell 用纯脉冲 IR 回放持续音时，曾比原插件低约 134 dB；这不是多采几个旋钮点就能解决的问题。用户已选择 **IR 为主，允许少量算法补足动态效果**。补充算法仍需独立验证，只能称为近似。

## 2. 先冻结需求和参数映射

1. 确定源插件、版本、声道配置、采样率及宿主延迟，记录所有参数名称、索引、默认值。
2. 明确需要开放的通用旋钮，逐类型确认其真实语义。例如 BigSky 的同一个通用旋钮在部分类型中是 Pre-Delay，在 Magneto / Nonlinear 中是 Feedback。
3. 专有参数固定为各类型默认值；每次采集保存完整快照，不能仅依赖界面显示或假设相同索引含义相同。
4. 先做小规模适用性测试：不同幅度、独立左右输入、重复脉冲、持续音、短音再触发。区分静态核可覆盖部分和动态差异，再决定网格与补充算法。

`PedalPluginProbe` 的参数枚举可复用；当前 capture / verify / references 及参数映射含 BigSky 专用逻辑。换源插件时要修改适配层，现阶段没有任意 VST 一键生成可靠运行包的工具。

## 3. 规划网格，减少没有必要的采样维度

先从最小值、默认值或中点、最大值三个位置开始，再用中间位置验证插值；误差集中的区间才增加点，不把每个旋钮盲目做笛卡尔积。

BigSky 当前是：

- 十种类型：Decay 三点 × Tone 三点，共 90 份矩阵。
- Magneto / Nonlinear：再加入 Feedback 三点，共 54 份矩阵。
- 合计 **144 份四通道矩阵，覆盖全部十二类型**，不是 144 个独立单声道 IR。
- Mod 为 0 时采静态核，调制另行校准；经验证可用独立延迟线表达的 Pre-Delay 使用测量映射，不再增加静态矩阵维度。

这是本次工程的选择，不是所有混响的固定采样数量。遇到非线性参数曲线、强变化区间或更多类型，应重新评估。

## 4. 采集和清洗

1. 每个状态独立激励左输入、右输入，保留两个输出；输出除以激励幅度，得到统一增益的四路径矩阵。
2. 控制源插件状态和预热条件，保存完整参数快照、采集配置、长度、尾音收敛状态；避免前一次声音污染下一次采集。
3. 只移除源插件报告的宿主延迟。BigSky 为 32 样本；不能把混响自身的起音或音乐性前延迟一起裁掉。
4. 检查有限值、声道顺序、峰值、能量、串音、重复一致性及尾音。当前普通采集上限 120 秒，安静窗口规则为 -70 dB；必要时补采更长尾音，并核对与旧采集重合段。
5. 未收敛必须记录，不能把截断淡出当作原设备真实衰减。增长或持续反馈不适合仅靠无限延长文件解决。
6. 对 Swell 这类弱脉冲响应，采用 MLS 周期激励、识别和置信窗口等专项方法。它们测到的是特定激励/状态下的近似响应，不会自动把设备变成线性系统。

直接路径需要单独检查。若矩阵包含固定直达分量，应在加载时从矩阵分离，独立处理后再混合，避免被后置 Mod / Pre-Delay 移动，也避免重复叠加。当前 Swell 的窗口处理必须保留这部分。

## 5. 组装 Bank 和运行包

运行目录的最小结构为：

```text
pack.json
ir/bank.json
ir/matrices/*.wav
visual/visual.json
visual/artwork.svg
```

Pack 的 `parametric` 与 `ir` 二选一。IR 定义包含 `version: 1`、`sample_rate: 48000`、`bank: "ir/bank.json"` 和控件定义。具体必填字段以 `docs/pack-format/pack.schema.json` 为准，不能把此结构示意当作完整清单。

Bank v1 使用 48 kHz、四通道 float32 WAV，`matrix_channels` 固定为 `LL,RL,LR,RR`。每类型记录升序 `decay/tone/secondary` 轴和 `secondary_mode`；单点轴为 `[0]`，多点轴覆盖 0–1。`states` 按类型、Decay、Tone、Secondary 完整排列，记录索引、文件、样本数及可选 SHA-256。

制作阶段 Python 校验器核验声明的 SHA-256；C++ 加载器检查格式、路径、长度和有限数值，目前不核验该 SHA-256。完整字段以 `ir-bank.schema.json` 和实际校验器为准。

外观复用公共硬件绘制器和 SVG 印刷层，只放本次支持的真实硬件控件。类型名称应可识别、可点击，布局和控件命中共用变换；固定种子的装饰只能生成或缓存于非音频路径。

导出包仅包含运行所需资源，不包含原 VST、作者资料、采集快照或制作实验目录。打包后从导出目录独立加载，证明没有暗中引用 `build`。

## 6. 连续旋钮与实时处理

同一类型内，三个网格维度最多选取八个角点，按位置三线性插值。所有角点共用输入历史，参数跨格时不能清空尾音。

仅平滑旋钮数值还不够：长分区的权重若整块跳变仍可能有台阶。当前引擎计算共享历史下的前后输出并逐样本交叉淡化，各长分区有相应过渡时间；不能宣称所有尾音都在 30 ms 内响应。

引擎采用短 FIR 头部和非均匀 FFT 分区，把长尾运算分散到后续样本。文件读取、频谱准备和类型加载放在后台，音频回调复用预分配资源。只准备当前类型，避免一次加载全部类型频谱。

类型是离散选择；加载中继续旧类型，准备完成后交换。当前旧类型尾音不跨类型单独保留。Lite / Full 对 BigSky 使用同一 IR 引擎，不应宣传为两套声音品质。

## 7. 验证：分别回答“正确”“连续”“像不像”

- **格式与数学正确**：完整网格、哈希、四路径、采样率转换、可变块长；与直接卷积对照，并验证角点及插值中点。
- **动态与音色**：另准备未用于拟合的拨弦、和弦、短音再触发、不等左右输入、持续音和尾音；对齐后成对听，使用相同防削波增益，不能分别匹配响度来隐藏偏差。
- **连续操作**：全部类型切换、全范围扫动、快速改选、加载取消、状态恢复、复制/撤销，以及不同缩放下的控件命中。
- **资源与稳定性**：测加载时间、内存、回调平均/峰值和受监测分配；对比优化时使用同输入、同轨迹、同核心，并避免并行构建干扰。一次离线测量不能保证所有 DAW 实时性能。
- **交付独立性**：运行包完整校验、实际 VST3 加载、导出库加载及试听文件检查。

能量相近不等于音色相似；频谱拟合改善不等于用户听感验收。凡用来选择配方或调参的材料，都不能再称最终留出验收集。

## 8. 已有工具如何复用

运行包、试听、参考图和历史清理记录见 [IR 单块资产索引](IR资产索引与恢复.md)。执行下方原插件采集命令前，将 `$bigSkySource` 设为你 VST 文件夹内的 BigSky.vst3 路径。

| 工具 / 源码 | 用途 | 复用边界 |
| --- | --- | --- |
| `PluginProbe.cpp`、`BigSkyCapture.h` | 枚举 VST、默认快照、独立左右采集、参考渲染 | 枚举宿主可复用；采集适配和参数索引需按设备修改 |
| `prepare_bigsky_capture.py` | 从默认快照生成显式网格任务 | 当前硬编码十二类型及映射 |
| `analyse_bigsky_ir.py`、`assemble_bigsky_bank.py` | WAV 分析、矩阵核验、Bank 与前延迟分析 | 分析思路可复用，目录/设备约定需改 |
| `identify_bigsky_mls.py`、`denoise_bigsky_mls.py` | MLS 识别、湿响应置信窗口与直达分量保留 | Swell 专项实验，不能自动推广 |
| `extend_bigsky_tails.py`、`prepare_bigsky_hybrid_bank.py` | 补采合并、混合方案组装 | BigSky 专用，保留未收敛标记 |
| `calibrate_bigsky_dynamics.py`、`fit_bigsky_modulation.py`、`validate_bigsky_modulation.py` | 动态/Mod 校准、独立材料筛选 | 配方按类型验证，不能跨设备照搬 |
| `MorphConvolver.h`、`IRPedal.*` | 四通道卷积、插值、后台准备与参数处理 | 当前公共运行引擎，可复用于符合 Bank 的新包 |
| `IRCheck.cpp`、`IRRender.cpp`、`IRHostTests.h` | 数学对照、离线渲染、宿主集成验证 | 公共基础；专项测试含 BigSky 夹具 |
| `test_ir_pack.py`、`pack_tool.py`、三个 Schema | 格式、路径、哈希检查及运行包导出 | 公共制作工具 |
| `prepare_bigsky_candidate.py`、`check_bigsky_candidate.py` | 冻结运行数据、生成成对试听、核验快照 | 当前路径和候选约定为 BigSky 专用 |
| `make_bigsky_prototype.py`、`make_panel_artwork.py` | 面板与印刷层生成 | 前者为 BigSky 配方，后者为公共制作辅助 |
| `check_bigsky_review_performance.py` | 优化前后逐样本与性能对照 | 需要保留旧二进制；固定输出目录不可直接重复覆盖 |
| `release_manager.py`、`verify_bigsky_review_release.py` | 正式交付与本次独立完整性检查 | 发布器通用；后者绑定 BigSky 0.70 的验收数量 |

命令示例（项目根目录执行，`python` 需为装有 NumPy 的环境，输出使用新目录）：

```powershell
# 通用：查看源插件参数；采集子命令仍需设备适配
& build/PedalPluginProbe_artefacts/Release/PedalPluginProbe.exe $bigSkySource
# BigSky：验证默认与基本响应，随后用生成的快照规划任务
& build/PedalPluginProbe_artefacts/Release/PedalPluginProbe.exe $bigSkySource --verify build/my-ir-verification
python tools/prepare_bigsky_capture.py build/my-ir-verification/verification.json build/my-capture-jobs.json
& build/PedalPluginProbe_artefacts/Release/PedalPluginProbe.exe $bigSkySource --capture build/my-capture-jobs.json
# 通用：校验实际包；导出只带运行资源的新副本
python tools/pack_tool.py validate 'Pedal Pack/BigSky'
python tools/pack_tool.py package 'Pedal Pack/BigSky' --output build/my-runtime-pack
# 通用：按新任务渲染；输入是立体声交错 float32，控制值为 0–1
& build/Release/PedalIRRender.exe 'Pedal Pack/BigSky' 'Pedal Pack/BigSky/ir/bank.json' build/my-ir-render build/my-input.f32 build/my-render-jobs.json
```

注意 `prepare_bigsky_capture.py` 生成的 `output` 默认为任务文件旁的 `bigsky-matrix-capture`，重采前应改为新的目录名，避免与保留采集冲突。`assemble_bigsky_bank.py` 还依赖专门的前延迟采集，以上不是完整一键流水线。旧 `--audit` 采样器已禁用，不得恢复。

## 9. 当前结论与清理约定

当体积优先且允许近似音色时，BigSky Compact 以实测短立体声 IR 保留起音，双频带反馈网络或交叉回声生成长尾。先使用 `tools/prepare_bigsky_compact.py` 生成新目录，再走常规 Pack 校验与导出。加 `--adaptive-fronts` 可生成 v3 Bank，为 Magneto 和 Nonlinear 的不同 Decay 网格使用各自的短 IR 长度与算法入口。检查每类型的尾音超出短 IR 支撑、连续扫动、宿主恢复和配对听感。详见 [BigSky Compact 轻量混响](BigSky-Compact轻量混响.md)。

当前正式 0.70 包含十二类型、144 矩阵和成对试听，仍待用户音色验收。Chorale 在新合成拨弦材料中总能量偏高约 6.28 dB；Shimmer 移调、Swell 再触发/弱尾、部分调制和极端持续反馈仍有差异。运行包成立不等于声音已完全还原。

保留源插件、原始采集、参数快照、有效运行矩阵、当前 Bank、校准来源、当前试听、日志/报告、构建工具和正式交付。可清理已被替代的离线引擎渲染及已确认无效的旧采集；报告仍保留，但历史报告里的音频路径可能不再存在。需要复测时在新目录重新渲染。

本次清理工具为 `tools/cleanup_bigsky_intermediates.py`，默认只列计划，`--apply` 才删除显式白名单中的音频。每次执行生成清单，记录文件、大小与 SHA-256；清单见 `docs/maintenance/`。它不是通用自动垃圾识别器，新增清理范围必须先检查依赖。

2026-11-19 按用户要求删除项目内 BigSky 原材料归档。采集目录保留 JSON 报告，重做依赖历史原始音频的实验时需要重新采集。运行包与现有试听可直接使用。NAM 可再生音频缓存和两份无效旧 IR 副本已清理，详见 `docs/硬盘占用优化记录.md`。
