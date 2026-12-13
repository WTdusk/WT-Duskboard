# IR 单块制作与 BigSky 开发记录

2026-11-15。当前正式交付为 0.70，BigSky IR Hybrid 已进入正式包并等待用户音色验收；本轮仅整理可复用方法与清理已替代中间音频，不更新版本号。通用制作指南见 `docs/IR单块包制作流程与工具.md`，清理回执见 `docs/maintenance/`。

用户已选择“IR 为主，允许少量算法补足动态效果”。全部 12 类均需保留，专有参数保持原插件默认值，不提供专有旋钮。

本文保留各阶段历史，后文的“未交付 / 0.69”等旧状态以顶部及 HANDOFF 当前状态为准。2026-11-15 已清理部分被替代的引擎渲染与无效旧采集音频，对应 JSON / 日志仍保留；历史音频路径不保证存在，具体见清理回执。

## 已实现的开发接口

Pack 的音频定义在 `parametric` 与 `ir` 中二选一。IR 定义为：

```json
{"ir":{"version":1,"sample_rate":48000,"bank":"ir/bank.json","controls":[]}}
```

`controls` 复用既有控件定义。IR 角色为 `gain`（Decay/Time/Room Size）、`tone`（Tone/Damping）、`aux1`（Pre-Delay/Feedback）、`aux2`（Mod）、`mix`、`ir_type`；软件输出增益可保留 `level`，不能在硬件面板增设旋钮。`ir_type` 是独立的 12 档宿主参数，`mix` 为百分比。二者追加在所有旧宿主参数之后；旧 `mode` 保持四档及原归一化，不用于新类型选择。

Bank v1 包含 `version=1`、`sample_rate=48000`、`matrix_channels="LL,RL,LR,RR"`、有序的 `types` 和 `states`。矩阵四通道依次为左输入到左输出、左输入到右输出、右输入到左输出、右输入到右输出。文件为 48 kHz 四通道 float32 WAV，禁止折叠立体声。

每种类型包含 `index`、递增的 `decay/tone/secondary` 轴及 `secondary_mode`（`predelay` 或 `feedback`）。单点轴必须为 `[0]`；多点轴覆盖 0–1。状态按类型、Decay、Tone、Secondary 顺序完整排列，包含 `type/d/t/s/file/samples`。可带采集 SHA-256，Python 制作校验器会核对；C++ 运行加载检查矩阵格式、长度、路径及有限数值，尚未校验该 SHA-256。

同一类型内采用共享输入历史和多点权重平滑，不在旋钮跨网格时清空尾音。按当前选中类型准备矩阵，避免一次加载全部类型的频谱；类型切换在后台准备，通过既有线路交换机制提交。此时旧类型尾音尚未单独保留。

可选的每类型调制配方为 modulation: {shape: "diffuse", rate_hz: 0.5, depth_ms: [0, 1, 2]}。shape 为 sine 或三个独立连续相位的 diffuse，rate_hz 为 0.01–8；三个深度对应 Mod 0/0.5/1，必须从 0 开始、单调非降且各为 0–20 ms。平滑后的 Mod 在相邻深度之间连续插值；实际读头范围为深度的 0–2 倍，保持在预分配延迟线内。配方只作用于卷积湿声，独立直接路径和干声混合保留。未声明时继续原近似。Schema、Python 与 C++ 同步检查；这是可校准的后置近似，不能将配方数值当作原插件内部算法参数。

`visual.hardware[].style="rotary"` 允许离散类型参数画成实体旋钮。`slide/toggle` 仍仅限真实两档 Mode。外观、Python/C++ 校验与 `visual.schema.json` 同步。BigSky 通用控件原型在其 `visual/` 和 `authoring/`；未实测尺寸、未完成视觉验收，保持 `prototype`。B/C Bank、VALUE、PARAM 1/2 没有作为可操作控件实现。

## 采样依据与证据

- 原插件 BigSky 1.2.0，117 参数、立体声，报告延迟 32 样本。采集保存全部参数快照并检查所有专有参数未变化。
- `tools/prepare_bigsky_capture.py` 与 `PedalPluginProbe --capture` 使用显式参数映射。Nonlinear 通用 Time 为 50，Feedback 为 51，专有 Decay 57 不得变化。
- 已完成 144 个四通道矩阵状态，位于 `build/bigsky-matrix-capture/`。Decay/Tone 各三个点，Magneto/Nonlinear 增加三个 Feedback 点；Mod 为 0。独立左右激励，移除宿主延迟，保留音乐性起音。最大记录 120 秒，尾部 20 ms 渐隐。
- 已完成 30 个前延迟校准状态。多数类型中点约 93.46 ms、末端约 1499.81 ms，运行按测量点拟合幂曲线；Swell 后续用另两份 MLS 的交叉响应完成单独校准，见下文。
- 旧 `--audit` 采样器已禁用。72 份旧单声道文件和旧 `pack.draft.json` 不作为有效音频包使用。
- Swell 原始单脉冲响应不足，条件差分识别又有显著电平误差。另完成九个 MLS 周期响应，保存原始记录，独立提取到 `build/bigsky-swell-mls-derived/`。这些估计含非线性识别噪声，不得直接当作可靠长尾。
- `tools/denoise_bigsky_mls.py` 产生实验性的置信窗口响应，丢弃与识别噪声不可区分的部分；这不是尾音收敛的测量证据，也不是最终获准的 Swell 数据。
- `tools/compare_bigsky_reference.py` 生成独立左右持续音、两种电平复音及短噪声。原插件 `--references` 与开发引擎分别渲染，无增益/时间拟合。能量误差和波形残差仅用于诊断，不是听感相似度评分。

## 验证与待完成事项

已通过独立 2×2 矩阵卷积、可变块长、全部分区边界、保留尾音，以及精确重复输入列的压缩计算检查。八角点、20 万样本矩阵、45 万样本输入与长分区历史环回对照直接 FIR 最大误差约 3.85e-9。新增宿主检查覆盖双视图、立体声、旧 Mode、工程 UUID/槽位、IR 参数、复制与撤销、尾音报告及受监测 C++ new 分配；直接路径分离、同对象更换未缓存类型、32/44.1/48/88.2/96/192 kHz 与 1/127/513 样本块检查通过。测试合成矩阵不能证明 BigSky 听感。

最终宿主专项见 `build/bigsky-ir-host-final.log`，七项回归见 `build/bigsky-integration-regression-final.log`；IR 格式测试包含既有 NAM 共 40 项。宿主尾音按活动路径上的实际 IR 长度相加，额外包含前延迟/调制余量，未连接节点不增加尾音报告。

长分区计算已分摊到具有调度余量的后续样本，保留零额外卷积延迟。测量中降低了单次回调尖峰，但增加平均开销；不能推定所有缓冲、宿主或多实例实时可用。具体数值以 `build/bigsky-hybrid-render-*.log` 和 JSON 为准，原一次加载全部矩阵的内存/耗时结果已不代表当前按类型加载实现。

较早的默认状态离线测量为 `build/bigsky-hybrid-render-final/`，日志同名前缀 `.log`。12 类默认状态、128 样本块均有声且有限，受监测 C++ new 分配为 0，平均约 0.13 ms、最大约 0.57–1.64 ms。它只代表当时的默认状态，不能代表当前平滑引擎、全范围转动或宿主实时性；最新扫动证据见下文。该阶段的 Swell 短音约 +2.23 dB、复音约 -3.53 dB，已由后续触发及 MLS 修正结果更新。

Swell 后续单独补测两个 MLS 前延迟状态，以左右交叉响应相关检测排除直接路径，得到 4486 / 71991 样本（约 93.46 / 1499.81 ms）。实验 Bank 已记录分开的直接路径（742 样本、左右增益约 1.676），运行加载将该分量从矩阵移出，单独回放，不受前延迟和 Mod 影响。动态起音仍为近似；短音复位修正后，独立短噪声组的总能量偏差由约 +15 dB 降至约 +2 dB，不能外推所有演奏材料。

可选 `types[].direct_path` 为 `{"delay_samples":742,"gains":[1.676,1.676]}`。它描述已包含在矩阵对角线中的直接脉冲；加载时扣除此脉冲并以同一延迟/增益单独处理。禁止对已移除直接脉冲的矩阵再次声明此字段。延迟为 0–96000 整数，增益为有限的 ±4 范围。未声明时保持原矩阵处理。

正式交付前仍需完成：Swell 完整动态与微弱尾音；Chorale 等动态类型的声音对照；Mod 与 Shimmer 算法补充的测量校准；下文剩余的 12 组非 Swell 长尾（Magneto 最大反馈包括持续或增长响应，不能只加长静态 IR）；快速类型切换及多采样率压力检查；完整构建/包校验。通用控件外观原型已生成并检查缩放命中，尚未完成真机视觉验收。

## 本轮继续推进：旋钮平滑、触发测量与长尾补采

长分区原先按整块固定混合权重，固定参数测试正确，但不能保证转动旋钮时平滑。新增 65001 样本处孤立延迟、持续直流输入、两种不同增益 IR 的测试，复现最大单样本跳变约 0.499968。现在改为 overlap-save，以共享完整历史分别计算前后两组权重，并逐样本交叉淡化；长分区的工作仍提前分散调度。相同测试的跳变约 3.052e-5，末态约 0.499979（浮点平滑权重舍入）。证据为 build/bigsky-morph-before.log 与 build/bigsky-smooth-convolution-final.log。长尾权重还会经过各分区的交叉淡化时间，不能把所有尾部响应都称为 30 ms；音频本身未增加卷积延迟。

tools/calibrate_bigsky_dynamics.py 新增原插件测量材料：

- build/bigsky-mod-calibration/：全部 12 种类型，Mod 为 0/0.5/1，共 36 份，左右分别输入 997/1511 Hz。mod-analysis.json 记录频谱展宽；这是调制校准材料，不能据此唯一反推出内部算法，也尚未用这些数值替换当前统一的调制近似。
- build/bigsky-swell-side-grid/：Decay/Tone 九个组合、多个电平/音长的纯反相信号。它们都不触发 Swell，初始直接增益保持约 1.676。**这只证明未触发状态，不代表侧信号始终绕过渐入。**
- build/bigsky-swell-trigger-calibration/：持续反相 997 Hz 载波上加入 223 Hz 中央信号。测得中央起音会重置两声道的渐入；起音后约 0.1/0.2/0.6/1 秒的增益约为 0.039/0.137/0.589/0.844，短音结束后仍继续上升。运行补充改为初始开放、中央起音触发、两级约 0.3 秒平滑，下一起音重置，替代原先随有声/无声开关的一阶门控。实际触发阈值、复杂演奏及后期再触发仍需进一步验证。

tools/denoise_bigsky_mls.py 修正置信窗口误伤已识别直接脉冲的问题：从干净 MLS 状态稳健估计共同的 742 样本、约 1.675775 增益，先移出直接分量，再投影左右输入的共同湿响应、做置信窗口，最后恢复直接脉冲。原高 Decay/Tone 数据的输入列差异污染最高约 7%，已保留逐状态污染指标，不能再把所有九份状态的差异都称为单个完美脉冲。新数据为 build/bigsky-swell-mls-windowed-preserved-v2/；旧实验保留用于追溯。

tools/compare_bigsky_swell_envelope.py 以相同修正 IR 比较新旧包络，无增益拟合。新触发包络的持续音能量偏差约 +0.17 dB、波形残差约 -15.9 dB；复音仍约 -2.1 dB，短噪声仍约 -3.8 dB，说明还原仍不完整。这里的材料已参与算法选择，不能再称为最终未参与调参的留出验收集。实际 C++ 输出需另以渲染报告为准。

tools/extend_bigsky_tails.py 根据旧尾音实测衰减选择 180 秒内有望达到门限的状态，再独立重新采集。三份 Nonlinear 中等 Time/最大反馈在约 142.005 秒收敛，一份 Plate 最大 Decay/最低 Tone 在约 127.999 秒收敛；两段安静窗口均达到原 -70 dB 规则，原专有参数未变，与旧记录重合部分（排除旧末端渐隐）逐样本完全相同。build/bigsky-extended-tail-merge.log 保存 SHA-256 和对照。原先 16 组未收敛非 Swell 长尾现剩 12 组；Swell 的九份置信窗口仍另记为未测得完整收敛。

最新实验 Bank 为 build/bigsky-bank.smooth-tail-experiment.json。PedalIRRender 可增加第六个参数指定任务 JSON，支持指定通用控件与 sweep=true，输出各任务的浮点音频、有限值/分配/耗时与最大相邻样本变化。扫动使用不同周期的连续三角曲线，跨过所有轴采样点；相邻样本变化含输入自身变化，不能单凭该数值认定是否有爆音。

所有实验 Bank 都在 `build/`，未创建 BigSky 的运行 `pack.json`，既有 0.69 release 未替换。

全范围扫动测量 `build/bigsky-sweep-host-fp-final/` 匹配真实插件已有的微小浮点数处理模式，报告 `audio_denormals_flushed=true`。12 类均有声且有限，受监测 C++ new 为 0；128 样本块平均 0.626–2.460 ms，各类型最大实测 2.834–25.655 ms。48 kHz 下该块预算为 2.667 ms，极长尾多点变化仍有实时风险。运行未固定核心，不能把最大值等同 DAW 的保证或确定上限。旧 `bigsky-smooth-sweep-final` 没有匹配浮点模式，耗时不能代表真实宿主。

曾实验先聚合各角点频谱系数再与输入相乘，`build/bigsky-coefficient-blend-parity.json` 的十二类型数值对照通过，但没有稳定的性能收益，已经撤回。当前保留 overlap-save 和第一层连续循环快路径。恢复后的构建见 `build/bigsky-retained-smooth-build.log` / `bigsky-retained-final-link.log`；宿主专项 `bigsky-retained-host-final.log` 通过，包含 Swell 初始开放、反相不触发、单边起音同时抑制两声道。`bigsky-retained-integration-final.log` 七项回归通过（33.16 秒）；Python 格式检查 40/40 见 `bigsky-smooth-python-tests.log`。

随后保留了另一项有明确测量结果的改进：在每个样本的既有调度预算内连续处理相邻频点，减少每个频点都重新分发状态、取模和查询矩阵资料的开销；不改变各矩阵、分区的浮点累加顺序或截止时间。`build/bigsky-span-sweep-final/` 与 `bigsky-sweep-host-fp-final/` 的十二类型使用相同输入、连续控件轨迹及浮点模式，**所有输出逐样本完全相同**，回调受监测 C++ new 为 0。对照为 `build/bigsky-span-parity.json` / `.log`。此次平均 128 样本块为 0.489–1.287 ms，单类型最大观测 2.125–9.219 ms；未固定核心、并非同进程交替基准，不宣称严格提速百分比，单次尖峰也仍超出 2.667 ms 预算。

该阶段构建为 `build/bigsky-span-build.log` / `bigsky-span-link.log`；`bigsky-span-host.log` 宿主专项通过，`bigsky-span-integration.log` 七项回归通过（32.81 秒）。该阶段未修改采样数据、声音补充算法、版本或交付包。不能以完全相同的输出证明其已与原 BigSky 相同；随后调制开发结果见下文。

## 按类型校准 Mod：Cloud 与 Reflections

新增 tools/fit_bigsky_modulation.py，以原 997/1511 Hz 测量选择后置延迟近似。分析覆盖载波两侧 96 Hz，替代原先可能丢掉宽调制能量的 30 Hz 摘要；比较多个频段的归一化功率分布，不拟合整体增益。每类型固定波形与速率，只拟合 Mod 0/0.5/1 的单调深度，得到可连续插值的配方，不把每一旋钮位置当作独立开关。频谱指标只是诊断，不能解释为音色相似百分比，也不能据此反推原算法。

冻结模型后，tools/validate_bigsky_modulation.py 生成 431/2389 Hz、不等左右声道电平、Mod 0/0.25/0.5/0.75/1 的材料，重新采集 Cloud、Reflections、Room、Hall、Plate、Spring 共 30 份原插件输出。位于 build/bigsky-mod-unseen-check/source/，完整参数快照和专有参数检查继续保留。模型选择前未使用这些音高和中间档位；结果随后用于决定采用哪些类型，因此它们不是最终交付的留出验收集。

诊断要求所有非零档位的频段分布距离相对旧方案改善至少 15%，绝对能量误差不额外恶化超过 1 dB。初筛通过 Cloud、Reflections、Plate；查看新材料后再加绝对能量误差不超过 1.5 dB 的保守筛选，排除 Plate（部分档位仍低约 6 dB）。Room、Hall、Spring 有位置没有达到初筛规则，不采用其拟合结果；这次不修改其旧近似。Bloom、Chorale、Shimmer、Magneto、Nonlinear、Swell 未纳入这种静态核心的调制拟合。

最新 Bank 为 build/bigsky-bank.calibrated-mod-experiment.json，保留全部 144 状态及十二类型，仅 Cloud 与 Reflections 增加 modulation 元数据。Cloud 使用 diffuse，约 0.547146 Hz，深度 [0, 3.760603, 8.038113] ms；Reflections 使用 diffuse，约 0.226007 Hz，深度 [0, 0.823122, 1.759385] ms。它们是近似模型的拟合值，不是原插件内部速率/延迟测量值。原 Mod 0 的各类型核心不变，其他类型保留原补充算法。

证据与限制：

- build/bigsky-mod-fit-continuous.json 记录冻结前的拟合；build/bigsky-mod-unseen-result.json 记录不同音高及中间档位诊断。两类型通过四个非零档位，Cloud 的稳态能量误差绝对值不超过约 1.04 dB、Reflections 约 1.22 dB；不等于完整材料或听感还原。
- build/bigsky-mod-engine-check.json：实际 C++ 与固定离线候选模型在十个任务上的最大逐样本误差约 8.24e-6，Mod 0 完全一致；全部输出有限，受监测回调 new 为 0。这验证实现一致性，不是与原插件逐样本一致。
- build/bigsky-mod-zero-parity.json：十二类型 Mod 0 的 32 秒输出对本轮改动前逐样本完全一致，受监测 new 为 0。
- build/bigsky-mod-continuous-final/：Cloud、Reflections 连续 32 秒同时扫动 Decay/Tone/Secondary/Mod，跨越全部采样轴节点，输出有声且有限，受监测回调 new 为 0。相邻样本差包含输入变化，不作为独立爆音验收；本轮有并行检查，时间数值不用于性能比较。
- build/bigsky-calibrated-mod-bank-check.log：真实实验 Bank 的 145 份资产（含 Bank 与 144 矩阵）格式、完整网格、有限值、长度及 SHA-256 校验通过。
- build/bigsky-calibrated-mod-build.log / bigsky-calibrated-mod-link.log 为当前构建；bigsky-calibrated-mod-host.log 包含校准 Mod 0、独立直接路径不移动、非法曲线/速率拒绝；七项回归 bigsky-calibrated-mod-integration.log 为 7/7（31.18 秒），Python 格式检查 bigsky-calibrated-mod-python.log 为 42/42。

这些声音诊断没有消除其他十类型、动态音色、持久反馈、Swell 弱尾和类型快速切换的剩余工作。版本及 release 仍为 0.69；没有创建 BigSky 运行 pack.json，不要求此时用户验收。

## 0.70 试听验收候选

用户随后要求推进到其可验收的阶段。最新冻结包为 Pedal Pack/BigSky/pack.json（strymon-bigsky-ir，包版本 0.1.0），基于 calibrated-mod-experiment，保留十二类型与 144 矩阵，并复制至包内 ir/matrices；去除源码参数映射与构建目录诊断引用，原始采集记录继续留在 build。它是明确列出已知偏差的试听候选，不是原算法完整还原；本段取代前面历史阶段“没有运行 pack.json”的状态。

本轮仅改进运行稳定性：缓存锁缩短至查找/提交，不把文件和 FFT 工作锁在同一进程锁中；缓存与冷加载均响应取消，首个加载期间改选保持节点并提交最新类型；保存画布模式后重新打开编辑器的初始布局修正。未借助下列独立材料修改声音、单独匹配增益或掩盖差异。

build/bigsky-acceptance-listening/ 使用新生成的 36 秒不等立体声拨弦、和弦、短音和尾音空白；所有类型采用相同于原插件的通用默认值、全湿、专有默认参数，117 参数逐项与独立保留的默认快照核验一致。源延迟 32 样本移除，十二份实际 C++ 输出有限有声，受监测回调 new=0。A_Source / B_IR_Hybrid 每对只施加相同防削波增益，不分别匹配响度；加干声文件共 25 WAV。输入是合成素材，不称真实吉他录音。

Chorale 在这份新材料中仍约 +6.28 dB，总能量明显偏高；其余十一类型约 -0.78 至 +1.37 dB。此处能量诊断不能代替听感，Chorale 明确未通过音色还原；动态/Mod/弱尾和持续反馈的旧限制继续成立。下一步应结合用户 A/B 试听与其真实演奏材料处理，不能将候选发布当作声音问题消失。

证据：build/ctest-0.70.log 完整 21/21；build/ir-host-0.70.log 为精确/取消/六采样率/状态/命中检查；build/stability-0.70.log 为真实包十二类型、首次和活动快速切换、稳定身份、回调分配、重新打开画布检查；build/audio-contract-0.70.json 为上述独立声音诊断与全参数核验；build/vst3-load-0.70.log 为真实 VST3 0.70 实例加载。具体验收步骤见《0.70BigSky试听验收》。
