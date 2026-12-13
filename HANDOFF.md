# WT Duskboard（原 Pedal Lab）后续计划与 Agent 交接

更新日期为 2026-12-13。当前正式交付为 **WT Duskboard 0.85**，VST3 与 Standalone 在 [release/WT-Duskboard-0.85](release/WT-Duskboard-0.85)。版本与发布哈希验证后已按规则清理 0.84、保留 0.79。0.85 将项目对外品牌名由 `Pedal Lab` 正式更名为 **`WT Duskboard`**（开发者署名 **`WTdusk`**，保留既有插件 ID / XML 预设标签 / 全局 Library 配置目录以 100% 兼容旧工程），并将 `CMakeLists.txt` 中 4 项旧采样单块 `*_visual` CTest 切换为现役开源单块 `--panel` 回归。此前 0.84 接入原生单块固定延迟，合流按节点延迟对齐，宿主按采样率换算并上报。

### 数字类单块算法与开源协议核查整改（2026-12-13）

- 按用户要求对全部数字/混合/工具类单块完成源码、二进制、许可证与引用出处核查（插件版本仍为 `0.85`，`version.json` 未改；用户自研的 `Shoreveil Reverb Pack` 与 `Tidelight Delay` 保持不动）：
  - **从公开仓库下架风险单块（2 款，本地保留自用）**：因参考了非开源/仅限非商用的 Audiofab FV-1 `.spn` 文件或未明示协议的社区 `choir-saw.spn` 且仓库缺失 C++ 源码，已通过 `git rm -r --cached` 与 `.gitignore` 将 **`Orbit-87 Delay`**（`walrus-arp87-dsp`）与 **`Mashumaro Chan`**（`eqd-rainbow-machine-dsp`）及其开发/维护目录从 Git 公开仓库下架，本地 `Pedal Pack/` 目录保留供个人使用。同时将 `docs/maintenance/` 下残留的 12 个 `*.log` 文件从 Git 追踪移除并加入 `.gitignore` 屏蔽 `*.log`。
  - **补全宽松开源协议 `LICENSE` 与署名（4 款）**：
    - `Deepsea Reverb`（`0.1.3 → 0.1.4`）：补全 `LicenseRef-STK-4.3` 与 `MIT` 全文，并将 `pack.json` / `Description.txt` / `LICENSE` 中 Faust `dattorro_rev` 作者由 `Julius O. Smith III` 修正为 `Jakob Zerbian`；
    - `Singularity Reverb`（`0.1.2 → 0.1.3`）：补全 `MIT` 全文并清理 `LICENSE` 中残留的旧硬件照原型说明；
    - `Luna Reverb`（`0.1.4 → 0.1.5`）：补全 `MIT` 全文；
    - `NAM Loader`（`0.1.1 → 0.1.2`）：在 `LICENSE` 中补全 `NeuralAmpModelerCore`（Copyright (c) 2023 Steven Atkinson）的 `MIT` 全文。
  - 已刷新上述 4 款包的 `checksums.json`，通过 `pack_tool.py validate`、32 项 `test_pack_tool.py` 单测与 `PedalHostCheck --runtime "Pedal Pack"` 全库 40 包运行时回归，并同步更新 [开源发布清单.md](docs/开源发布清单.md)。

### GitHub 开源推送准备与本地不可推送包清理（2026-12-13）

- 按用户要求清理本地不可推送单块包：已从 `Pedal Pack/` 删除全部 11 个 NAM/IR 采样单块包及已移出清单的 `Roland Dimension D (Preview)`（共删除 12 个，`Pedal Pack/` 剩余 42 个包）。
- 补齐开源合规文件与防误推边界：
  - 更新 [.gitignore](.gitignore)，屏蔽所有红线目录（`本地参考图纸/`、`临时参考素材/`、`UI参考/`、`DSP_Pedal_Algorithms/`、`archives/`、`pack-development/circuit-references/sources/`、`JUCE-9.0.2/`、`.gemini/`）、`*.nam`、`/Pedal Pack/**/*.wav`，并暂时隔离原图授权待确认的 `Pedal Pack/Obcidian Driver/` 与 `Pedal Pack/Sirena Vibrato/`。
  - 新增根目录 [LICENSE](LICENSE)（AGPLv3，兼容 `JUCE-9.0.2` 开源条款），补齐 `Pedal Pack/Tidelight Delay/Description.txt`。
  - 重写根目录 [README.md](README.md) 至 `0.84` 基线并附上中英文总览免责声明；同步更新 [开源发布清单.md](docs/开源发布清单.md) 与 [开源单块外观返修清单.md](docs/开源单块外观返修清单.md)。
- **待跟进注意项**：删除 11 个采样单块包后，[CMakeLists.txt](CMakeLists.txt) 第 124–127 行的 4 项 `*_visual` CTest（`animals_visual` / `tcd_visual` / `boss_visual` / `pedal_visual`）仍指向已删除的采样单块目录，后续更新插件本体或开源 CI 前需将其切换至现有开源单块。

### 原厂 Chromatic Tuner 0.1.3 音高显示修复（2026-12-06）

- 0.1.2 在弱输入、左右声道反相时可复现持续显示 `--`。0.1.3 独立缓冲左右声道，跟随信号较强的一侧并加 3 dB 切换滞回，输入检测下限降到 −80 dBFS RMS。
- 项目 [Library](Pedal%20Pack/Chromatic%20Tuner) 与 [独立运行包](release/Packs/Chromatic-Tuner-0.1.3) 文件及 SHA-256 清单一致，宿主兼容 Pedal Lab 0.84。沿用 `pedallab-tuner-dsp` 与现有控制参数。
- 已通过 7 个采样率的 DLL 回归、32 项 Pack 单测、隔离运行包检查和 [宿主面板回归](build/tuner-0.1.3-host.log)。宿主验证了弱输入 E2、仅右声道 A2、反相 E2、静音输出和无输入时清除音高，实际面板显示 [E2 / 82.4 Hz](build/previews/tuner-0.1.3/e2.png)。用户音频接口和 DAW 待现场复测。

### 原厂原创降噪单块 `Pedal Lab Factory Noise Gate` 0.1.1 交付与验收（2026-12-06）

- 新建并按用户要求精简为极简单旋钮银色金属版 `Pedal Pack/Noise Gate`（稳定 ID `pedallab-noise-gate-dsp`，Pack `0.1.1`，分类 `Dynamics` / `Noise Gate` / `Tools`，插件版本仍为 `0.84`，`version.json` 未改），并同步导出独立运行包 [Noise-Gate-0.1.1](release/Packs/Noise-Gate-0.1.1)（已清理旧 `0.1.0`）。**用户已确认验收。**
- 实时 DSP（[NoiseGateDSP.cpp](pack-development/pedallab-noise-gate-dsp/NoiseGateDSP.cpp)）采用纯 C++17 从零实现 Native ABI v2 与零延迟导出（`pedal_native_latency_48k = 0`）：正面仅保留 1 颗 `Gate` 旋钮（`param1`，`-80..-10 dB`，最左直通），内部自动集成吉他频段立体声联动带通侧链（110 Hz HPF + 4.8 kHz LPF）、4.5 dB 真滞回 + 20 ms 保持、程序自适应双速释放（长音柔和、急停利落，最大 75 dB 衰减）与 5 ms 无爆音旁路。
- 外观（[build_panel.py](pack-development/pedallab-noise-gate-dsp/build_panel.py)）采用 `64 × 118 × 36 mm` 清冷喷砂银铝金属 `edge=cast` + `finish=bead` 压铸壳、深炭黑单色路径丝印、顶部居中红灯金属灯座 LED、居中大号深炭黑滚花 `GATE` 旋钮（配 11 格 270° 刻度线）、镀铬 3PDT 踩钉与底部 `NOISE GATE` 字标（严格遵守 2026-12-06 硬约束：无 `IN`/`OUT`、无 `Pedal Lab` 字样、无不搭暖色与冗余装饰）。
- 验证：通过 [check_dsp.py](pack-development/pedallab-noise-gate-dsp/check_dsp.py)（8–768 kHz 七采样率、1–2048 变块长、原地处理、NaN/Inf 恢复、门限衰减/透明开门/最左直通/旁路，48 kHz/128 帧立体声平均 `11.52 µs`，占预算 `0.43%`）、`pack_tool.py validate`、32 项 `test_pack_tool.py` 单测、`PedalHostCheck --panel`（20/50/100/200% 四档命中）、隔离 `--runtime` 运行回归及 `--library "Pedal Pack"` 全库 54 包回归。Library 与运行包 9 个文件逐字节一致，DLL SHA-256 为 `c99bf467b8a32e4f2e1447b5613e5db93fb5754a851c95a5b6c695a1673d7467`。[1× 木质板预览](build/previews/noise-gate/board-1x.png) · [2× 木质板预览](build/previews/noise-gate/board-2x.png) · [开源发布清单](docs/开源发布清单.md)

### 开源单块外观规范补齐与 25 款全量返修验收完成（2026-12-06）

- 用户已明确三项单块面板外观硬约束（认可标杆为 `Snow Pile OD` 和 `Big Snow Pile OD`）：（1）**禁止正面标 `IN` / `OUT` / `INPUT` / `OUTPUT` 接口文字或箭头**（真实单块右进左出与软件左进右出矛盾，干脆不标）；（2）**清除旧规范污染的不搭棕/橙/黄用色及中部莫名横线、斜纹、旋钮连线、踩钉弧线等冗余装饰**；（3）**禁止在面板外观印 `Pedal Lab` / `PEDAL LAB FACTORY`**（署名只留元数据与说明文件）。
- 已更新 [单块视觉制作流程.md](docs/单块视觉制作流程.md)（第 7.5、7.8、7.9、8.2 节）、[AGENTS.md](AGENTS.md)、[开源发布清单.md](docs/开源发布清单.md) 与 [开源单块外观返修清单.md](docs/开源单块外观返修清单.md)。
- **全部 25 款待返修建模单块已全部完成返修并获用户签收（25/25，插件版本仍为 `0.84`，`version.json` 未改）**：
  - `BBD-60 Chorus 0.1.2`（去除旧 `JUNO-60` 面板并启用深蓝灰双专色阶梯波/LFO 面板）；
  - **IRIS 彩虹系列 5 款**（`IRIS Lemon OD 0.1.2`、`IRIS Blue OD 0.1.3`、`IRIS Gold OD 0.1.3`、`IRIS Orange DS 0.1.3`、`IRIS Green TR 0.1.2`，重整和谐配色并移除全部接口/横线/连线/底标）；
  - **日系系列 7 款**（`SUKI CHAN 0.1.4` 冰蓝、`HIKARI CHAN 0.1.4` 温暖橙色、`MORI DRIVE 0.1.4`、`CHU-CHU 0.1.3`、`MOFU MOFU Fuzz 0.1.5`、`Kowai Chan Fuzz 0.1.8` 深紫粉红 Q 版幽灵、`Mashumaro Chan 0.1.4`，全部移除日语胶囊、接口、横线与底标）；
  - **其余 12 款**（`BB-1 Drive 0.1.3`、`Sirena Vibrato 0.1.3`、`Blue Phone 0.1.5` EQD 双色构图、`Tape Clean Boost 0.1.4` 黑白配色、`Luna Reverb 0.1.4`、`Obcidian Driver 0.1.6` 喷砂磨砂+无衬线字体+3 旋钮/`HP`/`LP` 标、`Orbit-87 Delay 0.1.3`、`Deepsea Reverb 0.1.3`、`Chiron Overdrive 0.1.4` 骏马原创徽章、`Titan's Scream 0.1.5`、`Ares Boost 0.1.7` 科林斯战盔+交叉箭矢原创徽章、`Nepho Reverb 0.1.4`）。
  - 全部 25 款建模单块及 3 款原厂工具单块（`Chromatic Tuner 0.1.2` 纯标准大屏调音表、`IR Loader 0.1.1`、`NAM Loader 0.1.1`）均已同步更新 `Pedal Pack/` 与 `release/Packs/`（逐文件 SHA-256 一致），通过 `pack_tool.py validate`、32 项 `test_pack_tool.py` 单测与 `PedalHostCheck --library "Pedal Pack"` 全库回归。`Chiron Overdrive` 与 `Ares Boost` 因替换为原创矢量徽章，已在 [开源发布清单.md](docs/开源发布清单.md) 勾选放行（可安全公开建模单块增至 29 款）；返修清单 28/28 全部清零。

**MOFU MOFU Fuzz 0.1.3** 已更新项目 Library，并独立打包 [运行包](release/Packs/MOFU-MOFU-Fuzz-0.1.3)。四级稀疏实时求解器通过新一轮独立 SPICE 留出，单音波形最差 0.122%，48 kHz/128 帧立体声中位 0.959 ms、旁路 1.3 µs。湿声和单块旁路共享 28 样本延迟，0.84 可自动补偿。详见 [校准与验证记录](docs/maintenance/MOFU-MOFU-Fuzz-0.1.3/README.md)。

此前 0.83 完成了 [后续优化与机架扩展计划](docs/后续优化与机架扩展计划.md) 中的**阶段 A（插件本体）全部内容**：（1）**增量编译提速**：在 [CMakeLists.txt](CMakeLists.txt) 启用 MSVC `/MP` 多核编译，并为 `pedal_engine`、[PedalLab](Source/PedalLabPch.h) 与 `PedalHostCheck` 引入 C++ 预编译头（跳过 JUCE 模块 `.cpp` 自身）；（2）**线性推子（Fader）控件**：`visual.hardware[].style` 新增 `"fader_v"` 与 `"fader_h"`（支持 `knob`/`post_level_db` 与可选 `fader_size: [w, h]`），[PedalHardwareRenderer](Source/PedalHardwareRenderer.cpp) 新增 `drawLinearFader` 俯视推子绘制器，支持拖拽、普通滚轮、`Shift` 精调、双击复位与 4 档缩放命中；（3）**瞬时（Momentary）踩钉/按键模式**：`visual.hardware` 开关新增 `momentary: true`（仅限 2 档 `footswitch`/`footswitch_brass`/`button`/`toggle`/`slide`），`mouseDown` 置位、`mouseUp` 复位并发送完整 `beginGesture`/`endGesture` 自动化手势（同时覆盖 `PedalParameterComboBox`、`PedalParameterToggleButton` 及画布 `QuickPedal`）；（4）**原生 ABI v2（宿主速度同步 + 只读动态面板显示）**：[PedalNativeAbi.h](Source/PedalNativeAbi.h) 定义 `PEDAL_NATIVE_ABI_V2`、`PedalHostContext`（`bpm`/`time_sig_num`/`time_sig_den`/`is_playing`/`is_recording`/`ppq_position`/`bar_start_ppq`，独立版默认 `120.0 BPM`）与 `PedalDisplayState`（`PEDAL_DISPLAY_TUNER` / `PEDAL_DISPLAY_METER` / `PEDAL_DISPLAY_TEXT`），[NativePedal](Source/NativePedal.cpp) 优先协商 v2 并 100% 兼容旧 v1 模块；[PluginProcessor](Source/PluginProcessor.cpp) 通过 SeqLock 无锁缓存安全向 UI 传递显示状态，[PedalStompboxUI](Source/PedalStompboxUI.cpp) 新增 `NativeDisplayWidget` 30 Hz 刷新驱动面板 `display_slot`；（5）**画布 `QuickPedal` 滚动适配**：[RoutingCanvas.cpp](Source/RoutingCanvas.cpp) 为 `QuickPedal` 引入轻量垂直 `Viewport` 滚动条（<=12 控件无滚动条，16–32 控件可完整访问且不破坏多选拖拽/缩放）；（6）同步更新 [单块Pack制作规范v1.md](docs/单块Pack制作规范v1.md) 与 [单块视觉制作流程.md](docs/单块视觉制作流程.md) 及 [test_pack_tool.py](tools/test_pack_tool.py)。已通过全部 22 项 CTest（100% 通过，[ctest-0.83.log](build/ctest-0.83.log)）、`PedalHostCheck --library "Pedal Pack"` 全库回归及 `release_manager.py publish` 校验。

### BBD-60 Chorus 0.1.1 开源去标迁移（2026-12-04）

- 原 `Pedal Pack/Roland Juno-60 Chorus (Preview)` 迁至 `Pedal Pack/BBD-60 Chorus`，`pack_version` `0.1.0 → 0.1.1`，`name` 更新为 `BBD-60 Chorus`，`manufacturer` 更新为 `Pedal Lab Factory`（保留稳定 ID `roland-juno60-chorus-circuit`、既有原创矢量面板及 `RolandChorus.dll`）。
- 已补齐 `Description.txt` 开源免责声明、刷新 `checksums.json` 并导出 [独立运行包](release/Packs/BBD-60-Chorus-0.1.1)。通过 `pack_tool.py validate`、32 项 Pack 单测、`PedalHostCheck --panel`（20/50/100/200% 命中）及全库 `--library` 回归（已一并修复 `Pedal Pack/Deepsea Reverb` 7 个文件的目录继承 ACL 权限，未改动文件内容）。已勾选 [开源发布清单.md](docs/开源发布清单.md)，并将 `Spatial-320 Chorus`（`Roland Dimension D (Preview)`）按用户要求移出开源发布清单。

### Airflow OD 0.1.1 外观更新（2026-12-04）

- 用户已验收 v2。原 `Pedal Pack/EarthQuaker Devices Plumes (Preview)` 已迁至 `Pedal Pack/Airflow OD`，并导出独立运行包。旧包移出 Library，回滚副本保存在预览目录，路径见安装日志。新版采用橄榄松绿粉体壳、琥珀金与苔藓绿双专色气流路径丝印及居中的 MODE 拨杆。
- 保留 `eqd-plumes-circuit`、4 项原生控件及 `PlumesDSP.dll`。DLL SHA-256 为 `248975877cb67562beed71ce5ad823f7feaa7f964940e4c9494250474c733734`。离线 ngspice 校准仍处于预览阶段，插件版本为 `0.84`。
- 安装和导出、Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行及全库 53 包回归均退出 0。Library 与运行包的 9 个文件逐字节一致。Library、独立运行包、制作与预览目录均继承 ACL，当前本地用户账号 可读取全部文件。开源发布清单已勾选。[制作记录](pack-development/airflow-od/README.md) · [独立运行包](release/Packs/Airflow-OD-0.1.1) · [前后对比](build/previews/airflow-od/before-after.png) · [局部放大](build/previews/airflow-od/details.png) · [2× 木质板预览](build/previews/airflow-od/board-2x.png) · [SHA-256](build/previews/airflow-od/sha256.txt)

### Big Snow Pile OD 0.1.4 外观与 11 控建模更新（2026-12-03）

- 原 `Pedal Pack/EarthQuaker Devices Palisades Preview` 已迁至 `Pedal Pack/Big Snow Pile OD`（0.1.3 → 0.1.4，`eqd-palisades-circuit`），并导出独立运行包。用户已验收冰川霜白压铸粉体壳、深藏青冬夜与冰蓝全景雪山双专色面板、对称 11 控布局、三枚镀铬踩钉与三枚 LED。
- 新 `PalisadesDSP.dll` 保留原 8 控顺序，追加 Boost Level、Normal / Bright、Buffer。离线 ngspice 47 独立 HOLD 的 18 组通过（108 个 AC 对照和 18 个瞬态，最差 0.305 dB / 7.78° / 瞬态 nRMS 5.92%）。LED 与部分晶体管参数仍使用估算，待真机测量。DLL SHA-256 为 `b9f1764fe7ad8728fcc61e9f36834493bd2dedb4296c532549e39f00cbb202ca`，插件版本为 `0.84`。
- Library、独立运行包、制作和预览目录均继承 ACL，当前本地用户账号 可读取全部文件。Library 与运行包的 9 个文件逐字节一致，旧包已移出 Library 并保留回滚副本。安装、Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行和全库 53 包回归均退出 0。开源发布清单已勾选。[制作记录](pack-development/big-snow-pile-od/README.md) · [独立运行包](release/Packs/Big-Snow-Pile-OD-0.1.4) · [前后对比](build/previews/big-snow-pile-od/before-after.png) · [同系列对比](build/previews/big-snow-pile-od/family-lineup.png) · [局部放大](build/previews/big-snow-pile-od/details.png) · [木质板预览](build/previews/big-snow-pile-od/library-check/eqd-palisades-circuit.png) · [SHA-256](build/previews/big-snow-pile-od/sha256.txt)

### Snow Pile OD 0.1.1 外观更新（2026-12-02）

- 原 `Pedal Pack/EarthQuaker Devices Dunes (Preview)` 已迁至 `Pedal Pack/Snow Pile OD`，并导出独立运行包。用户已验收 Winter Sky Upper v2 的冰川霜白粉体壳、深藏青冬夜天幕与冰蓝雪堆双专色路径丝印、银白滚花旋钮和居中冰青 LED。
- 保留 `eqd-dunes-circuit`、全部 6 项原生控件及原 `DunesDSP.dll`。DLL SHA-256 为 `12c8ad083d4a9bfc5c73aafcda4cd3e575dc236fc7a7f62e4f96fe63aff62dad`，插件版本为 `0.84`，校准状态为部分离线 ngspice 预览。
- Library、独立运行包、制作和预览目录均继承 ACL，当前本地用户账号 可读取全部文件。Library 与运行包的 9 个文件逐字节一致，v1 两处归档的 15 个文件通过安装前后哈希核对。安装、Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行和全库 53 包回归均退出 0。开源发布清单已勾选。[制作记录](pack-development/snow-pile-od/README.md) · [独立运行包](release/Packs/Snow-Pile-OD-0.1.1) · [三版木板对比](build/previews/snow-pile-od/v1-vs-v2.png) · [局部放大](build/previews/snow-pile-od/details.png) · [木质板预览](build/previews/snow-pile-od/library-check/eqd-dunes-circuit.png) · [SHA-256](build/previews/snow-pile-od/sha256.txt)

### Singularity Reverb 0.1.2 外观更新（2026-12-02）

- 原 `Pedal Pack/Eventide Blackhole [DSP Model]` 已迁至 `Pedal Pack/Singularity Reverb`，并导出独立运行包。用户已验收深渊曜黑粉体压铸壳、星光冰青与视界钴紫蓝双专色引力透镜路径丝印、双灯圈和双脚钉布局。
- 保留 `eventide-blackhole-dsp`、全部 8 项原生控件及原 `BlackholeDSP.dll`。DLL SHA-256 为 `feb0db63cb2de90c7ad707be3378da46728e966f32d443be41859401203f499d`，插件版本仍为 `0.84`。
- Library、独立运行包、制作和预览目录均继承 ACL，当前本地用户账号 可读取全部文件。独立运行包与 Library 的 9 个文件逐字节一致。Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行及全库 53 包回归均通过。开源发布清单已勾选。[制作记录](pack-development/singularity-reverb/README.md) · [独立运行包](release/Packs/Singularity-Reverb-0.1.2) · [前后对比](build/previews/singularity-reverb/before-after.png) · [局部放大](build/previews/singularity-reverb/details.png) · [木质板预览](build/previews/singularity-reverb/library-check/eventide-blackhole-dsp.png) · [SHA-256](build/previews/singularity-reverb/sha256.txt)

### Orbit-87 Delay 0.1.2 外观更新（2026-12-02）

- 原 `Pedal Pack/Walrus Audio ARP-87 [DSP Model]` 已迁至 `Pedal Pack/Orbit-87 Delay`，并导出独立运行包。用户已验收石墨灰粉体壳、银白与青蓝双专色轨道丝印、节奏音符及双灯圈和双脚钉布局。
- 保留 `walrus-arp87-dsp`、全部 8 项原生控件及原 `Arp87DSP.dll`。DLL SHA-256 为 `9d18e0a2a782b5844c7b3ceae0f7a93f1441df046e21c9a7c98104aef28be284`，插件版本仍为 `0.84`。
- Library ACL 继承正常，独立运行包与 Library 的 9 个文件逐字节一致。Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行和全库 53 包回归均通过。开源发布清单已勾选。[制作记录](pack-development/orbit-87-delay/README.md) · [独立运行包](release/Packs/Orbit-87-Delay-0.1.2) · [木质板预览](build/previews/orbit-87-delay/library-check/walrus-arp87-dsp.png) · [SHA-256](build/previews/orbit-87-delay/sha256.txt)

### Corridor Compressor 0.1.2 外观更新（2026-12-02）

- 原 `Pedal Pack/EarthQuaker Devices The Warden (Circuit Model)` 已迁至 `Pedal Pack/Corridor Compressor`，并导出独立运行包。用户已验收天蓝粉体壳、双专色透视拱廊、冷色镍钢灯圈和底部双行字标。
- 保留 `eqd-the-warden-circuit`、全部 6 项原生控件及原 `WardenDSP.dll`。DLL SHA-256 为 `0f06848ac5e2705b09bfb968c9a9d05ada190b30abc9d848f50f1197c6f8ec5a`，插件版本仍为 `0.84`。
- Library ACL 继承正常，独立运行包与 Library 的 9 个文件逐字节一致。Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行和全库 53 包回归均通过。开源发布清单已勾选。[制作记录](pack-development/corridor-compressor/README.md) · [独立运行包](release/Packs/Corridor-Compressor-0.1.2) · [木质板预览](build/previews/corridor-compressor/library-check/eqd-the-warden-circuit.png) · [SHA-256](build/previews/corridor-compressor/sha256.txt)

### Druid Delay 0.1.1 外观更新（2026-12-02）

- 原 `Pedal Pack/Walrus Audio Fable [DSP Model]` 已迁至 `Pedal Pack/Druid Delay`，并导出独立运行包。外观评审通过。原创三专色印象派林地使用 682 笔呈现鹿角树、左上受光树冠与 LED 附近收窄的水面倒影，保留清晰的两排旋钮、Program I–V 与底部字标。
- 保留 `walrus-fable-dsp`、8 项 `native` 控件及原 `FableDSP.dll`。DLL SHA-256 为 `097a61a5014305de790277802d7b3d2667ce8513bdafc2e1e1aebb3853ad66c2`，插件版本为 `0.84`。
- Pack 校验、32 项单测、20/50/100/200% 面板命中、隔离运行与全库回归全部通过。Library 与运行包的 8 个文件逐字节一致。**用户已验收**，开源发布清单已同步勾选。[制作记录](pack-development/druid-delay/README.md) · [独立运行包](release/Packs/Druid-Delay-0.1.1) · [木质板预览](build/previews/druid-delay/library-check/walrus-fable-dsp.png) · [SHA-256](build/previews/druid-delay/sha256.txt) · [开源发布清单](docs/开源发布清单.md)

### Nepho Reverb 0.1.3 外观更新（2026-12-02）

- 字标版已安装至 `Pedal Pack/Nepho Reverb` 并重新导出 `release/Packs/Nepho-Reverb-0.1.3`。保留原 0.1.2 归档的 `172 × 121 × 45 mm` 闪粉压铸外壳、云层、6 颗旋钮布局、绿色 LED 与踩钉。`visual.json` 逐字节一致，SVG 仅替换 `strymon. / BigSky` 两处路径为 `REVERB / Nepho`。面板无侧插孔和 IN/OUT 文字。
- 稳定 ID `strymon-bigsky-dsp`、6 项原生控件的完整 `native` JSON 与 `BigSkyDSP.dll` 均保留。DLL SHA-256 为 `2028a2925ef33a135507b19b6fe189a2babf3dc3850ffd26a6c102359eeb5402`，插件版本仍为 `0.84`。
- 通过 Pack 校验、32 项单测、面板 20/50/100/200% 命中测试、隔离运行与全库回归。独立运行包与 Library 的 8 个文件 SHA-256 逐项一致。**用户已验收**，开源发布清单已同步勾选。[制作记录](pack-development/nepho-reverb/README.md) · [前后对比](build/previews/nepho-reverb/before-after.png) · [局部放大](build/previews/nepho-reverb/details.png) · [本地运行包](release/Packs/Nepho-Reverb-0.1.3) · [木质板预览](build/previews/nepho-reverb/library-check/strymon-bigsky-dsp.png) · [开源发布清单](docs/开源发布清单.md)

- Windows ACL 已恢复为父目录继承，覆盖 Library、运行包与预览目录。`--install` 先在 Library 内复制候选包，再同目录改名。预览包复制到目标目录以继承权限。已用当前本地用户账号 在沙箱外核对 ACL 并通过 32 项单测。

### Deepsea Reverb 0.1.2 外观更新（2026-12-02）

- 原 `Pedal Pack/Walrus Audio Fathom [DSP Model]` 迁至 `Pedal Pack/Deepsea Reverb`，Pack `0.1.1 → 0.1.2`，厂商署名 Pedal Lab Factory。稳定 ID `walrus-fathom-dsp` 与全部 7 项原生控件定义保持一致，`FathomDSP.dll` 逐字节不变（SHA-256 `34601e6898e0b1347084a72c356315d2405ed0e3bf35279891d454581f47ce93`）。
- 采用 `72 × 124 × 38 mm` 深海青蓝 `edge=cast` 粉体压铸壳（`#0e5d77 → #084459`，`seed=7885`）及原 Fathom 浅海沫白（`#cde2dc`）与浅海青（`#4e9eb3`）双专色「深海测深与声呐屏」（Abyssal Bathymetry & Sonar Scope）路径丝印。面板保留留白，去除无关横线、点阵和踩钉弧线。硬件包括 5 颗深炭色白指针 `knurled` 滚花旋钮（`DECAY` / `DAMPEN` / `MIX` / `X` 与 `H/P/L/S` 四档 `PROGRAM`）、居中三档 `toggle3` 拨杆（`MOD` 的 `HI/MED/LO`）、镀镍侧插孔、双金属灯座 LED 与双镀铬 3PDT 踩钉（`BYPASS` / 瞬时 `SUSTAIN`）。
- 视觉制作规范第 7.5 节及第 7.9 节第 4 项明确禁止为凑专色加入与主题无关的暖色，以及照搬横线、点阵和弧线等装饰。[丝印规范](docs/单块视觉制作流程.md#75-印刷层按丝印生产的约束来设计) · [验收项](docs/单块视觉制作流程.md#79-验收与预览)
- 通过 `pack_tool.py validate`、32 项 Pack 单测、`PedalHostCheck --panel` 的 20/50/100/200% 命中测试、隔离 `--runtime` 回归、全库 `--library` 回归与 8 个文件的 SHA-256 校验。插件版本为 `0.84`。用户已验收，开源发布清单已同步勾选。[制作记录](pack-development/deepsea-reverb/README.md) · [前后对比](build/previews/deepsea-reverb/before-after.png) · [局部放大](build/previews/deepsea-reverb/details.png) · [木质板预览](build/previews/deepsea-reverb/library-check/walrus-fathom-dsp.png) · [本地运行包](release/Packs/Deepsea-Reverb-0.1.2) · [开源发布清单](docs/开源发布清单.md)

### Luna Reverb 0.1.3 外观更新（2026-12-02）

- 原 `Pedal Pack/Walrus Audio Slö [DSP Model]` 迁至 `Pedal Pack/Luna Reverb`，Pack `0.1.2 → 0.1.3`；Library 署名 Pedal Lab Factory，稳定 ID `walrus-slo-dsp`、全部 8 项宿主参数（含副层 `Mod Shape`）及 `SloDSP.dll`（SHA-256 `2c68b3d374ed1ce2f03fab5639a7c95b24e590375ccc3b086c615f31090ff3e0`）逐字节不变。采用 `72 × 124 × 38 mm` 极夜靛蓝 `edge=cast` 粉体压铸壳（`#1e223d → #15182e`）、冷月银白与暖星光金（带统一套印偏置）双专色「月相星盘」路径丝印、5 颗月银帽面凹槽旋钮、居中 `toggle3` 三档拨杆（`DARK`/`RISE`/`DREAM`）、镀镍侧插孔、双金属灯座 LED 与双镀铬 3PDT 踩钉（`BYPASS` / 瞬时 `SUSTAIN`）。
- [制作记录](pack-development/luna-reverb/README.md) · [前后对比](build/previews/luna-reverb/before-after.png) · [局部放大](build/previews/luna-reverb/details.png) · [木质板预览](build/previews/luna-reverb/library-check/walrus-slo-dsp.png) · [本地运行包](release/Packs/Luna-Reverb-0.1.3)。通过 `pack_tool.py validate`、32 项 Pack 单测、20/50/100/200% 面板命中、隔离 `--runtime` 运行回归、全库 `--library` 回归与 8 文件哈希核对；插件仍为 0.84。用户已确认验收，并已同步勾选 [开源发布清单.md](docs/开源发布清单.md)。

### Blue Phone 0.1.3 外观更新（2026-12-02）

- 原 `Pedal Pack/EarthQuaker Devices Dispatch Master (Circuit Model)` 迁至 `Pedal Pack/Blue Phone`，Pack `0.1.2 → 0.1.3`；Library 署名 Pedal Lab Factory，稳定 ID `eqd-dispatch-master-circuit`、四旋钮宿主契约及 `DispatchMasterDSP.dll`（SHA-256 `643c5de976a8fa219dd996de375c773ac3963ec281dde18009802eb0ec010f4e`）逐字节不变。采用 `68 × 120 × 36 mm` 天蓝色 `edge=cast` 粉体压铸壳（`#4aa3dc → #398cc4`）、统一纯净白色平涂路径丝印（文字、刻度、听筒、声波弧线与 10 孔拨号盘环绕居中金属灯座冰白 LED）、2×2 纯白帽面凹槽旋钮、镀镍侧插孔与镀铬 3PDT 踩钉。
- [制作记录](pack-development/blue-phone/README.md) · [前后对比](build/previews/blue-phone/before-after.png) · [局部放大](build/previews/blue-phone/details.png) · [木质板预览](build/previews/blue-phone/host-runtime/eqd-dispatch-master-circuit.png) · [本地运行包](release/Packs/Blue-Phone-0.1.3)。通过 `pack_tool.py validate`、32 项 Pack 单测、20/50/100/200% 面板命中、隔离 `--runtime` 运行回归、全库 `--library` 回归与 8 文件哈希核对；插件仍为 0.84。用户已确认定稿，并已同步勾选 [开源发布清单.md](docs/开源发布清单.md)。

### Tape Clean Boost 0.1.2 外观更新（2026-12-02）

- 原 `Pedal Pack/Xotic EP Booster [Circuit Model]` 迁至 `Pedal Pack/Tape Clean Boost`，Pack `0.1.1 → 0.1.2`；Library 署名 Pedal Lab Factory，稳定 ID `xotic-ep-booster-circuit` 不变。暖象牙 38 × 89 × 38 mm 俯视压铸壳、深青与氧化红双专色磁带卷盘丝印、单 Boost 旋钮、琥珀 LED 与镀铬踩钉。机内 Flat/Bass 不画在正面，保留宿主参数和工程状态。
- [制作记录](pack-development/tape-clean-boost/README.md) · [木质板预览](build/previews/tape-clean-boost/host/xotic-ep-booster-circuit.png) · [本地运行包](release/Packs/Tape-Clean-Boost-0.1.2)。面板四档缩放命中、32 项 Pack 单测、隔离宿主运行和隐蔽开关状态恢复、全库宿主回归（含移动路径恢复）、DSP 与交付哈希核对均通过。DSP、既有校准边界及插件 0.84 不变；用户已确认验收，已补齐 `Description.txt` 开源免责声明、刷新校验并勾选 [开源发布清单.md](docs/开源发布清单.md)。

### MOFU MOFU Fuzz 0.1.2 算法复核（2026-11-30）

- 当前 Library 的 `MuffDSP.dll` 与 0.1.1 SPICE 预览 ZIP 和 0.83 随附的旧外观版逐字节一致。SHA-256 为 `fa67f1e8f54c684624241c6c983d3514f5b22a74b65dde718c0c608a6709e22a`。Pack 校验通过，ABI v1 控件顺序为 `gain`、`tone`、`aux1`。原 SPICE 留出组全部达标，最差单音波形 nRMS 为 4.9966%，门槛为 5%。当前工作区缺少原 DSP 源码、网表及参考图纸，本次结论来自交付 DLL 实测、宿主源码与历史归档。
- 实时门槛未通过。使用 48 kHz、128 帧、双声道相同的双音输入（220 Hz / 713 Hz，合计峰值约 0.1），三旋钮居中，直接交错调用 DLL 的启用与旁路实例。各预热 40 块后，启用中位/P95 为 5.52/5.97 ms，旁路为 5.53/6.11 ms。每种状态各 200/200 块超过 2.67 ms 预算。旁路输出逐字节等于输入，耗时与启用相当。此结果为本机 DLL 处理耗时。
- 8× FIR 归档延迟为 42.25 个模型采样（约 0.88 ms）。0.83 的原生 ABI 未声明单块延迟，宿主仅上报重采样延迟，自由路由编译也未传入节点延迟。湿声与干支路并联时存在相位偏移与抵消风险。本轮只更新检查记录，Pack 和插件二进制均未改动。

### BB-1 Drive 外观更新与去标迁移（2026-12-01）

- 原 `Pedal Pack/Marshall Blues Breaker (Circuit Model)` 迁至 `Pedal Pack/BB-1 Drive`，Pack `0.1.1 → 0.1.2`，Library 显示为 Pedal Lab Factory **BB-1 Drive**。按用户选定的方案 B（Midnight Cobalt Tactical Instrument）采用 `72 × 120 × 36 mm` 深午夜蓝 `edge=cast` 粉体壳、2 上 1 下三角棱纹旋钮（`GAIN`/`VOLUME`/`TONE`）、冰白/信号橙双专色套印偏置路径丝印、暗枪灰灯座冰蓝 LED、镀镍侧插孔与镀铬 3PDT 踩钉。稳定 ID（`marshall-blues-breaker-circuit`）、宿主参数与 `BluesBreakerDSP.dll`（SHA-256 `b5f82fe8ba99c656ab1be8397d5c47a6200283ef6cf22f98da7222be3847a58d`）逐字节不变；插件正式版保持 `0.84`。
- 项目 Library 与[独立运行包](release/Packs/BB-1-Drive-0.1.2)已同步（8 文件逐字节一致）。通过 `pack_tool.py validate`、32 项 Pack 单测、`PedalHostCheck --panel` 四档命中、隔离 `--runtime` 运行回归及全库宿主回归，已同步勾选 [开源发布清单.md](docs/开源发布清单.md)。[三方案对比](build/previews/bb-1-drive-concepts/bb1-concepts-lineup.png) · [前后对比](build/previews/bb-1-drive/before-after.png) · [制作记录](pack-development/bb-1-drive/README.md)

### Titan’s Scream 外观更新（2026-12-01）

- TS808 电路模型 Pack `0.1.4` 为苔藓绿外观，配深松绿主线和浅橄榄绿远景。Library 显示为 Pedal Lab Factory **Titan’s Scream**，沿用稳定 ID、既有硬件布局、宿主参数及经 SPICE 校准的 DSP。插件正式版为 0.84。
- 项目 Library 和[独立运行包](release/Packs/Titans-Scream-0.1.4)已同步。四档面板命中、隔离宿主运行及控件状态恢复、ZIP 与 Library 哈希校验通过。用户已确认验收，已将目录迁至 `Pedal Pack/Titan's Scream`、补齐 `Description.txt` 开源免责声明、刷新校验并勾选 [开源发布清单.md](docs/开源发布清单.md)。[绿色俯视预览](build/previews/titans-scream-green/titans-scream.png) · [制作记录](pack-development/titans-scream/README.md) · [0.1.3 暖砂色版](release/Packs/Titans-Scream-0.1.3)

### Chiron Overdrive 外观更新（2026-12-01）

- Behringer Centaur Pack `0.1.1 → 0.1.2`，在 Library 显示为 Pedal Lab Factory **Chiron Overdrive**。采用经典 Klon Centaur 宽壳尺寸 `168 × 127 × 51 mm`，暖象牙粉体底漆、喀戎版画和铜棕回纹。沿用稳定 ID、宿主控件和经 SPICE 校准的 DSP。插件正式版本为 0.84。
- 项目 Library 与[独立运行包](release/Packs/Chiron-Overdrive-0.1.2)已同步。四档命中、32 项 Pack 工具单测、原生运行回归与 DSP 哈希对照通过。用户已验收，已将目录迁至 `Pedal Pack/Chiron Overdrive`、补齐 `Description.txt` 免责声明并刷新校验；参考图公开分发权尚未核验，开源推送前仍需确认。[制作记录](pack-development/chiron-overdrive/README.md) · [前后对比](build/previews/chiron-overdrive/comparison.png)

### Ares Boost 外观更新（2026-12-01）

- Arrows Pack `0.1.5` 采用中性白色 `edge=cast` 粉体壳，配原有深棕阿瑞斯版画与铜棕回纹。Library 显示为 Pedal Lab Factory **Ares Boost**，稳定 ID 为 `eqd-arrows`，沿用既有宿主参数及 SPICE 校准 DSP。插件正式版本为 0.84。
- 项目 Library 已同步。四档缩放命中、隔离原生运行与状态恢复、ZIP 和运行文件哈希验证通过。用户已验收，已将目录迁至 `Pedal Pack/Ares Boost`、补齐 `Description.txt` 免责声明并刷新校验；参考图公开分发权尚未核验，开源推送前仍需确认。[独立运行包](release/Packs/Ares-Boost-0.1.5) · [制作记录](pack-development/ares-boost/README.md) · [白底预览](build/previews/ares-boost-white/ares-boost.png)

### Sirena Vibrato 外观更新（2026-12-01）

- Julia Pack `0.1.1 → 0.1.2`，库内展示为 Pedal Lab Factory **Sirena Vibrato**。采用浅海青 `edge=cast` 粉体壳与深青/铜棕双色路径丝印。从用户参考图提取左上方有翼塞壬的五官、羽翼与衣褶。D–C–V 与 Wave 外移以避让人物，四旋钮、拨杆、旁路灯及踩钉继续使用公共绘制器。
- Library 目录已迁至 `Pedal Pack/Sirena Vibrato`，保留稳定 ID `walrus-julia`。DSP 与参数映射一致，插件版本为 0.84。独立包通过 Pack 校验、七项 SHA-256 校验、20/50/100/200% 面板命中、隔离运行回归及全库宿主回归。用户已验收，已补齐 `Description.txt` 免责声明并刷新校验；原图公开分发权尚未核验，开源推送前仍需确认。见[制作记录](pack-development/sirena-vibrato/README.md)、[对比预览](build/previews/sirena-vibrato/before-after.png)与[本地运行包](release/Packs/Sirena-Vibrato-0.1.2)。

### Obcidian Driver 外观更新（2026-12-01）

- 按用户提供的黑曜石木刻山体插画，将原 Fulltone OCD v2 电路参考 Pack 展示为 Pedal Lab Factory `Obcidian Driver`，Pack `0.1.1 → 0.1.4`。采用深石墨 `edge=cast` 壳；根据用户纠正，当前印刷层直接从原图提取黑曜石、碎石和远山，保留其形状与明暗，仅去除纸色并转为透明骨白丝印，不再用重绘图形替代。面板底部加入 Georgia 斜体衬线艺术字 `OBCIDIAN DRIVER`，路径化并配琥珀色细线装饰；缩略图已同步。
- 保留既有 Drive / Tone / Volume、HP/LP 实体拨杆、LED、踩钉、DSP 与宿主参数身份；插件仍为 0.84，`version.json` 未改，未发布插件。`pack_tool.py validate`、本地 package 导出和 `PedalHostCheck --panel` 通过，后者覆盖 20/50/100/200% 控件命中。
- 本地运行包：[Obcidian-Driver-0.1.4](release/Packs/Obcidian-Driver-0.1.4)（原导出 [obcidian-driver-0.1.4-final](build/exported-packs/obcidian-driver-0.1.4-final)）。用户已验收，已将目录迁至 `Pedal Pack/Obcidian Driver`、补齐 `Description.txt` 免责声明并刷新校验；用户提供底图公开分发权尚未核验，开源推送前仍需确认。

### 待办任务队列（阶段 B 进度更新，2026-11-29）

- 插件正式版本保持 `0.83`（`version.json` 未改动）：
  0. **日系丝印剪影可复用风格 & `SUKI CHAN` / `HIKARI CHAN` / `Kowai Chan Fuzz` / `Mashumaro Chan` / `CHU-CHU` / `MOFU MOFU Fuzz` / `MORI DRIVE` 开源去标迁移（已完成 7 款）**：新增通用本地矢量丝印剪影工具 [tools/screenprint_style.py](tools/screenprint_style.py)，将用户确认的两种画风封装为可复用设计风格与 CLI/API（**Style B `mode="2color"`**：2 专色网版剪影，实心发裙或线稿镂空 + 锐利线稿五官 + 第 2 专色点缀、肤色/受光面镂空透粉体底漆；**Style C `mode="3color"`**：3 专色平涂剪影，增加无渐变平涂第 3 专色版；内置 `PRESET_B1_PORCELAIN`/`C1`/`B2`/`C2` 预设），已完整写入 [单块视觉制作流程.md](docs/单块视觉制作流程.md) 第八节。（a）通过 [build_suki_chan_panel.py](pack-development/suki-chan/build_suki_chan_panel.py) 将 `Pedal Pack/Paul Cochrane Timmy V2` 迁移为 `Pedal Pack/SUKI CHAN`（`B1`，稳定 `id` `paul-cochrane-timmy-v2-circuit` 与 `TimmyDSP.dll` 字节不变，`pack_version` `0.1.1 → 0.1.2`）；（b）通过 [build_hikari_chan_panel.py](pack-development/hikari-chan/build_hikari_chan_panel.py) 将 `Pedal Pack/Vemuram Jan Ray` 迁移为 `Pedal Pack/HIKARI CHAN`（`B1`，稳定 `id` `vemuram-jan-ray-circuit` 与 `JanRayDSP.dll` 字节不变，`pack_version` `0.1.1 → 0.1.2`）；（c）通过 [build_kowai_chan_panel.py](pack-development/kowai-chan/build_kowai_chan_panel.py) 将 `Pedal Pack/EarthQuaker Devices Hizumitas [DSP Model]` 迁移为 `Pedal Pack/Kowai Chan Fuzz`（用户定稿 **Style B**，深紫色 `#36204b → #251536` 粉体壳 + 樱花粉线稿 `#f6b2cd` + 莓果绯红点缀 `#f04e79`，头发与脸部采用精致矢量线稿镂空透出深紫底漆，稳定 `id` `eqd-hizumitas-circuit` 与 `HizumitasDSP.dll` 字节不变，`pack_version` `0.1.5 → 0.1.6`）；（d）通过 [build_mashumaro_chan_panel.py](pack-development/mashumaro-chan/build_mashumaro_chan_panel.py) 将 `Pedal Pack/EarthQuaker Devices Rainbow Machine [DSP Model]` 迁移为 `Pedal Pack/Mashumaro Chan`（用户定稿 **Style C** 3 专色 Q 版棉花糖吉祥物，草莓奶昔粉 `#f7d6e3 → #ebbdd0` 粉体壳 + 深梅子紫 `#4a2342` 线稿 + 草莓玫红 `#e8458a` 点缀 + 棉花糖天青 `#58bed4` 平涂阴影与音符星芒，稳定 `id` `eqd-rainbow-machine-dsp` 与 `RainbowMachineDSP.dll` 字节不变，`pack_version` `0.1.1 → 0.1.2`）；（e）通过 [build_chu_chu_panel.py](pack-development/chu-chu/build_chu_chu_panel.py) 将 `Pedal Pack/ProCo RAT 2 [DSP Model]` 迁移为 `Pedal Pack/CHU-CHU`（用户定稿 **Style B** 2 专色 Q 版小老鼠吉祥物，暖奶油饼干 `#f2ead8 → #e4dac3` 粉体壳 + 深梅炭 `#34283e` 线稿 + 珊瑚粉 `#ea5878` 耳窝/腮红/闪电点缀，稳定 `id` `proco-rat2-circuit` 与 `RatDSP.dll` 字节不变，`pack_version` `0.1.0 → 0.1.1`）；（f）通过 [build_mofu_mofu_panel.py](pack-development/mofu-mofu-fuzz/build_mofu_mofu_panel.py) 将 `Pedal Pack/EHX Big Muff Pi (Circuit Model)` 迁移为 `Pedal Pack/MOFU MOFU Fuzz`（用户定稿 **Style B** 2 专色毛茸茸 Q 版小绵羊吉祥物，柔和薰衣草紫 `#dfd7f2 → #cfc4e8` 粉体壳 + 深靛紫 `#2f244c` 线稿 + 莓果珊瑚粉 `#eb5e82` 蝴蝶结/腮红/云朵音符点缀，稳定 `id` `ehx-big-muff-pi-circuit` 与 `MuffDSP.dll` 字节不变，`pack_version` `0.1.1 → 0.1.2`）；（g）通过 [build_mori_drive_panel.py](pack-development/mori-drive/build_mori_drive_panel.py) 将 `Pedal Pack/Nobels ODR-1 (Circuit)` 迁移为 `Pedal Pack/MORI DRIVE`（用户定稿 **Style C** 3 专色日系木刻林间徽章，深松林绿 `#264d36 → #1b3826` 粉体壳 + 暖桦木白 `#ebe0b4` 松林蕨叶 + 琥珀金 `#e5a336` 朝阳星芒 + 鼠尾草苔绿 `#5ea672` 层叠山坡，正面新增 `BASS CUT` 微型金属拨杆，稳定 `id` `nobels-odr1-circuit` 与 `OdrDSP.dll` 字节不变，`pack_version` `0.1.1 → 0.1.2`）。均已通过 `pack_tool.py validate`、`PedalHostCheck --panel` 四档命中与 `--library "Pedal Pack"` 全库 53 包回归，并同步勾选 [开源发布清单.md](docs/开源发布清单.md)。
  1. **IRIS 彩虹系列 5 款单块开源去标与制式外观迁移（已完成 5/5）**：新增统一制式生成器 [build_iris_panel.py](pack-development/iris-series/build_iris_panel.py)（`68 × 118 × 36 mm` `edge=cast` 压铸粉体壳、1 上 2 下棱镜三角密齿旋钮、对称镀镍侧插孔、双专色套印偏置路径丝印、6 叶片光圈金属灯座 LED、镀铬 3PDT 踩钉与 `PEDAL LAB FACTORY` 底标），完成 `IRIS Lemon OD`（`boss-sd1-circuit` `0.1.0 → 0.1.1`）、`IRIS Blue OD`（`boss-bd2-circuit` `0.1.1 → 0.1.2`）、`IRIS Gold OD`（`boss-od3-circuit` `0.1.1 → 0.1.2`）、`IRIS Orange DS`（`boss-ds1-circuit` `0.1.1 → 0.1.2`）与 `IRIS Green TR`（`boss-tr2-circuit` `0.1.0 → 0.1.1`）全部 5 款单块包目录更名、原创面板替换、免责声明/LICENSE 更新、缩略图重渲染与 `checksums.json` 刷新（稳定 `id` 与 DSP 二进制不变）。全家福预览位于 [iris-family-lineup.png](build/previews/iris-series/iris-family-lineup.png)，已同步勾选 [开源发布清单.md](docs/开源发布清单.md)。
  1. **原厂独立调音表单块 `Pedal Lab Factory Chromatic Tuner`（`pedallab-tuner-dsp` `0.1.0`，已完成）**：[TunerDSP.cpp](pack-development/pedallab-tuner-dsp/TunerDSP.cpp) 纯 C++17 从零实现 YIN 音高检测算法（参考 de Cheveigné & Kawahara JASA 2002，已在源码头、`LICENSE`、`pack.json`、`Description.txt` 完整署名），支持 8–768 kHz、零音频线程分配、`B0 (30.87 Hz) – E6 (1318.5 Hz)` 亚音分精度（`< 1.0 cent`）、`A4 REF`（`430–450 Hz`）与 `OUTPUT`（`Mute`/`Thru`）切换及 ABI v2 `PEDAL_DISPLAY_TUNER` 动态显示回传；通过 [check_dsp.py](pack-development/pedallab-tuner-dsp/check_dsp.py)、`pack_tool.py`、`PedalHostCheck --panel` 与全库 53 包回归。
  2. **既有双踩钉/多灯包回补升级（已完成 4/5 款）**：
     - `Walrus Audio ARP-87 [DSP Model]`（`0.1.0 → 0.1.1`）：`Tap`（`param2`）升级为真实 `footswitch` + `momentary: true` 瞬时踩钉，新增 `leds` 双灯（`enabled` 暖黄 + `param2` 暖白）；
     - `EarthQuaker Devices Rainbow Machine [DSP Model]`（`0.1.0 → 0.1.1`）：`Magic`（`param2`）升级为真实镀铬 `footswitch`，新增 `leds` 左右双灯（`enabled` 暖白 + `param2` 洋红）；
     - `Walrus Audio Slö [DSP Model]`（`0.1.1 → 0.1.2`）：`Sustain`（`param1`）升级为真实 `footswitch` + `momentary: true` 瞬时踩钉，新增 `leds` 左右双灯（`enabled` 暖白 + `param1` 冰蓝）；
     - `Eventide Blackhole [DSP Model]`（`0.1.0 → 0.1.1`）：`Freeze`（`sw1`）由 `rotary` 升级为真实镀铬 `footswitch`，新增 `leds` 左右双灯（`enabled` 红 + `sw1` 冰蓝；5-LED 预设梯柱待后续接入模型参数）；
     - `Walrus Audio Fable [DSP Model]`：当前工作区仅含预编译 `FableDSP.dll`（8 槽），待补充 `FableDSP.cpp` 源码重编扩展第 9 槽后接入真实 `Tap` 踩钉。
  3. 暂未排入本轮：MIDI 脚控与重度电路模型 CPU 优化。

### 0.82 交付摘要（2026-11-28，已由 0.83 替代）
- 0.82 面向多踩钉单块与未来 19 英寸机架（Rack）建模，全面放宽并将面板功能区数量与形态封装到 Pack 的 `pack.json`/`visual.json` 中，同时保持旧包、旧工程及 DAW 自动化索引 100% 向后兼容：（1）模型控制参数与原生 ABI v1 上限由 8 扩展至 **32**（`PEDAL_NATIVE_MAX_CONTROLS = 32`、`maxConditionControls = 32`、通用槽位 `param1`–`param32`，宿主将 `param9`–`param32` 追加注册在既有参数之后，不移动任何旧参数索引）；（2）踩钉/按键完全由 Pack 驱动：`visual.stomp` 支持 `null`（0 踩钉机架面板），`render.footswitch_style` 新增 `"button"`，`visual.hardware[].style` 新增 `"footswitch"`、`"footswitch_brass"`、`"button"`（支持任意 `>= 2` 档位点击切换，可在单块/机架面板放置任意数量独立踩钉与机架按键，总数受 32 槽上限）；（3）新增 `visual.leds` 数组（**0–64 颗**），支持每颗 LED 独立位置、颜色、尺寸及参数/档位绑定（`bind` + 可选 `choice`，支持多灯预设梯柱/模式灯/双踩钉状态灯），旧 `visual.led` 完全兼容；（4）放宽机架级几何边界与画布/板子布局：`dimensions_mm` 扩至 `1..1000 mm`、`hardware[].size` 扩至 `0.01..0.8`、`footswitch_size` 与 `stomp_diameter_mm/widthMm` 扩至 `0.02..0.5`、`display_slot` 最小宽高降至 `0.02`、`side_jacks` 支持每侧 `0..8` 孔数组，单块板 `layoutBoardContent()` 对 `aspectRatio > 1.5` 的宽机架自适应扩展至最高 `960 px`（常规单块布局完全不变）。同步更新 `tools/pack_tool.py` 与 `tools/test_pack_tool.py`（32/32 单测通过），通过全部 22 项 CTest（100% 通过）、`PedalHostCheck --library "Pedal Pack"` 全库 52 包回归及 `release_manager.py publish` 校验。

### 0.81 交付摘要（2026-11-28，已由 0.82 替代）
- 0.81 做了三项更新：（1）原厂单块与画布工具厂商统一更名为 **`Pedal Lab Factory`**（原 7 款 `WTdusk` 单块 `Contour EQ` / `Crestfall Compressor` / `Glasswake Flanger` / `Interval Phaser` / `Shoreveil Reverb` / `Stillspan Chorus` / `Tidelight Delay` 均已更新 `manufacturer`、递增 `pack_version` 并重算 `checksums.json`，保持原有稳定 `id`；画布工具 `Splitter`/`Mixer`/`Mono Sum` 同步改为 `Pedal Lab Factory`）；（2）插件本体新增通用 `"loader"` 引擎（`UserIRLoader` 零延迟分区卷积支持单/双/四声道 8–384 kHz `.wav` 自动重采样至 48 kHz + HPF/LPF/Mix/Phase/Level，`UserNAMLoader` 支持任意标准单声道 `.nam` 文件 + Input/Pre-Gate/可旁路 3 段 EQ/Output），支持单块面板嵌入式 OLED 屏（`visual.display_slot`）点击选文件、拖放加载、`< >` 同目录快速翻页与 `×` 清除，完整支持工程/预设持久化（`PedalNode.userFile`）与 Undo/Redo；（3）新增两款原厂单块 `Pedal Pack/IR Loader`（`pedallab-ir-loader` `0.1.0`）与 `Pedal Pack/NAM Loader`（`pedallab-nam-loader` `0.1.0`），均采用 `edge=cast` + `labels=artwork` 路径丝印与真实渲染缩略图。0.69 用户已验收，BigSky 0.70 的听感验收仍待反馈。2026-11-20 用户确认 0.71 的 Tidelight 在其 DAW 中验证成功。

### 仿真清单验收口径与进度（2026-11-28）

- 用户确认清单内电路模型统一以离线 SPICE 进行拟合和独立留出验收，取消 NAM 对照。补校准清单共 13 款，已全部完成 13 款（待补 0 款）。详见[待做单块清单](docs/待做单块清单.md)。

### EarthQuaker Devices Rainbow Machine [DSP Model] 0.1.0 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)（**8/8 款已全部完成**）与用户提供的 V2 实机外观图，新建独立原生单块包 `EarthQuaker Devices Rainbow Machine [DSP Model]`（稳定 ID `eqd-rainbow-machine-dsp`，Pack `0.1.0`，插件正式版本仍为 0.80，`version.json` 未改动）。
- 实时 DSP（[RainbowMachineDSP.cpp](pack-development/eqd-rainbow-machine-dsp/RainbowMachineDSP.cpp)）采用纯 C++17 从零实现（FV-1 风格延迟+移调反馈拓扑参考 SpinCAD Designer 社区参考 `choir-saw.spn`，已在源码头、`LICENSE`、`pack.json`、`Description.txt` 四处完整署名）：模拟直通单位干声 + `Primary`（`mix`）湿声电平、`Pitch`（`param1`，`-5 st` 下四度至 `+4 st` 上三度，12 点同度正交立体声合唱）、`Secondary`（`aux1`，12 点关闭，逆时针 `-1 oct` / 顺时针 `+1 oct`）、`Magic`（`gain`）+ `Magic Switch`（`param2`，开启主/副移调至 Tracking 延迟线的立体声交叉再生自激回路）、`Tone`（`tone`，2 阶低通 `450 Hz–16 kHz`）、`Tracking`（`aux2`，顺时针 `~18 ms` 至逆时针 `~320 ms`）与旁路尾音，支持 8–768 kHz、零音频线程分配。正面依据实机照以 `cast` + `powder` + `fluted` 还原 `93 × 118 × 38 mm` 亮洋红粉壳体、白色圆角上半面板、双粉环 3×2 白色棱纹旋钮、粉白同心彩虹、顶部 `▲/9V/▼`、左缘竖排 `EXP`、卷曲 `Rainbow Machine` / `EarthQuakerDevices` 路径丝印、左右黑灯座 LED、`Magic` 开关（暂复用 `toggle`）与 `Activate` 镀铬踩钉。
- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、NaN/Inf 恢复、Pitch `-4th/+3rd`、Secondary `-1/+1 oct`、Magic 开关再生与稳定性、Tracking 滞后跨度与旁路尾音）、`pack_tool.py` 校验与 31 项单测、`PedalHostCheck --panel`（4 档命中）、`--runtime` 隔离运行时及 `--library "Pedal Pack"` 全库 50 包回归；48 kHz 立体声 128 帧 Magic ON 最重负载单核中位 `37.90 µs`（P95 `41.31 µs`，占预算 `1.42%`）。独立 ZIP 位于 [EQD-Rainbow-Machine-DSP-0.1.0-Preview](release/Packs/EQD-Rainbow-Machine-DSP-0.1.0-Preview)（SHA-256 `11b4323c3975528854909092cd61b02db78e8b1c7ba7ebe961ab9fc0305cdcc8`），与 `Pedal Pack/EarthQuaker Devices Rainbow Machine [DSP Model]` 八文件逐字节一致。[校准与交付记录](docs/maintenance/EQD-Rainbow-Machine-DSP-0.1.0/README.md)

### Walrus Audio Fable [DSP Model] 0.1.0 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)（已完成 7/8 款，剩余 `EQD Rainbow Machine`）与用户提供的实机外观图，新建独立原生单块包 `Walrus Audio Fable [DSP Model]`（稳定 ID `walrus-fable-dsp`，Pack `0.1.0`，插件正式版本仍为 0.80，`version.json` 未改动）。
- 实时 DSP（[FableDSP.cpp](pack-development/walrus-fable-dsp/FableDSP.cpp)）采用纯 C++17 从零实现（双级串联延迟+颗粒架构参考 bkshepherd DaisySeedProjects `granulardelay_module.cpp`/`delayline_revoct.h` 与 Mutable Instruments `clouds`/`beads` MIT License，已在源码头、`LICENSE`、`pack.json`、`Description.txt` 四处完整署名）：完整实现五档程序（`I: Reverse` 反转延迟→反转颗粒 / `II: Octave Up` 正向延迟→+1八度颗粒 / `III: Octave Down` BBD 温暖模拟延迟→-1八度颗粒 / `IV: Multi-Tap` 双级多抽头颗粒云 Grain-Verb / `V: Random Pitch` 正向延迟→随机音高颗粒），搭配 `Feedback`（`gain`）、`Regen`（`aux1`）嵌套交叉反馈、`Mod`（`aux2`）正交立体声调制、`Mix`（`mix`）、`X`（`param1`，颗粒尺寸与 Program V 音高散射）、`Time`（`param2`，80–1150 ms）、`Tone`（`tone`，谐振低通 SVF）与旁路尾音，支持 8–768 kHz、零音频线程分配。正面依据实机照以 `cast` + `powder` + `fluted` 还原 `93 × 123 × 38 mm` 板岩灰蓝壳体、4×2 旋钮排布（`Program` 5 档离散 `rotary`，`296°–424°`，上方 `I`–`V` 支持点击切档）、左右黑灯座暖白/青蓝 LED、`bypass`/`tap` 镀铬踩钉与满月/树人精灵/星空胸腔/发光飞蛾/`FABLE` 丝印（兼容边界：8 颗旋钮已占满 ABI v1 8 槽位，`Tap` 踩钉暂作静态外观还原，待插件本体扩展 >8 参数与双镀铬踩钉后升级）。
- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、NaN/Inf 恢复、五档程序区分度与立体声宽度、+1/-1 八度移调、Tone 谐振低通扫频与旁路尾音）、`pack_tool.py` 校验与 31 项单测、`PedalHostCheck --panel`（4 档命中）、`--runtime` 隔离运行时及 `--library "Pedal Pack"` 全库 49 包回归；48 kHz 立体声 128 帧 Program IV Multi-Tap 最重负载单核中位 `51.30 µs`（P95 `56.50 µs`，占预算 `1.92%`）。独立 ZIP 位于 [Walrus-Audio-Fable-DSP-0.1.0-Preview](release/Packs/Walrus-Audio-Fable-DSP-0.1.0-Preview)（SHA-256 `0f00fc0214c040cd3d1e427d7b44328f14a1ec2596653f2a89806959ff22e4f7`），与 `Pedal Pack/Walrus Audio Fable [DSP Model]` 八文件逐字节一致。下一待建数字单块为 `EQD Rainbow Machine`。[校准与交付记录](docs/maintenance/Walrus-Audio-Fable-DSP-0.1.0/README.md)

### Walrus Audio ARP-87 [DSP Model] 0.1.0 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)（已完成 6/8 款，剩余 `Walrus Audio Fable` 与 `EQD Rainbow Machine`）与用户提供的实机外观图，新建独立原生单块包 `Walrus Audio ARP-87 [DSP Model]`（稳定 ID `walrus-arp87-dsp`，Pack `0.1.0`，插件正式版本仍为 0.80，`version.json` 未改动）。
- 实时 DSP（[Arp87DSP.cpp](pack-development/walrus-arp87-dsp/Arp87DSP.cpp)）采用纯 C++17 从零实现（延迟拓扑参考 Audiofab FV-1 SpinASM `Modulated_Eight_Tap_Delay.spn` 与 bkshepherd DaisySeedProjects `multi_delay_module.cpp` MIT License，已在源码头、`LICENSE`、`pack.json`、`Description.txt` 四处完整署名）：立体声调制四程序延迟（`Digital` 正交立体声合唱调制 / `Analog` BBD 双极点滚降+中频体量+压扩软饱和 / `Lo-Fi` 可变带宽带通+磁带软削波+双频 Wow/Flutter / `Slap` 紧凑短回声+双抽头脆度），搭配 4 档 `Ratio`（`1/4` / `Dotted 1/8` / `1/8` / `Triplet`）、模拟直通干声 + `Level`、`Dampen`、`Repeats`、可点击边沿测速 `Tap` 踩钉、宿主自动化 `Tempo`（`40–240 BPM`，不在正面虚构旋钮）与旁路尾音，支持 8–768 kHz、零音频线程分配。正面依据实机照以 `cast` + `powder` + `fluted` 还原深太空炭灰壳体、上排 3 旋钮 + 中排 `Ratio`/`Program` 双四档离散旋转开关（`230°–490°`，四角音符与 `D/A/L/S` 均支持点击切档）+ `X` + 左右黑灯座暖黄 LED + `bypass`/`tap` 开关与蚀刻巨型行星/小弯月/星空/科幻战舰/`ARP-87` 丝印（`Tap` 暂复用 `toggle` 样式，待插件本体后续支持独立第二镀铬踩钉后升级）。
- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、NaN/Inf 恢复、四程序区分度、4 档 Ratio 精确时序、Tap 边沿测速与旁路尾音）、`pack_tool.py` 校验与 31 项单测、`PedalHostCheck --panel`（4 档命中）、`--runtime` 隔离运行时及 `--library "Pedal Pack"` 全库 48 包回归；48 kHz 立体声 128 帧 Lo-Fi 最重负载单核中位 `36.05 µs`（P95 `38.60 µs`，占预算 `1.35%`）。独立 ZIP 位于 [Walrus-Audio-ARP-87-DSP-0.1.0-Preview](release/Packs/Walrus-Audio-ARP-87-DSP-0.1.0-Preview)（SHA-256 `d3b19cc767a9997f7caaf580a3e30a6270d277645710462471e601e3a3b08742`），与 `Pedal Pack/Walrus Audio ARP-87 [DSP Model]` 八文件逐字节一致。[校准与交付记录](docs/maintenance/Walrus-Audio-ARP-87-DSP-0.1.0/README.md)

### Walrus Audio Fathom [DSP Model] 0.1.1 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)（原清单 5 款全部完成；2026-11-28 新增 `Walrus Audio ARP-87`、`Walrus Audio Fable`、`EQD Rainbow Machine` 3 款待开发，共 8 款）与用户提供的实机外观图，新建独立原生单块包 `Walrus Audio Fathom [DSP Model]`（稳定 ID `walrus-fathom-dsp`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.80，`version.json` 未改动）。`0.1.1` 依据用户视觉反馈重绘潜水艇与探照灯丝印涂装：细化圆顶驾驶舱、观察窗、观察塔/潜望镜与双探照灯推进舱造型，改用三层发散光线与水中微粒表现探照灯光锥，并将硬折线礁石改为柔和曲线海底云纹与水流线。
- 实时 DSP（[FathomDSP.cpp](pack-development/walrus-fathom-dsp/FathomDSP.cpp)）采用纯 C++17 从零实现（拓扑参考 Jon Dattorro JAES 1997 与 Faust `reverbs.lib` `dattorro_rev`/`jpverb` MIT/STK-4.3 License，已在源码头、`LICENSE`、`pack.json`、`Description.txt` 四处完整署名）：立体声 8 字形调制混响 Tank，支持 `Hall`（`1.00×` + 可变 Pre-Delay）、`Plate`（`0.68×` 致密明亮 + 可变 Pre-Delay）、`Lo-Fi`（2 阶可变带宽带通 + 温暖饱和）与 `Sonar`（双窗口 Hann `-1 oct` & `+1 oct` 双八度移调反馈，`X` 混合高低八度比例）四档程序，搭配 `Mod` 三档调制（`Hi/Med/Lo`）、`Dampen`、`Mix`、`Sustain` 延音维持与旁路尾音，支持 8–768 kHz、零音频线程分配。正面依据实机照以 `cast` + `powder` + `fluted` 还原深海蓝绿壳体、4 旋钮 + `Program` 四档离散旋转开关（`230°–490°`，四角 `H/P/L/S` 可点击）+ 居中三档 `Mod` 拨杆（`HI/MED/LO`）+ `Sustain` 开关 + 暖黄灯与深海潜水艇/探照灯光锥/海底云纹/`FATHOM` 丝印。
- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、NaN/Inf 恢复、四程序区分度、Sonar 双八度分离度、Sustain 与旁路尾音）、`pack_tool.py` 校验与 31 项单测、`PedalHostCheck --panel`（4 档命中）、`--runtime` 隔离运行时及 `--library "Pedal Pack"` 全库 47 包回归；48 kHz 立体声 128 帧 Sonar 最重负载单核中位 `56.10 µs`（P95 `61.00 µs`，占预算 `2.10%`）。独立 ZIP 位于 [Walrus-Audio-Fathom-DSP-0.1.1-Preview](release/Packs/Walrus-Audio-Fathom-DSP-0.1.1-Preview)（SHA-256 `248afa4f8024e702b526d0266c96283cc550159e17f2ad3bd562fe7f7220d1e0`），与 `Pedal Pack/Walrus Audio Fathom [DSP Model]` 八文件逐字节一致。[校准与交付记录](docs/maintenance/Walrus-Audio-Fathom-DSP-0.1.0/README.md)

### Walrus Audio Slö [DSP Model] 0.1.1 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)与用户提供的实机外观图，新建独立原生单块包 `Walrus Audio Slö [DSP Model]`（稳定 ID `walrus-slo-dsp`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.80，`version.json` 未改动）。`0.1.1` 依据用户视觉反馈修正中央 `toggle3` 拨杆偏小且偏左的问题（补偿 `toggle3` 控件左 45% 绘制偏移，将金属拨杆直径放大至约 `9.7 mm` 并精确居中于 `33.0 mm` 中轴，与左右 `dark/rise/dream`、`sine/warp/sink` 丝印完全对称）。
- 实时 DSP（[SloDSP.cpp](pack-development/walrus-slo-dsp/SloDSP.cpp)）采用纯 C++17 从零实现（拓扑参考 Jon Dattorro JAES 1997 与 Faust `reverbs.lib` `jpverb` MIT License，已在源码头、`LICENSE`、`pack.json`、`Description.txt` 四处完整署名）：立体声 8 字形调制环境混响 Tank、三档纹理模式（`Dark` 双窗口 Hann `-1 oct` 反馈移调 / `Rise` 包络跟随自动渐入 / `Dream` `Sustain` 冻结锁存 + 立体声颤音）、三种调制波形（`Sine`/`Warp`/`Sink`，映射至副层 `param2` 宿主参数）、`Filter` 阻尼与亮度、`Mix` 等功率干湿混合及旁路尾音，支持 8–768 kHz、零音频线程分配。正面依据实机照以 `cast` + `powder` + `fluted` 还原深钴蓝壳体、5 旋钮（`Decay`/`Filter`/`Mix`/`X`/`Depth`）、中央三档拨杆（`Mode`）、`Sustain`（`param1`）、暖白灯（带黑灯座）、冰蓝月牙/双人剪影/星空/水面反射及 `SLÖ` 丝印。
- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、NaN/Inf 恢复、三模式区分度、Dark 下八度能量、Dream Latch 维持与旁路尾音）、`pack_tool.py` 校验与 31 项单测、`PedalHostCheck --panel`（4 档命中）、`--runtime` 隔离运行时及 `--library "Pedal Pack"` 全库 46 包回归；48 kHz 立体声 128 帧本机单核中位 `49.50 µs`（P95 `58.30 µs`，占预算 `1.86%`）。独立 ZIP 位于 [Walrus-Audio-Slo-DSP-0.1.1-Preview](release/Packs/Walrus-Audio-Slo-DSP-0.1.1-Preview)（SHA-256 `a744da73a452fa7185c665de3bbd807d6e1eaa3dafc220a68053939f9aaada58`），与 `Pedal Pack/Walrus Audio Slö [DSP Model]` 八文件逐字节一致。下一待建数字单块为 `Walrus Audio Fathom`。[校准与交付记录](docs/maintenance/Walrus-Audio-Slo-DSP-0.1.0/README.md)

### Eventide Blackhole [DSP Model] 0.1.0 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)与用户提供的实机外观图，新建独立原生单块包 `Eventide Blackhole [DSP Model]`（稳定 ID `eventide-blackhole-dsp`，Pack `0.1.0`，插件正式版本仍为 0.79）。
- 实时 DSP（[BlackholeDSP.cpp](pack-development/eventide-blackhole-dsp/BlackholeDSP.cpp)）基于 Faust `reverbs.lib` `greyhole`（MIT License，Julian Parker & Till Bovermann；已在源码头、`LICENSE`、`pack.json`、`Description.txt` 四处完整署名）以 C++17 独立实现：12 级正交旋转立体声扩散级联、正交 LFO 调制长反馈延迟线、双向 `Gravity`（正向致密衰减 / 逆向 12 抽头斜坡渐强）、`Lo`/`Hi` ±9 dB 架式均衡、`Freeze` 冻结延音与旁路尾音，支持 8–768 kHz、零音频线程分配。正面依据实机照以 `cast` + `bead` + `knurled` 还原 6 旋钮（`Mix`/`Gravity`/`Feedback`/`Size`/`Lo`/`Hi`）+ `ACTIVE`/`FREEZE`（`sw1`）+ 5-LED Preset 梯柱与黑洞丝印；副层 `Mod Depth`（`param2`）作为宿主自动化参数保留。
- 通过 `check_dsp.py`（8–768 kHz 七采样率、变块长 `1–2048`、原地处理、NaN/Inf 恢复、正/逆 Gravity 差异、Freeze 维持与旁路尾音）、`pack_tool.py` 校验、`PedalHostCheck --runtime` 及全库回归；48 kHz 立体声 128 帧本机单核中位 `43.60 µs`（P95 `46.91 µs`，占预算 `1.64%`）。独立 ZIP 位于 [Eventide-Blackhole-DSP-0.1.0-Preview](release/Packs/Eventide-Blackhole-DSP-0.1.0-Preview)（SHA-256 `52ef1f06831fe01b6fc0aa388af6772490296d0c2c8193f6d508c1ced402bb94`），与 `Pedal Pack/Eventide Blackhole [DSP Model]` 八文件逐字节一致。下一待建数字单块为 `Walrus Audio Slö`。[校准与交付记录](docs/maintenance/Eventide-Blackhole-DSP-0.1.0/README.md)

### Strymon BigSky [DSP Model] 0.1.1 独立物理/算法建模包（2026-11-28）

- 按[数字建模单块开发清单](docs/数字建模单块开发清单.md)与用户要求（单独新建物理建模单块包，保留原 `Pedal Pack/BigSky` `strymon-bigsky-ir` `0.1.4` 不动），新增独立原生单块包 `Strymon BigSky [DSP Model]`（稳定 ID `strymon-bigsky-dsp`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。`0.1.1` 依据用户视觉反馈在 [artwork.svg](pack-development/strymon-bigsky-dsp/artwork.svg) 补齐 `TYPE` 旋钮外圈全部 12 档混响丝印刻度与名称（`BLOOM`–`SWELL`），精确对齐 `225°–495°` 指针行程并通过渲染预览核验。
- 实时 DSP（[BigSkyDSP.cpp](pack-development/strymon-bigsky-dsp/BigSkyDSP.cpp)）采用纯 C++17 从零实现（无 GPL 源码混入）：基于 Jon Dattorro (JAES 1997) 8 字形立体声 Tank、4 级输入全通扩散、正交 LFO 调制、Strymon 干湿混合曲线，实现全部 12 档混响模式（`0: BLOOM`、`1: CLOUD`、`2: CHORALE` 3 段元音共振峰、`3: SHIMMER` 双窗口 `+12/+7 st` 颗粒移调反馈、`4: MAGNETO` 4 磁头立体声磁带延迟+抖晃、`5: NONLINEAR` 反转斜坡门限早反、`6: REFLECTIONS` 16 抽头早反、`7: ROOM`、`8: HALL`、`9: PLATE`、`10: SPRING` 6 级色散全通链、`11: SWELL` 自动包络渐入），支持 8–768 kHz、零音频线程分配与旁路尾音延续（Bypass Trails）。因 0.79 原生 ABI 限制 `mode` 为 4 档且 `ir_type` 仅限 IR 包，12 档 `Type` 暂映射至 `param1`（`0–11`，默认 `8` = `HALL`），其余 `Decay` / `Pre-Delay` / `Tone` / `Mod` / `Mix` 与原面板一致。
- 通过 `check_dsp.py`（8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入、12 模式可区分性与旁路尾音）、30 项 `pack_tool` 单测与校验及 `PedalHostCheck --runtime` 隔离运行时验证；48 kHz 立体声 128 帧本机单核中位 `35.60 µs`（P95 `39.70 µs`，占预算 `1.33%`）。独立 ZIP 位于 [Strymon-BigSky-DSP-0.1.0-Preview](release/Packs/Strymon-BigSky-DSP-0.1.0-Preview)（SHA-256 `62ad84985ad5eaca94314086723f2d74efde37c3e3e3dae901acb4d3b76c578e`），与 `Pedal Pack/Strymon BigSky [DSP Model]` 八文件逐字节一致。下一待建数字单块为 `Eventide Blackhole`。[校准与交付记录](docs/maintenance/Strymon-BigSky-DSP-0.1.0/README.md)

### Behringer Centaur Overdrive 0.1.1 SPICE 仿真校准（2026-11-28）

- 按 `docs/待做单块清单.md` 完成清单最后一款 `Behringer Centaur Overdrive`（稳定 ID `behringer-centaur-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `pack-development/circuit-references/sources/klon-centaur-refractor.pdf` 第 3–8 页在 ngspice 47 建立完整湿声网表 [centaur-spice.inc](pack-development/behringer-centaur-circuit/centaur-spice.inc)，完成 DC（`VA=9.0 V`、`VB=+16.8 V`、`VN=-8.8 V`、`VR=u1/u2=4.500 V`、`v_clip=0 V`、`out=0 V`）、AC、多频多电平瞬态、双音衰减和弦、半步长复核（`f0_diff=-0.0000462 dB`、`wave_nrms=0.00174%`）与 `1N34A`/`BAT41`/`1N914`/电荷泵轨压/供电/源负载灵敏度分析。
- 实时 DSP（[CentaurDSP.cpp](pack-development/behringer-centaur-circuit/CentaurDSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 群延迟 `72.25` samples）+ 输入缓冲 2×2 MNA + `Path A/C` 与 `Path B (GAIN B)` 预求逆 3×3 MNA + `IC1B` 有限带宽 `TL072` 无积分饱和 `DRAIL`（`±3.0 V`）1D 区间牛顿求解 + 反并联 `1N34A` 1D 区间牛顿-二分求解 + `IC2A` 电荷泵高压求和与 `IC2B` 有源 Treble 预求逆 3×3 MNA + 动态共享 `VR`（`C18=47 µF`）节点（保持纯物理标称参数 `1.0`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `15.611 dB/73.73° → 0.382 dB/5.458°`、瞬态基频 `9.618 → 0.174 dB`、有效谐波 `7.161 → 0.289 dB`、单音波形 nRMS `109.36% → 3.291%`、双音和弦 nRMS `92.24% → 0.942%`、48 kHz 混叠 `-21.30 → -47.95 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 三控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `1272.450 µs`（P95 `1546.325 µs`，占预算 `47.72%`）。独立 ZIP 位于 [Behringer-Centaur-Overdrive-Circuit-0.1.1-SPICE-Preview](release/Packs/Behringer-Centaur-Overdrive-Circuit-0.1.1-SPICE-Preview)（SHA-256 `9c020fff692f9de11bb2cb42b135b2cd9c38a368a41335bbcfb237ee28ac6ba8`），与 `Pedal Pack/Behringer Centaur Overdrive` 八文件逐字节一致。真机听感、二极管/电荷泵批次离散度与外观签收仍待验收。[校准记录](docs/maintenance/Behringer-Centaur-Overdrive-0.1.1/README.md)

### Vemuram Jan Ray 0.1.1 SPICE 仿真校准（2026-11-28）

- 按 `docs/待做单块清单.md` 完成 `Vemuram Jan Ray`（稳定 ID `vemuram-jan-ray-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `pack-development/circuit-references/sources/timmy-termina.pdf` 第 3–6 页 Jan Ray 对照 BOM（交叉核对 Music Circuits Jan Ray Build Doc V1.0）在 ngspice 47 建立完整湿声网表 [jan-ray-spice.inc](pack-development/vemuram-jan-ray-circuit/jan-ray-spice.inc)，完成 DC（`VA=8.659 V`、`VB=3.912 V`、`u1/u2=3.912 V`、`out=0 V`）、AC、多频多电平瞬态（覆盖 Gain/Bass/Treble/Volume/SAT 全行程）、双音衰减和弦、半步长复核（`f0_diff=+0.0000480 dB`、`wave_nrms=0.00408%`）与 `1N914`/`JRC4559D`/`R2=33k`/`C4=33n`/供电/源负载灵敏度分析。
- 实时 DSP（[JanRayDSP.cpp](pack-development/vemuram-jan-ray-circuit/JanRayDSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 群延迟 `72.25` samples）+ 输入级预求逆 2×2 MNA + `IC1A` 有限带宽 `LM1458N`、非对称软膝轨压、削波前 `SAT/Bass` 并联网络、对称四管 `1N914` 精确 1D 区间牛顿-二分求解与 Treble 负载耦合 + `IC1B` 闭式/软轨压与 `10 kΩ B` Volume 输出网络 + 动态共享 `VB`（`C9=47 µF`）节点（保持纯物理标称参数 `1.0`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `10.041 dB/334.82° → 0.335 dB/4.199°`、瞬态基频 `9.538 → 0.0033 dB`、有效谐波 `11.460 → 0.126 dB`、单音波形 nRMS `94.62% → 0.927%`、双音和弦 nRMS `68.62% → 0.033%`、48 kHz 混叠 `-26.65 → -58.35 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 五控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `918.450 µs`（P95 `1191.095 µs`，占预算 `34.44%`）。独立 ZIP 位于 [Vemuram-Jan-Ray-Circuit-0.1.1-SPICE-Preview](release/Packs/Vemuram-Jan-Ray-Circuit-0.1.1-SPICE-Preview)（SHA-256 `39fecaac953e2da1be52d530beac295255d21c7db64f7761c966892d1f8113ce`），与 `Pedal Pack/Vemuram Jan Ray` 八文件逐字节一致。真机听感、不同批次 `R2/C4` 变体离散度与外观签收仍待验收。下一待补项为 Behringer Centaur Overdrive。[校准记录](docs/maintenance/Vemuram-Jan-Ray-0.1.1/README.md)

### Paul Cochrane Timmy V2 0.1.1 SPICE 仿真校准（2026-11-28）

- 按 `docs/待做单块清单.md` 完成 `Paul Cochrane Timmy V2`（稳定 ID `paul-cochrane-timmy-v2-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `pack-development/circuit-references/sources/timmy-termina.pdf` 第 3–6 页（原版 Timmy V2 元件值，省略 Bass Trim，保持 V2 顺时针削减 Bass/Treble 方向）在 ngspice 47 建立完整湿声网表 [timmy-spice.inc](pack-development/paul-cochrane-timmy-v2-circuit/timmy-spice.inc)，完成 DC（`VA=8.630 V`、`VB=4.742 V`、`u1/u2=4.742 V`、`out=0 V`）、AC、多频多电平瞬态（覆盖 Up 1v2 非对称／Center 2v2 对称／Down 1v1 对称三档）、双音衰减和弦、半步长复核（`f0_diff=+0.0000637 dB`、`wave_nrms=0.00639%`）与 `1N914`/`LM1458N`/供电/源负载灵敏度分析。
- 实时 DSP（[TimmyDSP.cpp](pack-development/paul-cochrane-timmy-v2-circuit/TimmyDSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 群延迟 `72.25` samples）+ 输入级预求逆 2×2 MNA + `IC1A` 有限带宽 `JRC4559D` 与非对称软膝轨压、削波前 Bass、三档 `1N914` 精确 1D 区间牛顿-二分求解与 Treble 负载耦合 + `IC1B` 闭式/软轨压与 `25 kΩ A || 18 kΩ` 输出网络 + 动态共享 `VB`（`C9=47 µF`）节点（保持纯物理标称参数 `1.0`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `11.880 dB/363.90° → 0.129 dB/0.487°`、瞬态基频 `5.319 → 0.00085 dB`、有效谐波 `5.802 → 0.073 dB`、单音波形 nRMS `110.59% → 0.302%`、双音和弦 nRMS `31.69% → 0.046%`、48 kHz 混叠 `-25.63 → -55.55 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 五控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `1050.850 µs`（P95 `1194.425 µs`，占预算 `39.41%`）。独立 ZIP 位于 [Paul-Cochrane-Timmy-V2-Circuit-0.1.1-SPICE-Preview](release/Packs/Paul-Cochrane-Timmy-V2-Circuit-0.1.1-SPICE-Preview)（SHA-256 `092184cc96d454d35ac748d704daedf96eb1e7f098f092f11df0bf128ea1e806`），与 `Pedal Pack/Paul Cochrane Timmy V2` 八文件逐字节一致。真机听感、运放/二极管批次离散度与外观签收仍待验收。下一待补项为 Vemuram Jan Ray。[校准记录](docs/maintenance/Paul-Cochrane-Timmy-V2-0.1.1/README.md)

### ProCo RAT 2 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `ProCo RAT 2 [DSP Model]`（稳定 ID `proco-rat2-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 Aion FX Helios / ElectroSmash 及 `pack-development/circuit-references/sources/life-pedal-parentheses.pdf` 第 3 页在 ngspice 47 建立完整湿声网表 [rat2-spice.inc](pack-development/proco-rat2-circuit/rat2-spice.inc)，完成 DC（`Vb=u1=4.5 V`、`Q1_s=2.088 V`、`out=0 V`）、AC、多频多电平瞬态、双音衰减和弦、半步长复核（`f0_diff=+0.0000175 dB`、`wave_nrms=0.0379%`）与 `1N914`/压摆率（`0.15–0.60 V/µs`）/`2N5458 Vto`/供电/源负载灵敏度分析。
- 实时 DSP（[RatDSP.cpp](pack-development/proco-rat2-circuit/RatDSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 群延迟 `72.25` samples）+ 输入级预求逆 3×3 MNA + `LM308` 压摆率受限（`tanh` 跨导饱和 + 梯形 `30 pF` 补偿 + `±3.0 V` 软膝轨压）1D 牛顿求解 + 反并联 `2× 1N914`/无源反向 Filter 戴维南耦合 1D 牛顿求解 + `2N5458` 精确静态点交流偏移 `dvS` 1D 牛顿求解与 `100 kΩ A` Volume 输出网络（保持纯物理标称参数 `1.0`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `31.386 dB/340.85° → 0.447 dB/1.249°`、瞬态基频 `8.898 → 0.009 dB`、有效谐波 `16.458 → 0.753 dB`、双音和弦 nRMS `77.29% → 0.853%`、48 kHz 混叠 `-20.23 → -45.16 dBc`、单音波形 nRMS `104.74% → 5.65%`（受 8× FIR 抗混叠影响，`2600 Hz/Filter=0.15` 为 `5.65%`，其余 7 组 `0.009%–1.08%`）。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 三控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `1115.850 µs`（P95 `1255.565 µs`，占预算 `41.84%`）。独立 ZIP 位于 [ProCo-RAT-2-Circuit-0.1.1-SPICE-Preview](release/Packs/ProCo-RAT-2-Circuit-0.1.1-SPICE-Preview)（SHA-256 `4c0e47068b3131f06ab939c26193304a92d0c83a39663b17bc080d83e4fe064f`），与 `Pedal Pack/ProCo RAT 2 [DSP Model]` 八文件逐字节一致。真机听感、运放/JFET 批次离散度与外观签收仍待验收。下一待补项为 Paul Cochrane Timmy V2。[校准记录](docs/maintenance/ProCo-RAT-2-0.1.1/README.md)

### Fulltone OCD v2 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `Fulltone OCD v2`（稳定 ID `fulltone-ocd-v2-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `build/ocd-v2-circuit-0.1.0/ggg-ocdist-1.png`（交叉核对 `本地参考图纸/Fulltone/OCD 1.pdf`、`OCD 2.pdf`、`OCD 3.gif` 与 DAFx26）在 ngspice 47 建立完整湿声网表 [ocd-spice.inc](pack-development/fulltone-ocd-v2-circuit/ocd-spice.inc)，完成 DC（`Vb=4.5 V`、`u1a/u1b/v_clip=4.5 V`、`out=0 V`）、AC、多频多电平瞬态（含 `Drive 0.85–1.0` 及 LP/HP）、双音衰减和弦、半步长复核（`f0_diff=+0.000532 dB`、`wave_nrms=0.0511%`）与 2N7000 体二极管/1N34A/供电/DAFx26 电容变体/源负载灵敏度分析。
- 实时 DSP（[OcdDSP.cpp](pack-development/fulltone-ocd-v2-circuit/OcdDSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`127-tap Kaiser β=6.5 + 31-tap + 15-tap`，48 kHz 群延迟 `72.25` samples）+ 输入级预求逆 3×3 梯形 MNA（`R3` 接入动态 `Vb`）+ `IC1a`/`IC1b` 有限带宽 `TL082`（`Cdom` 后向欧拉与 `±2.8 V` 软膝轨压）+ 2N7000 体二极管/`1N34A`/动态虚地 `Vb` 耦合 2×2 牛顿求解 + HP/LP、Tone、Volume 预求逆 4×4 输出网络（保持纯物理标称参数 `1.0`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `16.465 dB/467.83° → 0.369 dB/1.070°`、瞬态基频 `10.582 → 0.008 dB`、有效谐波 `29.987 → 0.341 dB`、单音波形 nRMS `135.69% → 0.989%`、双音和弦 nRMS `67.38% → 0.104%`、48 kHz 混叠 `-29.33 → -52.24 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 四控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `863.750 µs`（P95 `947.120 µs`，占预算 `32.39%`）。独立 ZIP 位于 [Fulltone-OCD-v2-Circuit-0.1.1-SPICE-Preview](release/Packs/Fulltone-OCD-v2-Circuit-0.1.1-SPICE-Preview)（SHA-256 `83ba011af8e9041c20f4927934f7412037dfaa0af5a849918f6003b323f1e583`），与 `Pedal Pack/Fulltone OCD v2` 八文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。下一待补项为 ProCo RAT 2。[校准记录](docs/maintenance/Fulltone-OCD-v2-0.1.1/README.md)

### Ibanez TS808 0.1.2 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `Ibanez TS808`（稳定 ID `ibanez-ts808-circuit`，Pack `0.1.1 → 0.1.2`，插件正式版本仍为 0.79）。依据 `本地参考图纸/Ibanez/TS-808 (Original).pdf`（Steve Cerutti 重绘，交叉核对 Tonepad El Griton 2.2 与 Aion FX Stratus 第 6 页）在 ngspice 47 建立完整湿声网表 [ts808-spice.inc](pack-development/ibanez-ts808-circuit/ts808-spice.inc)，完成 DC（`Vr=4.485 V`、`Q1/Q2 b=3.714 V / e=3.100 V`、`out=0 V`）、AC、多频多电平瞬态、双音衰减和弦、半步长复核（`f0_diff=+0.000192 dB`、`wave_nrms=0.00766%`）与二极管/晶体管/供电/源负载灵敏度分析。
- 实时 DSP（[Ts808DSP.cpp](pack-development/ibanez-ts808-circuit/Ts808DSP.cpp)）重写为 16× 线性相位半带 FIR 过采样（`63-tap + 31-tap + 31-tap + 15-tap`，48 kHz 群延迟 `43.125` samples）+ `Q1` 预求逆 3×3 MNA + `IC1a` 有限带宽 `JRC4558D` 与 `2× 1N914` 精确 1D 区间牛顿求解 + `IC1b` 预求逆 4×4 有源 Tone 网络 + `Level`/`Q2`/输出负载预求逆 5×5 网络（保持纯物理标称参数 `1.0`）。独立留出最差误差由 0.1.1 基线降至：AC 幅相 `8.875 dB/380.16° → 0.333 dB/2.284°`、瞬态基频 `3.551 → 0.021 dB`、有效谐波 `4.610 → 0.032 dB`、单音波形 nRMS `165.80% → 0.547%`、双音和弦 nRMS `53.02% → 0.871%`、48 kHz 混叠 `-10.57 → -77.92 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 三控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `508.000 µs`（P95 `662.400 µs`，占预算 `19.05%`，MXCSR 无异常陷阱）。独立 ZIP 位于 [Ibanez-TS808-Circuit-0.1.2-SPICE-Preview](release/Packs/Ibanez-TS808-Circuit-0.1.2-SPICE-Preview)（SHA-256 `c35bc5b8303ab595a43d39a8a5cb3a6f3af9f832cce5208ae67d347643cb08ce`），与 `Pedal Pack/Ibanez TS808` 九文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。下一待补项为 Fulltone OCD v2。[校准记录](docs/maintenance/Ibanez-TS808-0.1.2/README.md)

### EQD Hizumitas [DSP Model] 0.1.5 默认音量调整（2026-11-27）

- 依据用户听感反馈（12 点初始音量过大）及原厂手册/电路图（线性 B50K Volume 电位器，单位增益在 9–10 点方向），保持 `HizumitasDSP.dll`（原 0.1.1 逐字节不变）与真实 B50K 行程不变，仅将项目 Library `Pedal Pack/EarthQuaker Devices Hizumitas [DSP Model]`（稳定 ID `eqd-hizumitas-circuit`）的 `pack_version` 升至 `0.1.5`，`Volume`（`aux1`）默认值由 `5` 调整为 `2.5`（约 9:30，0.1 FS 正弦下约 `0 dB` 增益），同步更新 `Description.txt`、`checksums.json` 及 `pack-development/eqd-hizumitas-circuit/prepare_pack.py`。插件正式版本仍为 0.79。

### EHX Big Muff Pi 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `EHX Big Muff Pi (Circuit Model)`（稳定 ID `ehx-big-muff-pi-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `本地参考图纸/Electro-Harmonix/Big Muff.PDF` 第 1 页（Tonepad Gran Mango 3.1416 Rev.1 Stock）在 ngspice 47 建立完整湿声网表 [big-muff-spice.inc](pack-development/ehx-big-muff-pi-circuit/big-muff-spice.inc)，完成 DC、AC、多频多电平瞬态、双音衰减和弦、半步长复核（`f0_diff=+0.000177 dB`、`wave_nrms=0.114%`）与二极管/晶体管/供电/源负载灵敏度分析。
- 实时 DSP（[MuffDSP.cpp](pack-development/ehx-big-muff-pi-circuit/MuffDSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`63-tap Kaiser β=3.5 + 31-tap + 31-tap`，48 kHz 群延迟 `42.25` samples）+ `Q1–Q4` `2N5088` Ebers-Moll 牛顿求解 + 串联 `0.1 µF / 2× 1N914` 削波 + 预消元被动 Tone 与随 `Tone` 初始化的 `C12` 直流偏置；仅在 10 组 `tran_fit` 上微调 [MuffSpiceTuning.inc](pack-development/ehx-big-muff-pi-circuit/MuffSpiceTuning.inc)（`inputScale=0.98875, outputScale=0.99625, diodeIsScale=1.0, bjtBfScale=1.1375`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `51.90 dB/207.72° → 0.212 dB/0.768°`、瞬态基频 `8.18 → 0.027 dB`、有效谐波 `55.41 → 0.192 dB`、单音波形 nRMS `176.97% → 4.997%`、双音和弦 nRMS `108.01% → 0.635%`、48 kHz 混叠 `-17.51 → -85.72 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 三控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `3779.900 µs`（P95 `4566.800 µs`，占预算 `141.75%`，MXCSR 无异常陷阱）。独立 ZIP 位于 [EHX-Big-Muff-Pi-Circuit-0.1.1-SPICE-Preview](release/Packs/EHX-Big-Muff-Pi-Circuit-0.1.1-SPICE-Preview)（SHA-256 `85f53cff20b9754dc096b555feb4bea13899c4b7b3d1191da1ae95598b66d473`），与 `Pedal Pack/EHX Big Muff Pi (Circuit Model)` 逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。下一待补项为 Ibanez TS808。[校准记录](docs/maintenance/EHX-Big-Muff-Pi-0.1.1/README.md)

### BOSS DS-1 Distortion 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `BOSS DS-1 Distortion`（稳定 ID `boss-ds1-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `本地参考图纸/Boss/Distortion/DS-1 Distortion.pdf` 第 2 页（Tonepad Disto-Uno TL072 双运放版）在 ngspice 47 建立完整湿声网表 [ds1-spice.inc](pack-development/boss-ds1-circuit/ds1-spice.inc)，完成 DC（`Vb=4.497 V`、`q2_b=0.682 V`、`q2_c=0.802 V`、`out=0 V`）、AC、多频多电平瞬态、双音衰减和弦、半步长复核（`f0_diff=+0.0057 dB`、`wave_nrms=0.238%`）与二极管/晶体管/供电/源负载灵敏度分析。
- 实时 DSP（[Ds1DSP.cpp](pack-development/boss-ds1-circuit/Ds1DSP.cpp)）重写为 8× 线性相位半带 FIR 过采样（`63-tap + 31-tap + 31-tap`，48 kHz 群延迟 `42.25` samples）+ 耦合 `Q1/Q2` Ebers-Moll（含 `Ise/Ne`、厄尔利效应、线搜索 2×2 牛顿与零启动冲击直流初值）+ `IC1a/IC1b` `TL072` + `D1/D2` 1D 牛顿 + `Vb`（`47 µF || 5 kΩ`）虚地纹波耦合 + 预消元 Tone/Level/`Q3` 网络（保持物理标称值 `1.0`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `16.30 dB/128.71° → 0.119 dB/0.65°`、瞬态基频 `7.04 → 0.109 dB`、有效谐波 `10.67 → 0.318 dB`、双音和弦 nRMS `95.35% → 4.65%`、48 kHz 混叠 `-34.02 → -50.88 dBc`、单音波形 nRMS `165.77% → 17.74%`（受 8× FIR 抗混叠影响，`650 Hz/Tone=0.85` 为 `17.74%`、`2600 Hz` 为 `14.67%`，其余 6 组 `0.88%–5.77%`）。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 三控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `1579.700 µs`（P95 `2059.700 µs`，占预算 `59.24%`，MXCSR 无异常陷阱）。独立 ZIP 位于 [BOSS-DS-1-Distortion-0.1.1-SPICE-Preview](release/Packs/BOSS-DS-1-Distortion-0.1.1-SPICE-Preview)（SHA-256 `f94b8eaf48a68b28f1a2262528647b4721dc4e4b6acb02504985496218c7a6cc`），与 `Pedal Pack/BOSS DS-1 Distortion` 九文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。下一待补项为 EHX Big Muff Pi。[校准记录](docs/maintenance/BOSS-DS-1-0.1.1/README.md)

### Marshall Blues Breaker 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `Marshall Blues Breaker (Circuit Model)`（稳定 ID `marshall-blues-breaker-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据 `本地参考图纸/Marshall/Blues Breaker.PDF`（Tonepad Blues Bkr Rev.1）在 ngspice 47 建立完整湿声网表 [blues-breaker-spice.inc](pack-development/marshall-blues-breaker-circuit/blues-breaker-spice.inc)，完成 DC（`Vb=4.5 V`、`out=0 V`）、AC、多频多电平瞬态、双音衰减和弦、半步长复核（`f0_diff=+0.000265 dB`、`wave_nrms=0.0109%`）与二极管/供电/源负载灵敏度分析。
- 实时 DSP（[BluesBreakerDSP.cpp](pack-development/marshall-blues-breaker-circuit/BluesBreakerDSP.cpp)）重写为 16× 线性相位半带 FIR 过采样（`63-tap + 31-tap + 31-tap + 15-tap`，48 kHz 群延迟 `43.125` samples）+ `IC1a`/`IC1b` TL072 有限带宽（`Cdom` 后向欧拉）与软膝轨压 + `4× 1N914` 耦合 1D 牛顿求解 + 预消元 Tone/Volume 网络；仅在 10 组 `tran_fit` 上微调 [BluesBreakerSpiceTuning.inc](pack-development/marshall-blues-breaker-circuit/BluesBreakerSpiceTuning.inc)（`inputScale=1.001875`）。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `21.59 dB/72.88° → 0.064 dB/3.69°`、瞬态基频 `20.47 → 0.017 dB`、有效谐波 `25.39 → 0.040 dB`、单音波形 nRMS `970.65% → 0.876%`、双音和弦 nRMS `833.42% → 0.256%`、48 kHz 混叠 `-11.23 → -50.96 dBc`，全部通过门槛。
- 通过 7 采样率（8–768 kHz）ABI、30 项 `pack_tool` 单测与校验、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 三控件自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `659.100 µs`（P95 `1015.800 µs`，占预算 `24.72%`，MXCSR 无异常陷阱）。独立 ZIP 位于 [Marshall-Blues-Breaker-0.1.1-SPICE-Preview](release/Packs/Marshall-Blues-Breaker-0.1.1-SPICE-Preview)（SHA-256 `30ae54f10c8165fc44ea43bae8f22073e7af469749dd0c258266071413612d56`），与 `Pedal Pack/Marshall Blues Breaker (Circuit Model)` 八文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。下一待补项为 BOSS DS-1 Distortion。[校准记录](docs/maintenance/Marshall-Blues-Breaker-0.1.1/README.md)

### Nobels ODR-1 (Circuit) 0.1.1 SPICE 仿真校准（2026-11-27）

- 按待补清单完成 `nobels-odr1-circuit` 的 Pack 0.1.1，宿主版本为 0.79。核对原厂 Rev.5 的 Drive/R14 三端连接，用 ngspice 47 完成 DC、全通路 AC、瞬态、双音、半步长和灵敏度实验。实时算法联立半电源偏置、两段削波、Spectrum 和 Level 的电路响应，采用 8× FIR 过采样。
- 最终独立留出最差 AC 幅相 0.094 dB／0.75°、基频 0.023 dB、有效谐波 1.25 dB、单音／双音波形 nRMS 1.15%／0.48%、混叠 −47.07 dBc。48 kHz 立体声 128 帧固定参数中位 1.274 ms。Bass Cut 采用假设的 C13 切换，真机电路、听感及外观待验收。
- 九文件与项目 Library 一致。独立 ZIP 位于 `release/Packs/Nobels-ODR-1-Circuit-0.1.1-SPICE-Preview`，SHA-256 `7bb418846f88cf1e7e5c01415957328dc971006dae6627f9669f4099de879bc8`。面板、隔离库、项目全库以及 0.79 VST3 四控件自动化、旁路和状态往返通过。下一待补项为 Marshall Blues Breaker。[校准记录](docs/maintenance/Nobels-ODR-1-0.1.1/README.md)

### BOSS OD-3 OverDrive 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `BOSS OD-3 OverDrive`（稳定 ID `boss-od3-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据本地 `本地参考图纸/Boss/Distortion/OD-3 OverDrive.pdf`（J. Luja Rev 2）在 ngspice 47 建立完整湿声网表 [od3-spice.inc](pack-development/boss-od3-circuit/od3-spice.inc)，修正了 Rev 2 图纸中 `IC1A` 反相/同相误绘（实机为同相 `+17.8 dB` 以匹配 `C14` 低频裁剪与 9:00–10:00 单位增益），核实 `C24 (0.47uF)` 串联隔直及 `1N4001` 结电容米勒效应，完成半步长复核（`f0_diff=+0.000113 dB`、`wave_nrms=0.0149%`）与 JFET/PNP/二极管/供电/阻抗灵敏度分析。
- 实时 DSP（[Od3DSP.cpp](pack-development/boss-od3-circuit/Od3DSP.cpp)）重写为自洽代数直流 + 4× 线性相位半带 FIR 过采样（`31-tap`+`15-tap`，48 kHz 群延迟 `18.5` samples）+ 全节点物理求解器（含 `[Q10s, Q13g]` 2×2 牛顿耦合、`Q13/Q14/Q11` 4×4、`Q15/1N4001+51.6pF` 4×4、预求逆 `M5218AL` 及修复后的 `Tone` 方向与 `Level=1.0` `Q1` 基极阻抗）；仅在 `AC_FIT + TRAN_FIT` 拟合 [Od3SpiceTuning.inc](pack-development/boss-od3-circuit/Od3SpiceTuning.inc)。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `22.187 dB/68.559° → 0.338 dB/3.105°`、瞬态基频 `5.056 → 0.0109 dB`、有效谐波 `31.802 → 0.166 dB`、单音波形 nRMS `114.80% → 0.677%`、双音和弦 nRMS `42.37% → 0.778%`。
- 通过 7 采样率 ABI、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `1276.600 µs`（P95 `1713.600 µs`，占预算 `47.87%`，MXCSR 保持无异常陷阱）。独立 ZIP 位于 [BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview](release/Packs/BOSS-OD-3-OverDrive-0.1.1-SPICE-Preview)（SHA-256 `3d2236f5ae6860401ab1d181259589257bf7c0d22cca400fa254a880dfee2263`），与 `Pedal Pack/BOSS OD-3 OverDrive` 九文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。[校准记录](docs/maintenance/BOSS-OD-3-0.1.1/README.md)

### BOSS BD-2 Blues Driver 0.1.1 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 完成 `BOSS BD-2 Blues Driver`（稳定 ID `boss-bd2-circuit`，Pack `0.1.0 → 0.1.1`，插件正式版本仍为 0.79）。依据原厂维修手册 `pack-development/circuit-references/sources/boss-bd2-service-manual.pdf` 第 3–5 页（含 `ER00183` 勘误将 `Q9/Q12` 修正为 `2SA1049GR`），在 ngspice 47 建立完整湿声网表 [bd2-spice.inc](pack-development/boss-bd2-circuit/bd2-spice.inc)，核对第 4 页 200 Hz 方波及静态工作点（`V8=8.2309 V`、`V4=4.1155 V`、`S1/S2=4.2160 V`、`VOUT=0.0 V`），完成半步长复核（`f0_diff=-0.000196 dB`、`wave_nrms=0.0154%`）与 JFET/PNP/二极管/供电/源负载灵敏度分析；修正了 `VR1A/VR1B` 串联反馈及 `R26/R9 = 5.6k` 等拓扑细节。
- 实时 DSP（[BluesDriverDSP.cpp](pack-development/boss-bd2-circuit/BluesDriverDSP.cpp)）重写为代数直流解析 + 8× 线性相位半带 FIR 过采样（`31-tap`+`15-tap`+`11-tap`，48 kHz 群延迟 `19.75` samples）+ 全节点物理梯形/后向欧拉（`IC1B Cdom`）混合求解器；仅用预设 `AC_FIT + TRAN_FIT` 拟合 [Bd2SpiceTuning.inc](pack-development/boss-bd2-circuit/Bd2SpiceTuning.inc)。独立留出最差误差由 0.1.0 基线降至：AC 幅相 `29.886 dB/179.588° → 0.204 dB/1.440°`、瞬态基频 `23.645 → 0.0455 dB`、有效谐波 `79.694 → 0.765 dB`、单音波形 nRMS `135.10% → 8.83%`（受 8× FIR 高频抗混叠影响，2600 Hz 为 8.83%，其余 7 组 `≤ 5.24%`）、双音和弦 nRMS `105.07% → 0.941%`、48 kHz 混叠 `-22.21 → -47.20 dBc`。
- 通过 7 采样率 ABI、自动化/旁路/静音/非法输入检查、`30` 项 `pack_tool` 单测与验证、4 档面板命中、隔离 `--runtime` 与全库 `--library "Pedal Pack"` 宿主回归及正式 `0.79` VST3 自动化/旁路/状态往返检验。48 kHz 立体声 128 帧本机单核中位 `1190.100 µs`（P95 `1601.700 µs`，占预算 `44.63%`，MXCSR 保持无异常陷阱）。独立 ZIP 位于 [BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview](release/Packs/BOSS-BD-2-Blues-Driver-0.1.1-SPICE-Preview)（SHA-256 `5787e8ba4bf64b4f0104452406ab0f3975ba459532e98a940627d79229272725`），与 `Pedal Pack/BOSS BD-2 Blues Driver` 九文件逐字节一致。真机听感、硬件元件离散度与外观签收仍待验收。[校准记录](docs/maintenance/BOSS-BD-2-0.1.1/README.md)

### EQD Arrows 0.1.3 SPICE 仿真校准（2026-11-27）

- 按 `docs/待做单块清单.md` 的 13 款待补 SPICE 校准清单完成首款 `EarthQuaker Devices Arrows`（稳定 ID `eqd-arrows`，Pack `0.1.2 → 0.1.3`，插件正式版本仍为 0.79）。依据 `arrows-pcbway-schematic.png` 与 `arrows-amentum.pdf` 第 3 页，在 ngspice 47 完成 DC（`VA=8.920 V`、`VB=0.874 V`、`VE=0.250 V`、`VC=6.993 V`、`IE=0.193 mA`）、AC、多频多电平瞬态、三音衰减和弦、半步长复核（基频差 `+0.00028 dB`）与 β/供电/源负载灵敏度分析。
- 实时 DSP 改用 3 节点 2N5089 Gummel-Poon 梯形离散求解器与 B10k/10 nF/100 kΩ Schur 补耦合，保留 4.7 nF 大信号动态偏置漂移，48 kHz 下采用 4× 15-tap 线性相位半带 FIR 过采样。独立留出最差误差由 0.1.2 基线降至：AC 幅相 `8.77 dB/29.31° → 0.378 dB/1.30°`、瞬态基频 `7.93 → 0.059 dB`、有效谐波 `147.26 → 0.310 dB`、单音波形 nRMS `138.68% → 1.05%`、和弦 nRMS `71.19% → 0.66%`、48 kHz 混叠探针 `−50.74 dBc`，全部通过预定门槛。
- 通过 7 采样率（8–768 kHz）ABI、自动化、旁路、静音、非法输入检查、4 档面板缩放命中、隔离库与项目全库 `PedalHostCheck --runtime` 回归。48 kHz 双声道 128 帧本机块耗时中位数 `416.3 µs`、P95 `498.2 µs`。独立 ZIP 在 `release/Packs/EQD-Arrows-0.1.3-SPICE-Preview`（SHA-256 `63882dfa5be445cb7e836e94992d71a760dcd4a97ca437237ce660c320e7d8eb`），与项目 Library `Pedal Pack/EarthQuaker Devices Arrows` 八文件逐字节一致。真机听感与外观仍待验收。[校准记录](docs/maintenance/EQD-Arrows-0.1.3/README.md)

### BOSS TR-2 0.1.0 与 SD-1 0.1.1 SPICE 独立预览（2026-11-26）

- 新增 `BOSS TR-2 Tremolo (Preview)`，稳定 ID `boss-tr2-circuit`。以 PCB ASSY 70901390 和 M5207L01 数据表建模。ngspice 47 留出最大速率误差 0.033%、包络残差 0.801%、静态幅相 0.010 dB／1.545°。项目 Library 已加入。俯视 cast 面板与真机听感待验收。
- SD-1 0.1.1 根据本地第 2 页电路图校准。加入有限带宽 4558、SPICE I–V、Tone 负载修正和 8 倍过采样。独立留出最大幅相 0.359 dB／2.81°、基频 0.122 dB、主要谐波 0.434 dB、波形残差 5.85%。既有两档 NAM 留出基频中位误差由 0.63 增至 13.61 dB，项目 Library 继续使用 0.1.0。0.1.1 独立隔离试听，继续使用相同 ID 和参数槽位。真机 Level、采集链绝对电平及电路修订待确认。
- 两款通过七档 ABI、四档视觉命中、正式 0.79 VST3 自动化、旁路与状态恢复。项目 Library 的 43 个 Pack 通过宿主回归。ZIP 各九文件逐字节验证。 [校准与交付记录](docs/maintenance/BOSS-TR-2-0.1.0-SD-1-0.1.1/README.md)

### BOSS 与经典数字效果 DSP 资料归档（2026-11-26）

- 本地图纸库新增 29 份公开资料，覆盖 BOSS DD、RV、PS 及数字合唱／镶边的原厂维修资料、Roland SDE-1000／3000 维修资料、Eventide 移调专利、Dattorro／Moorer 论文、FV-1 SpinASM 与 Daisy C++ 源码，以及 PS-3 Mode 7 的 Caveinator 社区 ZOIA 补丁。
- PDF 页数、ZIP CRC 与全部文件 SHA-256 已核对。ZOIA 补丁尚未实机运行，BOSS 专有 DSP 源码与完整系数仍缺公开证据。此条为资料归档。[图纸与 DSP 索引](本地参考图纸/Others/数字效果%20DSP/README.md)
- 按已有算法补齐初代 Headtrip、FV-1 GA_DEMO／开发板、Easy Spin、Mimir’s Well、FunBox 与 Eventide H949 的原理图，并从同一 DaisySeedProjects 算法快照提取 125B、1590B、1590B-SMD 三套 KiCad 图及子页。索引标明对应程序和图纸页码。ZOIA 与 DigiTech WH-1 仍缺可核实的整板原理图。

### EQD Plumes 0.1.0 独立仿真校准预览（2026-11-26）

- 依据用户提供的 PCBWay Community 图纸第 2 页及实物正面照，实现四级 TL072、有源 Tone、Level，以及对称 LED／无二极管增益／非对称 1N4148 三档。图纸的 1 MΩ 输入下拉与原厂 10 MΩ 标称值有差异。保留图纸连接，真机 PCB 修订、旋钮曲线和电荷泵纹波待核实。
- ngspice 47 已运行偏置、交流、I–V、瞬态、步长复核及器件灵敏度。独立留出最差幅相 0.027 dB／0.613°、基频 0.021 dB、有效谐波 0.441 dB、单音波形残差 14.14%。三组拨弦残差最差 0.249%，混叠探针最差 −69.40 dBc。SPICE 对照达标，真机听感和外观留待验收。
- 项目 Library 已加入 `EarthQuaker Devices Plumes (Preview)`。通过全库 42 Pack 回归、七档 ABI、隔离宿主、四档面板缩放和正式 0.79 VST3 的自动化、旁路及状态恢复。独立 ZIP 位于 `release/Packs/EQD-Plumes-Circuit-0.1.0-Preview`，与项目 Library 八文件一致。插件正式版本仍为 0.79。[校准记录](docs/maintenance/EQD-Plumes-0.1.0/README.md)

### EQD Dunes 0.1.0 独立仿真校准预览（2026-11-26）

- 以用户提供的 PedalPCB Oasis Rev. 02.12.20 及正面图实现 MPSA18 双缓冲、LM833 双级、MOSFET／None／非对称 Silicon 及两组两档拨杆。实时模型保留虚拟地耦合、分段 I–V 和 16 倍过采样。
- ngspice 47 完成偏置、扫频、瞬态、半步长和器件灵敏度。最终 12 组新留出最差幅相 0.32 dB／5.56°、基频 0.09 dB、有效谐波 1.34 dB、波形残差 10.95%。三组拨弦残差最差 5.16%。混叠探针最差 −59.67 dBc。真机的 9 V 余量、MOSFET 批次和外观仍待验收。
- 项目 Library 已加入 `EarthQuaker Devices Dunes (Preview)`，现有 41 个 Pack 通过全库宿主回归。Dunes 通过七档 ABI、隔离宿主、四档面板缩放与正式 0.79 的六控件自动化、旁路、状态恢复。独立 ZIP 在 `release/Packs/EQD-Dunes-Circuit-0.1.0-Preview`，与项目 Library 八文件一致。[校准记录](docs/maintenance/EQD-Dunes-0.1.0/README.md)

### EQD Hizumitas 0.1.4 分级 SPICE 对照预览（2026-11-26）

- 使用原 PCBWay 第 2 页网表、ngspice 47、10 kΩ 源和 1 MΩ 负载，在 Sustain 0.1／0.3／0.5／0.8 下分级 AC 扫描。在 350–6500 Hz 拟合 Q1、Q2、Q3 等效单极点，得到 1002／2154／1409 Hz，增益 6.30／13.45／20.44。输出比例继续使用 0.3531215。
- 已编译 DLL 在原 3.86 kHz 弱输入工况的基频误差从 13.34 降至 3.29 dB。另做四组新瞬态留出，基频最差 13.44→4.47 dB，三组仍超 4 dB，显著奇次谐波最差 11.02→10.92 dB。48 kHz 混叠探针 −32.16→−47.49 dBc。
- 14 档留出 NAM 的低 Sustain 弱高频中位误差 3.09→7.15 dB，九音 RMS 1.40→1.30 dB。作为可隔离试听的部分校准实验，项目 Library 建模版使用 0.1.1。真机和吉他 DI 听感待验证。
- 七档 ABI、隔离宿主、面板命中、正式 0.79 VST3 自动化、旁路、状态恢复及 ZIP 八文件逐字节校验通过。独立运行包在 release/Packs/EQD-Hizumitas-Circuit-0.1.4-Preview。实验源码、编译命令及仿真输出在 build/hizumitas-input-study。

[校准记录](docs/maintenance/EQD-Hizumitas-0.1.4/README.md)

### EQD Hizumitas 0.1.3 独立部分校准预览（2026-11-26）

- 使用 ngspice 47 的 25 组瞬态和 10 档 NAM 拟合 Sustain、Q2／Q3 削波及 Q4 大信号余量。4 倍过采样下 48 kHz 混叠探针由 −17.12 降至 −32.16 dBc，本机 128 帧双声道块时长中位数由 93.5 增至 186.2 µs。
- 八组新 SPICE 留出中，基频绝对误差中位数 4.21→2.49 dB，最差 20.16→13.34 dB，三组仍超 4 dB。显著奇次谐波最差 18.23→4.90 dB。14 个留出 NAM 旋钮组合的低 Sustain 弱高频 3.98→3.09 dB，九音 RMS 误差 1.21→1.40 dB。
- 独立 ZIP 在 `release/Packs/EQD-Hizumitas-Circuit-0.1.3-Preview`。通过七档 ABI、面板命中、隔离 Library、正式 0.79 VST3 的自动化、旁路及工程恢复。ZIP 八文件、Pack 与交付哈希核验通过。项目 Library 建模版仍为 0.1.1，采样版仍为 0.1.2。后续优先复核低电平时两级削波之间的频率相关负载和增益，再做实机听感验证。[校准记录](docs/maintenance/EQD-Hizumitas-0.1.3/README.md)

### EQD Hizumitas 0.1.2 独立部分校准预览（2026-11-26）

- 依据用户提供的 PCBWay 第 2 页图纸搭建完整四晶体管主链，ngspice 47 跑过偏置、交流、瞬态、半步长和器件灵敏度。Tone／Q4／Volume 段以 9 组拟合、4 组独立组合留出，编译后的 30 Hz–18 kHz 最大幅相误差为 0.074 dB／1.29°。完整主链基频最差 9.12 dB，超过 4 dB 门槛。NAM 基频中位误差 2.22→1.99 dB，低 Sustain 弱高频 4.22→4.98 dB。
- 预览 ZIP 放在 `release/Packs/EQD-Hizumitas-Circuit-0.1.2-Preview`。通过七档 ABI、面板命中、隔离 Library、正式 0.79 VST3 自动化及状态恢复，ZIP 八文件与验证目录一致。实际项目 Library 继续使用 0.1.1，采样版继续使用原 0.1.2。保留图纸、通用 SPICE、专属网表与脚本。[校准记录](docs/maintenance/EQD-Hizumitas-0.1.2/README.md)

### 项目 Library 盘点与 Palisades 补放（2026-11-26）

- 按稳定 Pack ID 比对项目 Library、0.79 随附快照、独立交付 ZIP 和构建目录。唯一漏放的已交付运行包是 `eqd-palisades-circuit`，已从最终 0.1.2 Preview ZIP 补入 `Pedal Pack/EarthQuaker Devices Palisades Preview`。项目库现有 40 个 Pack，其中 EQD 有 6 个 Pack，涵盖 5 款硬件型号。已确认本机保存的全局 Library 指向项目库。
- 交付 SHA-256、Pack 内部校验、解压文件逐字节对照、隔离宿主运行和 40 个运行包的 [全库 HostCheck](build/library-audit-20261126/host-library.log) 均通过。正式 0.79 和随附的 37 包快照保留发布状态。

### Roland Dimension D 与 Juno-60 Chorus 0.1.0 独立部分校准预览（2026-11-26）

- 原厂维修 PDF 已保存到 `本地参考图纸/Roland`。Dimension D 基于 SDD-320 的 MN3007 双路径，含 1–4 档和后置右输入 Mono 的宿主参数。Juno-60 取 MN3009 合唱段，含 I／II／I+II，开启时等权合并立体声输入，双键档同相输出。
- ngspice 47 完成分段 AC、瞬态、七档 BBD 行进计数近似和电容灵敏度。以 SPICE 结果拟合 IIR 和调制时钟后，留出最大湿声归一化 RMS 分别为 0.216% 和 0.365%，延迟扫幅端点误差均低于 0.028 ms。Dimension D 的 NE570 动态、精确湿声矩阵，以及两款 BBD 噪声、泄漏、偏置过载仍未建全或实测。面板为 `cast` 预览，真机听感和外观待验收。
- 项目 Library 已加入 `Roland Dimension D (Preview)` 与 `Roland Juno-60 Chorus (Preview)`。独立 ZIP 在 `release/Packs/Roland-Dimension-D-SDD-320-0.1.0-Preview` 和 `release/Packs/Roland-Juno-60-Chorus-0.1.0-Preview`。两者通过 7 采样率 ABI、4 档缩放命中、隔离运行包和正式 0.79 VST3 的自动化、旁路、状态恢复。ZIP／Library 逐文件一致，正式插件仍为 0.79。[校准与交付记录](docs/maintenance/Roland-Choruses-0.1.0/README.md)
- 用户确认验证完成。已复核 ZIP、Library、原厂维修图及校准归档，收尾清理两款专属开发和构建目录。保留交付、原始 PDF、拟合系数、逐档结果及通用 ngspice 环境。原始实验和单块编译现在无法直接重跑。

### EQD Palisades 0.1.2 已完成（2026-11-24）

- 用户确认单块完成并授权清理专属开发与构建文件。最终运行包是 `release/Packs/EQD-Palisades-Circuit-0.1.2-Preview` 内的 Windows x64 ZIP，适用 Pedal Lab 0.79。历史 0.1.0、0.1.1 交付保留。
- Voice 1 有界运放模型经 8 组瞬态拟合。16 组独立留出以同一 SPICE 参考比较，最大波形残差由 104.07% 降至 14.82%，H2–H5 最大误差由 28.58 dB 降至 5.39 dB。通过仿真、宿主、ABI、面板命中和包校验。真机过载恢复未测。
- 保留用户原始图纸和照片、通用 ngspice 环境及校准记录。安装从最终 ZIP 解压，历史说明中的隔离库及网表复跑路径属于清理范围。[校准归档](docs/maintenance/EQD-Palisades-0.1.2/README.md)

### EQD Dispatch Master 模拟链 SPICE（2026-11-24）

- 使用 ngspice 47 跑完旧图模拟链的 9 组 DC/AC、4 组瞬态、6 组探索性时钟，脚本和下载的数据表/模型位于 `pack-development/eqd-dispatch-master-spice`，结果在 `build/dispatch-master-spice`。详见开发目录 `README.md`。
- 模型下干声约 −0.217 dB（1 kHz、10 kΩ 源/1 MΩ 外负载），Mix 全程基本不变；全 Mix 的双 DAC 同相探针湿声外围 −3 dB 点约 10.72 kHz（相对 1 kHz）。时钟简化模型约 9.23–9.31 kHz，并非实测。没有确认 Rev 1.3 供电/旁路或找到可核实的原厂 EEPROM 镜像，未模拟原厂延迟和混响。
- 仅交付离线仿真，不更改现有 Pack 或插件版本。

### EQD Dispatch Master 矢量线路图（2026-11-24）

- 重绘参考 PDF 与生成脚本保存在 `本地参考图纸/EarthQuaker Devices/Dispatch Master`。四页已渲染检查，涵盖模拟音频链、FV-1 与 EEPROM/旋钮、接口滤波/供电、时钟及实物版本。底图与三张实物照片仍保留。
- 旧图与实物 #170、Rev 1.3 分开记录。旧图 Time 标 50 kΩ；Rev 1.3 照片的 B1M 暂归为 Time，实板仍需测通断。继电器接线、部分供电及元件读数、EEPROM 原程序未确认。不把重绘当成 EQD 原厂图或逐网验证的制造图。
- 仅更新本地资料，未修改 DSP、Pack 或插件版本。

### The Warden 0.1.1 用户确认完成并收尾（2026-11-24）

- 项目 Library 现用独立 Pack **0.1.1**，独立 ZIP、外观预览及 SHA-256 在 `release/Packs/EQD-The-Warden-Circuit-0.1.1`。ZIP 与 Library 的八个文件逐字节一致。保留历史独立交付 0.1.0 与未改动的插件正式版 0.79；正式插件自带 Library 是发布时的快照。
- 用估计的闭环 SPICE 校准光敏反馈、动态和反馈频响。三组留出阶跃（500 Hz、1 kHz、2 kHz）共 21 个 RMS 窗口：绝对误差中位数 4.999→0.230 dB，最大值 12.434→1.288 dB。完整频响、相位和真机精度不在这次验证内。[最终校准记录和逐窗数据](docs/maintenance/The-Warden-0.1.1/README.md)
- 已清理 Warden 两版构建目录、单块开发源码/网表/脚本，以及原始仿真波形等临时输出，共约 229 MiB。保留用户图纸及已归位的第三方 Delegate PDF、交付与最终对照数据；已清理的单块工程不能直接重跑。
- 保留 ngspice 47 和通用 RC 测试，收尾复测通过。新增 [电路建模与仿真校准流程](docs/电路建模与仿真校准流程.md)，接入项目约定、Pack 制作和独立交付规则；适用于之后新建或重做的电路建模单块。

### ngspice 本地部署（2026-11-24）

- Windows x64 的 ngspice **47** 已部署于 `third_party/ngspice/Spice64`，入口为 `bin/ngspice_con.exe`。用于离线单块电路仿真。部署使用项目内路径，插件正式交付为 0.79。
- 从 SourceForge 的 ngspice 47 发布目录下载 `ngspice-47_64.7z`。下载包为 13,814,879 字节，本地记录的 SHA-256 为 `59225971bd68cdd1199443649aa4615a9e6d684933f205ab49006a3942518f5a`。保留原包，已展开程序、库与文档，合计约 45.5 MB。
- [RC 测试网表](tools/spice/smoke.cir) 已通过批处理交流与瞬态验证。截止频率增益为 0.7071068，1 个时间常数后的阶跃电压为 0.632120 V。`build/ngspice-smoke` 含无报错日志和 850 条瞬态数据。
- 在项目根目录用 PowerShell 复测。输出文件写入当前工作目录。

  ```powershell
  $exe = (Resolve-Path -LiteralPath 'third_party/ngspice/Spice64/bin/ngspice_con.exe').Path
  $netlist = (Resolve-Path -LiteralPath 'tools/spice/smoke.cir').Path
  New-Item -ItemType Directory -Force -Path 'build/ngspice-smoke' | Out-Null
  Push-Location -LiteralPath 'build/ngspice-smoke'
  try { & $exe -b -o smoke.log $netlist } finally { Pop-Location }
  ```

### 0.79 原生 Pack 参数槽位与 The Warden 首发记录（2026-11-24）

- `native.controls` 支持 1–8 个有序模型控件，可使用任意 `param1` 至 `param8` 连续槽位，也可混用原角色。显示名称、范围、默认值、单位与 DSP 顺序由 Pack 清单定义。所有既有 Pack 通过校验，无需更新。
- The Warden Pack **0.1.0**，稳定 ID `eqd-the-warden-circuit`，六个连续旋钮分别绑定 `param1` 至 `param6`。首发时进入项目 Library 和 0.79 的运行库；项目 Library 后续已升至 0.1.1。0.1.0 历史 ZIP 在 `release/Packs/EQD-The-Warden-Circuit-0.1.0`，SHA-256 为 `502707fb9660e8d1151c0e37cf4c8d22e231e38a50558b1c57684d0683c295c8`。
- 六个自动化值可在新工程状态中恢复，0.79 VST3 的逐旋钮音频扫参与旁路通过。32–192 kHz 六种采样率通过模块测试，20%、50%、100%、200% 缩放下通过面板命中。图纸用于确认模拟结构，声音仍是行为近似，真机校准及外观验收待完成。


### EQD Dispatch Master 独立电路模型（2026-11-24）

- Pack **0.1.1**，稳定 ID `eqd-dispatch-master-circuit`，项目 Library 为 `Pedal Pack/EarthQuaker Devices Dispatch Master (Circuit Model)`，Pedal Lab 仍为 **0.78**。
- 本地图纸决定 TL074 干/湿分路、湿声滤波和求和；FV-1 程序缺失，延迟及混响采用行为近似。Mix 只调湿声，最长延时 1.5 s。0.1.1 扩展早期反射与混响延迟线间距，使 Repeats 同时影响空间展开与衰减/阻尼；48 kHz 前 120 ms 脉冲能量质心由 52.7 ms 到 59.8 ms。此为算法探针而非实机空间标定。用户正面图重绘白壳/蓝色电话丝印，公共光面旋钮代替长柄，保留 prototype。
- 0.1.1 通过六种采样率 DSP 检查、最大反馈衰减、30 项 Pack 工具、20/50/100/200% 面板命中、隔离宿主加载和参数恢复。项目 Library 可用；独立 ZIP 与六段合成音源试听保存在 `release/Packs/EQD-Dispatch-Master-Circuit-0.1.1`。用户已确认单块制作完成。无实机测量或原厂 FV-1 程序，因此模型不宣称实机标定；试听也不是原机录音。[独立交付说明](release/Packs/EQD-Dispatch-Master-Circuit-0.1.1/README.md)
- 已清理 Dispatch Master 0.1.0 和 0.1.1 的构建目录及该单块的开发目录。保留项目 Library、独立 ZIP、六段 WAV 试听及用户提供的图纸和实物照片。

### Marshall Blues Breaker 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `marshall-blues-breaker-circuit`，项目 Library 为 `Pedal Pack/Marshall Blues Breaker (Circuit Model)`，Pedal Lab 正式版本为 **0.78**。
- 采用本地 Tonepad Blues Bkr Rev.1 实现两级 TL072、四只 1N914 的反馈削波和带输出负载的 Tone 网络。黑蓝 `cast` 面板含 Gain／Tone／Volume，视觉待真机验收。
- 四份 48 kHz NAM 离线渲染，三档拟合、G5/T5.5 整档留出。留出中位误差为基频 13.53→0.66 dB，H2 81.49→9.51 dBc，H3 2.66→1.39 dBc。Volume 以中位作校准假设，全行程按电路估算。PCB 修订、实机扫参与人工试听待确认。
- 104 项 DSP、30 项 Pack 工具、四档缩放命中、隔离运行包，正式与系统安装 0.78 VST3 的自动化、旁路和状态恢复通过。四份源 NAM 哈希一致。运行 ZIP 可独立加载，SHA-256 为 `2dcaaf42d53a8a17ea9a8b287a74795bceb466c357b23e9c734cc5fe2d6a098d`。交付与日志位于 `build/blues-breaker-circuit-0.1.0`。[制作与复现](pack-development/marshall-blues-breaker-circuit/README.md)

### EHX Big Muff Pi 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `ehx-big-muff-pi-circuit`，项目 Library 为 `Pedal Pack/EHX Big Muff Pi (Circuit Model)`。原 `ehx-big-muff-pi` 连续 NAM 包不变；插件仍为 **0.78**。
- 依据本地 Tonepad Gran Mango Stock 四晶体管拓扑实现两级削波、被动 Tone 的分路近似和输出音量。沿用 NYC 风格 `cast` 面板和 Sustain／Tone／Volume 三旋钮；未确认真机 PCB 修订和 Volume 行程，外观仍为 prototype。
- 25 份 48 kHz NAM，18 档拟合，7 档整组留出。留出中位误差：基频 4.99→2.90 dB，H2 6.47→4.24 dB，H3 10.06→8.75 dB。尚待吉他 DI 和真机人工 A/B。
- 104 组 DSP、30 项 Pack 工具、四档缩放命中、隔离运行及 0.78／0.76 VST3 自动化、旁路和状态恢复通过。25 份源 NAM 哈希不变，ZIP 无采样。ZIP SHA-256 `cf40fa517602a3ee8d5fd83b425dd579911b2148f9a83905a1bce2c0b7407bea`，交付与报告见 `build/ehx-big-muff-pi-circuit-0.1.0`。[制作与复现](pack-development/ehx-big-muff-pi-circuit/README.md)

### Nobels ODR-1 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `nobels-odr1-circuit`，项目 Library 为 `Pedal Pack/Nobels ODR-1 (Circuit)`。原 `nobels-odr1-bc` 采样包未改。插件正式版仍为 **0.78**。
- 采用本地原厂 Rev.5（2000-12-07）电路图，联立带负载的 Spectrum 网络，保留反馈和对地两级二极管削波。Bass Cut 是 NAM 对照近似，仅作为 `sw1` 宿主参数。沿用绿色 `cast` 面板，正面三个旋钮，待真机外观及听感验收。
- 40 份 48 kHz NAM，28 份拟合，12 份整档留出。留出基频中位误差 6.36→1.23 dB，H2 47.57→8.05 dBc，H3 6.34→1.69 dBc。Bass Cut 相对衰减方向正确，94 Hz 对 773 Hz 为 −2.70 dB，参考 −5.53 dB。Level 无扫参参考，按电路估计。
- 233 项 DSP、30 项 Pack 工具、四档缩放命中、隔离运行包及 0.78／0.76 VST3 自动化、旁路、状态恢复通过。40 份源哈希不变，ZIP 不含 NAM。ZIP SHA-256 `1c7043b04bcceab443d6026a6a018f00a1d3772f1fe53060627c84fe30157447`，交付与日志见 `build/odr1-circuit-0.1.0`。[制作与复现](pack-development/nobels-odr1-circuit/README.md)

### BOSS SD-1 Super OverDrive 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `boss-sd1-circuit`，项目 Library 为 `Pedal Pack/BOSS SD-1 Super OverDrive`。Windows x64 ZIP、面板预览和验证证据位于 `build/sd1-circuit-0.1.0`。插件正式交付为 **0.78**。
- 依据本地 SD-1 图纸实现 4558 非对称二极管反馈和带负载的有源 Tone。面板为黄色 `cast` 俯视原型，实体控制为 Level／Tone／Drive。
- 六份 48 kHz NAM 渲染探针，四档拟合，T5 D10／T10 D5 整档留出。留出基频中位误差 10.46→0.63 dB，H2 1.60→1.95 dBc，H3 1.13→2.06 dBc。Level 中位为校准假设，行程按图纸估算，实机扫参与人工试听待验收。
- 104 项 DSP 检查、30 项 Pack 工具测试、四档缩放命中、隔离运行包和 0.78／0.76 VST3 自动化、旁路、状态恢复通过。六份源 NAM 哈希一致。ZIP SHA-256 为 `500610bcdd8bd58cb8016285c9f4d9d2305dacd4ca21f571ce4b0430db279c9c`。[制作与复现](pack-development/boss-sd1-circuit/README.md)

### BOSS OD-3 OverDrive 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `boss-od3-circuit`，项目 Library 为 `Pedal Pack/BOSS OD-3 OverDrive`。Windows x64 ZIP、俯视面板和验证证据位于 `build/od3-circuit-0.1.0`。插件正式交付为 **0.78**。
- 依据本地 J. Luja Rev 2 电路图实现差分 JFET 与共源 JFET 两级二极管反馈、后级均衡和被动 Tone。面板有 Drive／Tone／Level，外观状态为 prototype。
- 十份本地 48 kHz NAM 均渲染探针，七档拟合，G3／G6／G9 整档留出。留出基频中位误差 11.52→0.56 dB，H2 40.01→8.12 dBc，H3 2.22→1.84 dBc。G 档等距映射为假设，Tone 和 Level 按电路估计，待实机扫参与人工试听。
- 104 项 DSP 检查、30 项 Pack 工具测试、四档缩放命中及 0.78／0.76 VST3 自动化、旁路、状态恢复通过。十份源 NAM 哈希一致。ZIP SHA-256 为 `1d6dfd426cb8bc69c1c64d8f31af9965d0aaf8f47d3df61af12aae4ef4a7ff62`。[制作与复现](pack-development/boss-od3-circuit/README.md)

### Xotic EP Booster 外观修订（2026-11-23）

- Pack **0.1.1**，正面仅有 Boost、蓝灯和旁路踏钉，修复旋钮与 EP 字标、踏钉与署名行的重叠。Flat／Bass 为机内 DIP，保留既有 `mode` 宿主身份和状态。DSP DLL SHA-256 与 0.1.0 一致。插件正式版仍为 **0.78**。
- 项目 Library 使用同高插孔兼容包，在已安装的 0.76 和正式 0.78 均通过湿声、Boost、Bass 自动化、旁路和状态恢复。完整错位插孔外观在 0.78 通过同组验证，独立放在 `build/ep-booster-circuit-0.1.1/verified-library`。0.76 只能用兼容包。同一 Library 只放其中一个版本。
- 两款均通过四档缩放命中，30 项 Pack 工具测试通过。完整包 ZIP SHA-256 `f3b16443dd465539baa16ded0564366467e14b3608702b728f2265e7d062cc61`，兼容包 `04ae8841fa10c4fa0f754573bc69c5a44ff67dffab72ae6cd7f884366888c336`。两包位于 `build/ep-booster-circuit-0.1.1`。[前后对比](build/previews/ep-booster-0.1.1/before-after.png)，待用户真机对照验收。

### BOSS DS-1 Distortion 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `boss-ds1-circuit`，项目 Library 位于 `Pedal Pack/BOSS DS-1 Distortion`。Windows x64 ZIP、面板预览、校准证据在 `build/ds1-circuit-0.1.0`。插件正式交付为 **0.78**。
- 以本地 Tonepad Disto-Uno 图纸的双运放复刻拓扑为依据，建立晶体管前置、Dist 反馈、硅二极管削波和带负载的被动 Tone 网络。面板为橙色 `cast` 原型，操作为 Dist／Tone／Level。
- 五份 48 kHz NAM 均渲染探针。三份拟合、一份整设置留出，另有一份串接驱动前级，仅作对照。留出基频中位误差 8.79→3.53 dB，H2 25.92→15.27 dB，H3 4.06→2.87 dB。Level 行程按图纸估计，待真机及人工试听验收。
- 104 项 DSP 检查、30 项 Pack 工具测试、四档缩放命中、隔离运行包、0.78 及本机 0.76 VST3 自动化、旁路与状态恢复通过。五份源 NAM 哈希一致。ZIP SHA-256 为 `43115c8106d6928631ad60a421d9bb833f3a6c9293e142e7783d6c147f1c99c0`。[制作与复现](pack-development/boss-ds1-circuit/README.md)

### Petla Noa 电路资料调查（2026-11-23，未出包）

- 用户指定制作标准四旋钮 Noa 的物理模型。公开板照读到 `Noa ver.2.0` 和 `JRC 4558DD`；Lowcut 标称 30–300 Hz。Cerulean／Bluesbreaker 只作家族对照。未找到可核验的完整 Noa 图或网表，不能确定削波回路、Lowcut 接入点或元件值，未制作替代模型。
- [取证及续做步骤](pack-development/petla-noa-circuit/README.md)。有目标机原理图或同一台机器的双面清晰照片后继续追线，必要时补断电连通性与干湿测量。不改 Library、release 或插件 0.78。
- 二次检索已定位 Petla 原站高清元件面照片（与零售图同一视角），补记岛村的改版描述、三木的 Lowcut 方向和中文复刻演奏线索。仍无焊点面或完整追线，未建立 Pack。

### Vemuram Jan Ray 独立电路模型（2026-11-23）

- Pack **0.1.0**，稳定 ID `vemuram-jan-ray-circuit`，项目 Library 为 `Pedal Pack/Vemuram Jan Ray`，Windows x64 ZIP、面板预览及复现记录位于 `build/jan-ray-circuit-0.1.0`。插件正式版本仍为 **0.78**。
- 依据公开 Jan Ray 衍生图建模非反相运放、Bass 分流、反馈二极管、Treble 与第二运放。正面为 Gain、Bass、Treble、Volume，SAT 通过现有 `s1_mix` 自动化，DAW 标签为 `Slot 1 Reverb Mix`。面板按用户照片制作 `cast` 原型。
- 四份 48 kHz NAM 中三份拟合，一份异常低增益且近乎平直的 `V12 G12 B10 T10` 留出。独立探针的基频中位误差拟合设置 8.834→1.328 dB，留出 19.264→11.841 dB，留出 H3 19.339→22.890 dB。Volume 和 SAT 无扫参资料，音色仍需实机和 DAW 验收。
- 294 项 DSP 检查、四档缩放命中、隔离运行包、0.78 和本机 0.76 的五控件自动化、旁路与工程状态往返通过。四份 NAM 哈希原样，运行包仅含运行资产。ZIP SHA-256 为 `22abe823e900cb62e5497243ea16585b7d7d2d6a08373ff323cb72b451b11e99`。[制作与复现](pack-development/vemuram-jan-ray-circuit/README.md)

### Paul Cochrane Timmy V2 独立建模包（2026-11-23）

- 用户指定以 Paul Cochrane 原版为基础。独立 Pack **0.1.0**，稳定 ID `paul-cochrane-timmy-v2-circuit`，项目 Library 为 `Pedal Pack/Paul Cochrane Timmy V2`。Windows x64 ZIP、面板预览和验证结果位于 `build/timmy-v2-circuit-0.1.0`。MXR Timmy 采样包及插件正式交付 **0.78** 不变。
- 参考 Timmy V2 重绘与 Aion Termina 的 V2 衍生图，建立削波前 Bass、增益与三档反馈削波、削波后 Treble 和 Volume 模型。参考照片为紫色 V2，面板采用 `cast` 及路径丝印，标记 prototype。
- 用户提供的 19 份 NAM 中 15 组拟合、4 组整设置留出。独立探针留出组的基频中位绝对误差 4.972→0.879 dB，H3 3.128→1.019 dB，九音 RMS 5.125→0.526 dB；H2 22.384→8.312 dB，仍有偏差。Volume 只有 12 点数据，行程按电路估计；EQ 测点较稀。待用户真机及 DAW 听感验收。
- 287 项原生 DSP 检查、30 项 Pack 工具测试、四档缩放面板命中、隔离库加载、0.78 和本机 0.76 VST3 五控件自动化、旁路和状态往返通过。源 NAM 19 项 SHA-256 不变，不进入运行包；项目库、隔离库与 ZIP 的 8 个文件一致。ZIP SHA-256：`420903B6FBAC36B9C6C896F3ACB1E8AF7879CF17253780129832DCA46226183B`。[制作与复现](pack-development/paul-cochrane-timmy-v2-circuit/README.md)

### ProCo RAT 2 电路 DSP Model（2026-11-23）

- 用户指派从待做清单筛选已有 NAM 参照并制作电路模型。首个独立 Pack 为 **0.1.0**，稳定 ID `proco-rat2-circuit`，项目 Library 位于 `Pedal Pack/ProCo RAT 2 [DSP Model]`，Windows x64 ZIP 位于 `build/rat2-circuit-0.1.0/ProCo-RAT-2-DSP-Model-0.1.0-Windows-x64.zip`。原 `proco-rat2` NAM Pack、`version.json` 与插件正式交付 **0.78** 均未改动。
- 电路起点取 Aion FX Helios 的 RAT-family 重绘电路；不是 ProCo 针对采集机的工厂维修图。24 份本地 NAM 的 18 组拟合、6 组整设置留出。新探针基频/H2/H3 中位绝对误差：拟合集 13.272/1.459/4.190 → 2.842/1.486/3.368 dB；留出集 11.369/1.459/3.806 → 4.375/1.599/4.406 dB。留出 H3 略增，未宣称全旋钮音色等价。电路版本、录制链与真机/DAW 听感仍待核实。
- 8 个采样率 × 4 种块长、极端与自动化、旁路精确干声、静音共 104 个 DSP 检查通过；Pack 校验 6 个运行资产，无原始 NAM；隔离 Library `PedalHostCheck --runtime` 通过。ZIP SHA-256：`65D39ADF243F0FD381F49466103575A56BBFF43B0ABE506878C8C1134F99F63E`。预览及完整证据位于 `build/rat2-circuit-0.1.0/`。[制作与复现](pack-development/proco-rat2-circuit/README.md)
- 同样具有 NAM 参照的 MXR Timmy 暂未出包：现存固定 EQ NAM 只覆盖 Gain 10/12/14 与三档 Clip，Bass/Treble 固定在 12 点，Volume 只录一个位置；待做清单仍要求核实目标版本/完整控件，不能据此宣称全控件校准。后续如继续，先补齐真机映射和对应电路来源，再扩展 NAM 校准。
### Fulltone OCD v2 独立建模包（2026-11-23）

- Pack **0.1.0**，稳定 ID `fulltone-ocd-v2-circuit`。项目 Library 为 `Pedal Pack/Fulltone OCD v2`，Windows x64 ZIP、原理图、主机预览与校准日志位于 `build/ocd-v2-circuit-0.1.0`。Drive／Tone／Volume 连续绑定 `gain / tone / aux1`，HP／LP 拨杆绑定 `mode`，默认 Drive 3、Tone 5、Volume 6、LP。
- 依据 DAFx26 原理图与 GGG 重绘，使用双运放有效频响、2N7000／1N34A 非对称削波、HP／LP 支路和 Tone／Volume 模型。8 份 48 kHz NAM 中 6 组拟合、2 组留出。独立探针上，留出基频 0.93→0.59 dB，H3 2.41→1.21 dB，九音 RMS 2.11→0.44 dB。H2 5.75→5.99 dB。源未标注供电和 HP／LP，按 LP 暂校准，HP 由电路推导，Drive 4 以上仍为外推。
- 面板依据用户照片，采用严格俯视 cast 和公共硬件，保留 prototype。8 份 NAM 校验一致，运行包仅含 DLL 与面板等资产。七种采样率、四档缩放命中、30 项 Pack 测试、0.78 VST3 隔离及项目库、系统 0.76 VST3 的四控件自动化、旁路和状态恢复均通过。项目 Pack、隔离包及 ZIP 一致。待用户真机和 DAW 听感验收。[制作与复现](pack-development/fulltone-ocd-v2-circuit/README.md)

### BD-2w GPU 实验结束（2026-11-22）

- 用户决定停止推进 Sampling 的 GPU 路线。BD-2w Lite 单轨小缓冲实测的 CPU 调用线程开销和超时次数均增加。已清理本次实验的源码、构建产物和原始测试数据。Sampling 继续使用 CPU。

### 0.78 正式交付与采样品质菜单（2026-11-22）

- 单块板与路由画布的右键菜单仅对采样单块提供 **Quality → Lite / Full**。连续 NAM 和旧 NAM 快照均属采样。IR、DSP Model 和工具保留 Bypass、Delete、Initialize。混合选区品质操作只影响采样单块，旧工程的品质字段继续兼容。
- Windows x64 独立版和 VST3 交付于 `release/Pedal-Lab-0.78`。22 项 CTest、项目全库和无源运行库各 22 个 Pack、VST3 测试宿主加载通过。BigSky IR、Tidelight DSP Model 和采样版 BD‑2w 菜单截图随包提供。发布工具校验 586 项文件后清理项目内 0.77，交付 Pack 校验清单与已测运行库一致。
- 构建及验证证据位于 `build/build-0.78.log`、`build/build-0.78-standalone.log`、`build/ctest-0.78.log`、`build/host-library-0.78.log`、`build/runtime-0.78.log`、`build/vst3-probe-0.78.log` 和 `build/publish-0.78.log`。用户 DAW 复测待反馈。[本版进度](docs/0.78采样品质菜单.md)

### 本地中间产物清理（2026-11-22）

- 按用户要求清理已完成单块的原始 NAM 快照，并移除过期/重复的本地构建副本。保留 `release/Pedal-Lab-0.78`、项目 `Pedal Pack`、`build/runtime-0.78`、0.78 验证日志、单块复现报告和真机参考素材。
- 清理范围：已完成单块 NAM 源快照 297 份（约 83.3 MiB）；0.77 撤回评审副本、0.73 中断发布副本、0.77 旧运行库、已被 0.1.4 取代的 BigSky 0.1.3 独立构建副本、旧版本运行库/预览/独立版输出，以及 Python 字节码缓存。对应的验证结论和历史进度记录保留。
- 没有修改插件或 Pack 版本，没有改动正式交付、当前运行库、连续 NAM 训练输出、研究档案和 Tidelight 源码归档。

### BOSS BD-2 Blues Driver 独立建模包（2026-11-22）

- Pack **0.1.0**，稳定 ID `boss-bd2-circuit`，项目 Library 位于 `Pedal Pack/BOSS BD-2 Blues Driver`，独立 ZIP、校准数据与日志位于 `build/bd2-circuit-0.1.0`。Gain／Tone／Level 连续绑定 `gain / tone / aux1`，三个旋钮默认 5／10。原版 BD-2 蓝色压铸俯视外观暂为 prototype。
- 参照 Roland 维修手册第 3 页主板图和第 5 页勘误，模拟双联增益、级间 RC 与二极管、Tone 和输出补偿。按本地 BD-2w Standard 的 25 组位置拟合。56 组留出位置使用不同探针验证，相对基频 4.67→1.38 dB、三次谐波 5.56→3.56 dB、九音 RMS 2.51→0.66 dB。Gain 99% 的重放电平改变，单列验证且相对基频误差变大。Level 录制时逐个调整，全程曲线仍为估计。真机及 DAW 主观听感待验收。
- 182 份 NAM 哈希一致，运行包仅含 DLL 与面板资产等。七种采样率、30 项 Pack 测试、四档视觉命中、0.78 VST3 隔离／项目库及系统安装的 0.76 VST3 隔离库自动化和状态恢复通过。项目包、隔离包和 ZIP 一致。[制作与复现](pack-development/boss-bd2-circuit/README.md)

### Ibanez TS808 独立建模包（2026-11-21）

- 响应用户提供的两张实物照片，当前独立 Pack **0.1.1** 已换用圆滑的压铸台阶、深色圆齿旋钮、红色 LED 灯圈、双层镀镍矩形踏键及按实物修正的丝印。项目 Library 在 `Pedal Pack/Ibanez TS808`，ZIP、宿主预览和验证在 `build/ts808-circuit-0.1.1`。外观保持严格俯视与 prototype；DLL 与 0.1.0 逐字节相同，Pack ID 与控制定义一致。20／50／100／200% 命中、30 项 Pack 测试和 0.76／0.77 VST3 在独立与项目 Library 的加载、自动化、旁路与工程存读通过。项目包、隔离包和 ZIP 校验通过。
- 0.1.0 按用户指定基于电路图与临时 NAM 制作。稳定 ID 为 `ibanez-ts808-circuit`，历史 ZIP 与校准记录在 `build/ts808-circuit-0.1.0`。Overdrive、Tone、Level 连续绑定 `gain / tone / aux1`，默认 3／4／6。电路图、来源、SHA-256 和复现步骤在 [TS808 制作记录](pack-development/ibanez-ts808-circuit/README.md)。
- 按 Cerutti 重绘与 Aion FX Stratus 标准档复现带清音分量的反并联硅二极管软削波和有源 Tone。全部 50 份 48 kHz NAM 用 NAM Core Full 离线渲染。18 个设置用于拟合，在独立验证信号及留出的 32 个设置上，基频中位绝对误差由 2.15 降到 1.45 dB，三次谐波由 4.98 降到 1.72 dB，九音输出 RMS 由 1.39 到 1.56 dB。Tone 高半程和 Level 全行程待真机校准。
- 源 NAM 50 份哈希前后一致。工作区 Library、隔离 Pack 及 ZIP 解包的 9 个文件一致，8 项运行文件 SHA-256 通过。原生 DSP 七种采样率、面板 20／50／100／200% 命中及 30 项 Pack 测试通过。正式 0.76／0.77 VST3 在隔离和项目 Library 均通过加载、三旋钮自动化、旁路及工程存读。插件正式交付为 0.77。

### EarthQuaker Devices Hizumitas 双版本（2026-11-21）

- `EarthQuaker Devices Hizumitas [DSP Model]` 现用 Pack **0.1.1**，稳定 ID `eqd-hizumitas-circuit`。运行包在项目 Library 内，独立 ZIP 在 `build/hizumitas-circuit-0.1.1`。采样版 `EarthQuaker Devices Hizumitas [Sampled]` 为 Pack **0.1.2**，稳定 ID `eqd-hizumitas`。
- 0.1.1 在两级削波加入随导通程度变化的米勒低通。用不同频点和电平的验证信号对照同一组 24 个 NAM，低 Sustain 0／3、0.0018 FS、3.24–6.68 kHz 基频中位绝对误差从 17.37 降到 4.22 dB。全部验证正弦由 2.38 降到 2.22 dB，9 音探针输出 RMS 由 1.94 降到 1.76 dB。真机行程和听感待复核。七个 DSP 采样率、旁路恢复、30 项 Pack 测试，以及 0.76／0.77 VST3 的加载、三旋钮自动化、旁路和状态往返通过。原 NAM、裸运行包及 ZIP 校验通过。
- 建模版按 GuitarPCB 复刻电路实现四级共射极、两级反馈削波、被动反向 Tone 和 Volume 抽头。用 24 个原 NAM 做离线对照，100–2500 Hz 基频幅度中位绝对偏差由 3.47 dB 降到 2.24 dB。低 Sustain 弱输入高频及固定 Volume 5 外的真实行程待进一步实测。原 NAM 哈希一致，电路运行包无 NAM。
- 两版同库运行和参数恢复、建模版面板 20／50／100／200% 命中、七个 DSP 采样率及 30 项 Pack 测试通过。正式 0.76 VST3 从隔离和项目 Library 验证建模版三旋钮自动化、旁路、状态往返。采样版用历史 Lite／Full 状态从项目 Library 恢复有声，并通过 −6 dB 输出校验。ZIP 与 Library 通过运行文件校验。源码与复现见 [Hizumitas Circuit](pack-development/eqd-hizumitas-circuit/README.md)。

### 0.77 正式交付与 Pedal Library 构建类型标识（2026-11-21）

- Library 卡片及快速添加菜单显示 `Sampled`、`IR` 或 `DSP Model`。标识根据现有音频入口推导，旧 NAM 快照和连续 NAM 均归入 `Sampled`。内建路由工具没有构建类型。相同显示名的单块仍按各自稳定 ID 添加和恢复。
- 用户确认插件本体改动应同步递增并正式交付，已写入 AGENTS 和版本规则。Windows x64 独立版与 VST3 正式交付位于 `release/Pedal-Lab-0.77`。22 项 CTest、项目全库 21 个 Pack、无源运行库 21 个 Pack 和 VST3 测试宿主加载通过。发布工具验证 572 项文件，按同区间规则清理了项目内 0.76 交付。系统安装的 VST3 为 0.76，0.77 的用户 DAW 复测待反馈。
- 构建、测试、发布证据分别见 `build/build-0.77.log`、`build/ctest-0.77.log`、`build/host-library-0.77.log`、`build/runtime-0.77.log`、`build/vst3-probe-0.77.log`、`build/publish-0.77.log`。独立版与 VST3 的版本资源均为 0.77，交付 Pack 的校验清单与已测试的运行库一致。三类卡片截图位于交付包的 `previews/library-*.png`。

### BigSky 0.1.4 的 TYPE 档位文字（2026-11-21）

- 用户截图确认正式 0.76 将 TYPE 的点击文字叠画到 0.1.3 的固定丝印上。现用 `Pedal Pack/BigSky` 为 0.1.4，独立验证包副本位于 `build/pack-only/bigsky-0.1.4/strymon-bigsky-ir`。只移除 12 条档位文字路径，保留其他丝印与全部点击矩形、宿主顺序和 IR 资产。新版源码按可选 `choice_labels_printed` 选择是否绘制可点选文字，缺字段使用原规则。
- 正式 0.76 独立版目视确认全部档位文字各显示一次且选中高亮可见。系统 VST3 从工作区和独立包按 ID 恢复并渲染尾音。源码面板在 20／50／100／200% 通过命中，30 项 Pack 和 47 项 IR 格式回归通过，150 项运行文件哈希通过。预览与证据在 `build/bigsky-label-fix`。正式插件版本仍为 0.76。

### BigSky 0.1.3 的 0.76 兼容（2026-11-21，历史记录）

- 工作区 `Pedal Pack/BigSky` 曾升级至 Pack 0.1.3；其独立构建副本已由 0.1.4 取代并于 2026-11-22 清理。正式 0.76 的踏钉比例下限为 0.10，该包提供 0.10 回退值并恢复 Library 加载。系统 VST3 与正式 0.76 的文件哈希一致，已从工作区和独立运行库按原 ID 恢复并渲染混响尾音。运行资产 150 项哈希已验证，IR Bank、144 份矩阵和参数定义与正式 0.76 交付内 BigSky 一致。证据位于 `build/bigsky-stomp-compat`。
- 插件源码读取可选的 `stomp_hit_area` 和 `stomp_diameter_mm`。BigSky 声明 14 mm 外观和独立点击矩形，随面板缩放。新版源码与旧版 BigSky Pack 均通过 20／50／100／200% 命中，含新矩形内外边界与 12 个 TYPE 标签。12 种混响及快速切换、实例与参数槽位保持通过。30 项 Pack 格式、46 项 IR 格式测试和 visual Schema 校验通过。正式 0.76 采用 17.2 mm 回退外观及其默认点击范围。插件版本与正式交付未更新。

### Walrus Audio 与 EarthQuaker Devices 建模资料（2026-11-21）

- 已在 [本地候选清单](pack-development/circuit-references/README.md) 汇总 12 款单块及建模依据。10 款的电路图已经归档，Mayflower 的重绘图与逆向帖保留来源链接，Slö 已归档官方模式说明。候选按用户指派进入开发。
- 按用户要求补充 EQD Hizumitas 电路资料。[GuitarPCB PDF](pack-development/circuit-references/sources/hizumitas-guitarpcb.pdf) 第 1 页为第三方复刻原理图与 PCB 布局，[Elk Device PDF](pack-development/circuit-references/sources/hizumitas-elk-device.pdf) 第 5 页为 Hizumitas 元件表。EQD 官网和说明书未找到原厂原理图。来源及 SHA-256 已记入资料目录。

### Walrus Audio Julia 单块包（2026-11-21）

- 当时交付的独立 Julia Pack **0.1.1** 位于 `Pedal Pack/Walrus Audio Julia`，稳定 ID `walrus-julia`。ZIP 为 `build/julia-0.1.1/Walrus-Audio-Julia-Pack-0.1.1-Windows-x64.zip`。八个运行文件与项目 Library 逐字节一致，七项 SHA-256 校验通过。目标为 Windows x64 Pedal Lab 0.76。
- 0.1.1 用 SSE2 并行对两个声道处理滤波和三次插值，合并参数平滑，缓存静态时钟系数。持续静音时跳过湿声计算，保留 LFO、BBD 时钟和读取游标。回绕时钟计数并限制每样本读取搜索。拒绝非有限、次正规或超出 1e12 FS 的音频值，宿主 MXCSR 位在创建和处理前后完全一致。七种采样率 A/B 与 18 秒五次回绕测试的总体最大差值为 2.98e−8 FS。48 kHz 双声道 128 样本，固定单核心九轮交替测量，模块耗时中位数下降正弦合唱 21.6%、三角波颤音 39.9%、过载 24.6%、自动化 14.2%、带信号旁路 23.0%、持续静音 68.3%。正式 0.76 VST3 从隔离和项目 Library 再次通过加载、自动化、旁路和存读，29 项 Pack 测试及面板命中通过。0.1.1 日志位于 `build/julia-0.1.1`。
- 以本地 Caesar 第 4 页为电路依据，用累计时钟传输模型实现 V3207D 调制延迟，辅以前后湿声滤波及软饱和。Rate、Depth、Lag、D-C-V、Wave 对应 `gain / tone / aux1 / aux2 / mode`，D-C-V 从干声连续混至合唱和纯颤音。模型的 Lag 中心约 3.5–12 ms，实测两端脉冲峰值相差 8.500 ms。旋钮曲线、频响及电平待真机标定。
- V2 紫壳与控件布局采用 `edge=cast`，浅绿波纹为独立丝印稿，视觉保留 prototype。宿主动态 LED 只支持旁路灯，Rate 灯为静态，V2 顶边插孔待宿主支持。0.1.0 预览及基线在 `build/julia-0.1.0`，可复现源在 [pack-development/walrus-julia](pack-development/walrus-julia/)。

### EarthQuaker Devices Arrows 单块包（2026-11-21）

- 用户指派制作 Arrows。当前独立 Pack **0.1.2** 位于 `Pedal Pack/EarthQuaker Devices Arrows`，稳定 ID `eqd-arrows`。ZIP 为 `build/arrows-0.1.2/EarthQuaker-Devices-Arrows-Pack-0.1.2-Windows-x64.zip`。八个运行文件与项目 Library 逐字节一致，七项 SHA-256 校验通过。目标为 Windows x64 Pedal Lab 0.76。
- 0.1.2 用 SSE2 并行处理立体声 RC 与非线性，合并自动化系数除法，增加收敛静音路径，并保持带信号旁路的电容状态。非有限、次正规、极端超量程输入及次正规 DSP 输出清零，浮点异常陷阱和宿主控制位检查通过。8–768 kHz 七个测试点的常规、过载、自动化和旁路恢复测试与 0.1.1 逐样本一致，允许次正规输出清零。48 kHz、双声道 128 样本块、本机单核心九轮交替测试中，DSP 耗时中位数下降固定 Level 31.3%、重过载 29.8%、自动化 29.4%、带信号旁路 24.6%、持续静音 98.2%。正式 0.76 VST3 从隔离和项目 Library 加载、自动化、旁路和存读通过，11 个用户 NAM 保留原位且哈希一致。验证日志位于 `build/arrows-0.1.2`。
- 0.1.1 对照用户提供的 11 个复刻机 NAM 离线校核，原文件逐项哈希一致，运行包无 NAM。宽带响应逐档按 1 kHz 归一化，5 点档单列。其余 10 档的低频趋势用于修正耦合时间常数，50% Level 在 40–500 Hz 八个评估频点对其中位数的 RMS 偏差从 4.85 降到 0.67 dB。重做发射极退化的非线性近似，1 kHz、0.6 FS 的二次谐波由约 −13.1 降到 −39.8 dBc。不同档的采样输入、输出增益不统一，继续使用电路推导的 Level 行程，绝对电平及过载电压仍未标定。对照数据和图在 `build/arrows-nam-comparison`。0.1.1 重新通过 8–768 kHz DSP、正式 0.76 VST3 自动化与工程恢复、缩放命中及 Pack 校验。
- 依据本地 Amentum 和 PCBWay 电路建立 2N5089 共射极简化模型，包含输入、输出耦合，保留集电极反相和非对称饱和。唯一 Level 旋钮绑定 `gain`，默认 20%。初版 0.1.0 的 48 kHz 小信号测试中，Level 全开时 80 Hz / 1 kHz 增益为 +5.95 / +15.92 dB。原厂踏板扫频及同源吉他 DI 校准待验证。
- 严格俯视绿色压铸面板使用 `edge=cast` 和路径丝印，正面只有 Level、LED 和踏钉。宿主 0.76 的外观格式无顶边插孔，视觉保留 prototype。正面预览在 `build/arrows-0.1.0/previews/front-1x.png`，制作源和复现步骤在 `pack-development/eqd-arrows`。
- 正式 0.76 VST3 从隔离 Library 与项目 Library 按 ID 恢复，Level 自动化、旁路和存读重放通过。8–768 kHz 七个测试点通过分块、原地处理、旁路、静音及无效输入检查；29 项 Pack 工具测试和 20/50/100/200% 面板命中通过。初版验证日志位于 `build/arrows-0.1.0`。

### Crestfall Compressor 周边单块包（2026-11-21）

- 用户确认推进以 MXR Dyna Comp Mini（M291）为主要参考的首款压缩。当前 Crestfall **0.1.1** 位于 `Pedal Pack/Crestfall Compressor Pack`，稳定 ID `wtdusk-crestfall-compressor`，独立交付为 `build/crestfall-compressor-0.1.1/Crestfall-Compressor-Pack-0.1.1-Windows-x64.zip`。最低运行平台为 Windows x64 Pedal Lab 0.76，插件版本仍为 0.76。源码重新构建、项目 Library 与 ZIP 的 8 个文件逐字节相同，7 项 SHA-256 通过。
- Sensitivity / Output / Attack 分别使用 `aux1 / gain / mode`，默认 50% / 50% / Slow。原创灰蓝色压铸俯视面板，拨杆下 Slow、上 Fast。模型使用立体声链接峰值包络、软拐点和轻微增益单元饱和，2.2 ms / 13 ms 起音和 150 ms 释放为工程估计。以 48 kHz、1 kHz、峰值 0.8 FS、Sensitivity 85% 测试，输入后 3–8 ms 的 Fast / Slow 增益为 −20.25 / −10.35 dB，稳态为 −23.72 / −22.98 dB。真机电平校准、旋钮曲线与等响度吉他 DI A/B 待验收。
- 0.1.1 用 SSE2 并行处理左右通道的去直流及饱和，旁路按四帧读写并持续更新检测器，增加已稳定静音的快速路径。8／44.1／48／96／192／384／768 kHz 的基线 A/B 最大绝对偏差 1.19e-7 FS，分块和原地处理逐样本一致。异常输入、静音、旁路重入、浮点异常陷阱和宿主 MXCSR 检查通过。48 kHz 双声道、128 样本块的 DSP 模块耗时中位数下降 Slow 24.5%、Fast 23.3%、参数自动化 15.1%、稳态静音 96.7%。
- 正式 0.76 VST3 从隔离 Library 和项目 Library 按 Pack ID 恢复，两旋钮及 Attack 自动化、旁路和工程存读通过。29 项 Pack 工具测试及 20／50／100／200% 面板命中通过。开发源见 `pack-development/crestfall-compressor`，验证日志及透明面板预览见 `build/crestfall-compressor-0.1.1`。已用现有测试信号生成干声／Slow／Fast 的 −20 dBFS RMS 对照 WAV，位于 `listening-fixture`。取得 M291 测量录音和同源吉他 DI 后再完成真机校准与听感验收。

### Contour EQ 周边单块包（2026-11-21）

- 用户确认推进以 Tone Job 为参考的首款 EQ。当前 Contour EQ 原型 Pack **0.1.1** 位于 `Pedal Pack/Contour EQ Pack`，稳定 ID `wtdusk-contour-eq`。独立交付为 `build/contour-eq-0.1.1/Contour-EQ-Pack-0.1.1-Windows-x64.zip`，正式插件基线 0.76。
- 2026-11-21 按用户要求清理 Contour EQ 的源码、建模文档、旧版、测试、日志、预览和构建中间文件，共 84 个文件。现用 Pack 和 0.1.1 ZIP 保留，清理后重新核对 8 个运行文件完全一致，7 项 SHA-256 校验通过。
- 0.1.1 用 SSE2 双精度并行处理左右声道，默认平直和稳态静音使用快路径，带信号旁路继续更新滤波状态。48 kHz 双声道、128 样本块、固定单核心交替九轮，模块耗时中位数下降默认 95.2%、固定 EQ 22.8%、每块自动化 10.8%、带信号旁路 32.8%、稳态静音 94.3%。8–768 kHz 七个测试点的滤波、自动化、旁路重入和静音回归通过逐样本 A/B，允许浮点次正规输出清零。无效操作异常解除屏蔽时验证信号型 NaN 安全处理及 MXCSR 精确复原。0.1.1 经正式 0.76 VST3 从项目 Library 加载，四旋钮自动化、旁路和工程存读通过。
- 原生 DSP 的 Bass、Middle、Treble、Level 绑定 `aux1 / tone / aux2 / gain`，默认 50／50／50／32%。48 kHz 中频实测 1 kHz ±20 dB，Level 最大 5 倍（约 +14 dB）。0.1.0 依据公开频响形状估计架式转折、Q、旋钮行程和联动量。采用原创棕红色严格俯视压铸面板。真机组合扫频、余量、失真与听感 A/B 待验收。
- 正式 0.76 VST3 从隔离包和项目 Library 按 ID 恢复，四旋钮自动化、最高 Level、旁路和工程存读均通过。DSP ABI 在 8／44.1／48／96／192／384／768 kHz 通过频响、分块、原地处理与异常输入检查。29 项 Pack 工具测试、20／50／100／200% 面板装配与命中检查通过。

### Glasswake Flanger 周边单块包（2026-11-21）

- 现用 Pack **0.1.1** 位于 `Pedal Pack/Glasswake Flanger Pack`，稳定 ID `wtdusk-glasswake-flanger`。本地 ZIP 为 `build/glasswake-flanger-0.1.1/Glasswake-Flanger-Pack-0.1.1-Windows-x64.zip`，八个运行文件与项目 Library 一致，七项 SHA-256 通过。原创深青色俯视压铸面板，开发者署名仅在元数据及文档。正式宿主基线 0.76。
- 2026-11-21 用户确认验证成功后清理了该单块的源码、建模资料、旧版、测试及构建产物，仅保留现用包和 0.1.1 ZIP。清理后重新核对两者的八个文件和七项 SHA-256。通过 Windows 回收接口清理，回收站未查到对应条目。
- 0.1.1 使用 SSE 并行运算与环形缓冲，收敛后跳过参数平滑，零回授跳过除法。全部延迟与滤波状态低于 1e−25 后进入静音优化，扫频时钟继续运行。8–768 kHz 七个测试点的有信号、自动化、旁路和静音后复响与 0.1.0 逐样本一致，静音残尾误差不超过 1e−25。次正规、非有限音频和非法自动化通过验证；探针在宿主解除无效浮点运算异常屏蔽的情况下验证处理不触发异常，并精确恢复宿主 MXCSR。
- 48 kHz 双声道、128 样本块固定核心交替九轮，本机 DSP 中位数下降默认 36.9%、无反馈扫频 49.1%、最大反馈扫频 37.7%、每块自动化 28.6%、带信号旁路 37.8%、稳定静音 81.5%。新版经正式 0.76 VST3 从项目 Library 加载，四旋钮实时自动化及工程存读渲染通过。29 项 Pack 工具测试和 20/50/100/200% 装配与命中测试通过。
- Manual、Depth、Rate、Resonance 分别绑定 `aux1 / aux2 / tone / gain`，默认 50／55／42／28%。参考 BF-2 页规格的 1–13 ms 延迟与 0.0625–10 Hz 扫频，模拟时钟随三角波变化的滤波延迟和湿声反馈。Depth 为零时固定延迟，实测 Manual 两端首个陷波为 38.1／484.1 Hz。滤波、反馈和旋钮曲线为工程调校，真机 A/B 待确认。

### WTdusk Interval Phaser 周边单块包（2026-11-21）

- 现用 Pack **0.1.2** 位于 `Pedal Pack/Interval Phaser Pack`，稳定 ID `wtdusk-interval-phaser`。本地 ZIP 为 `build/interval-phaser-0.1.2/Interval-Phaser-Pack-0.1.2-Windows-x64.zip`。运行包和 ZIP 的八个文件一致，七项 SHA-256 通过。正式 0.76 VST3 直接从项目 Library 加载四种组合，渲染和存读回放通过。0.1.1 去掉开发者署名后的面板预览位于 `build/interval-phaser-0.1.1/previews/front-1x.png`。
- 0.1.2 用 SSE 并行处理两路立体声滤波组，反馈关闭时省去回路求解，内部状态完全静音时只推进扫频与控制状态。非有限、次正规和绝对值超过 1e12 的输入按零处理，处理完恢复宿主的次正规数控制标志。44.1–384 kHz 的四种组合、自动化、旁路和静音恢复在 A/B 测试中与 0.1.1 逐样本一致；8–768 kHz 范围内四个测试点通过异常输入和原地缓冲检查。48 kHz 双声道、128 样本块九轮本机 A/B 中位数为两级无反馈 −47.9%、四级无反馈 −46.6%、四级有反馈 −34.9%、每块自动化 −25.1%、带信号旁路 −37.3%、稳定静音 −65.2%。只计 DSP 模块，日志位于 `build/interval-phaser-0.1.2`。
- 原创俯视压铸面板用 Speed 旋钮、2／4 级金属拨杆、两档反馈旋钮与旁路踏钉。默认 4 级、关闭反馈、Speed 40%。四级反馈按参考电路的第二级运放求和点推导，模型在低扫端测得 59 / 341 Hz 两个陷波，反馈使其间峰值提高 3.78 dB。两级反馈与扫频曲线仍是工程调校值，真机 A/B 和音色确认待后续。
- 正式 0.76 VST3 从项目 Library 按 ID 加载四种组合，渲染和存读回放一致。44.1、48、96、192、384 kHz 通过自动化、旁路、静音恢复和 128/511 样本分块不变性检查。面板通过 20/50/100/200% 命中、29 项 Pack 测试。48 kHz 双声道 DSP 模块在本机测得每秒音频约 1.04 ms，测量不含宿主。源码与复现方法见 `pack-development/interval-phaser`，预览和验证日志在 `build/interval-phaser-0.1.0`。

### WTdusk Stillspan Chorus 周边单块包（2026-11-21）

- 现用 Pack **0.1.3** 位于 `Pedal Pack/Stillspan Chorus Pack`，稳定 ID `wtdusk-stillspan-chorus`。按用户要求去掉面板和缩略图上的 WTdusk 开发者署名。正面预览为 `build/stillspan-panel-0.1.3/previews/front-1x.png`。20/50/100/200% 控件命中、运行包处理与工程恢复、七项 SHA-256 通过。DSP 和控件定义与 0.1.2 一致。交付目录保留八个运行文件。正式 0.76 按 Pack ID 恢复旧工程，改名前的实例需从 Library 将 Stillspan 拖到原节点替换，并重新选择档位。
- 清理前用正式 0.76 VST3 直接从现用 Library 恢复并渲染了四档。清理后再次核对了整个运行目录和 7 项 SHA-256。此前 0.1.2 已通过面板 20/50/100/200% 命中和旧 ID 迁移复核。44.1–384 kHz 的固定档、自动化切换及静音恢复输出与前版逐样本一致。插件版本为 0.76。
- 四档旋钮控制双路短延迟的摆幅、调制和混音，延迟范围分别是 8–12、5–10、6–9、6–9 ms，第 4 档负相交叉混音更强。模型使用湿声滤波与压扩，调制速率、滤波、压扩和混音系数为工程估算，未做真机 A/B。
- 0.1.1 性能优化保留于 0.1.2。固定档缓存系数并递推调制。持续数字静音 250 ms 后跳过湿声处理并继续推进相位。带信号旁路保持效果状态，无效输入归零。48 kHz / 128 样本块、本机固定核心七轮计时中位数相对初版为固定第 4 档 −41.1%、带信号旁路 −44.3%、每块切档 −4.7%、稳定静音 −94.9%。这是模块耗时。

### 0.76 正式交付维护

- 2026-11-21 按用户要求，将顶栏 Pedal Lab 图形接入独立版系统图标。SVG 源位于 `Source/Resources/PedalLabIcon.svg`，由 JUCE 生成图标资源。Windows x64 独立构建位于 `build/standalone-0.76-app-icon`，已核对 EXE 的文件版本和产品版本均为 0.76，两个图标组各含 16/32/48/256 px 资源。分步构建时先构建 `PedalLab_rc_lib`，再链接 Standalone。后续用户发现正式目录仍显示旧图标，已在本地 `release/Pedal-Lab-0.76/Standalone/Pedal Lab.exe` 和 `build/standalone-0.76` 的原二进制中嵌入图标，并验证非资源节内容一致、版本仍为 0.76、更新后的发布清单全部 478 项哈希通过。默认 CMake Standalone 输出也已重新链接并校验图标。

- 2026-11-21 按用户要求清理旧交付。复核 0.76 的构建与 22 项 CTest 记录、VST3 和独立版版本、478 项 SHA-256 后，从 `release` 移除了 6 个历史版本目录和 3 个旧 ZIP。用户确认无需恢复，随后按原始路径复查 Windows 回收站，未找到对应条目。`release` 仅保留 `Pedal-Lab-0.76`。这是针对现有交付的一次性清理，后续发布沿用按区间保留的规则。

### 单块与插件版本分离（2026-11-20，插件源配置回退至 0.76）

- 用户明确要求单块独立开发和封装，单块改动严禁提升插件版本。曾将 `version.json` 调回 0.76；0.77 评审整包后作为历史开发证据移入 `build/withdrawn-host-reviews/Pedal-Lab-0.77-review`，该重复构建副本已于 2026-11-22 清理，评审结论保留于 `docs/0.77单块外观评审.md`。单块当前资产保留在 `Pedal Pack`。既有主插件开发改动留作后续独立评估。
- 历史 BigSky 开发稿的踏钉比例和 Timmy 开发稿的错位插孔超出了正式 0.76 的解析范围。BigSky 已由上方 0.1.3 Pack 恢复兼容，Timmy 的 0.76 兼容包仍位于原交付库。
- BD-2w 1.1.2 与 ODR-1 BC 0.1.3 已单独导出至 `build/pack-only/odr-bd2w`。正式 0.76 VST3 中两款的 Lite / Full 共四个测试状态均恢复有声，输出增益验证通过。测试使用独立 Library 配置。
- 用户提供 BD-2w 正俯视、斜视和侧视参考。当前渲染把活动蓝色踏盖与外壳合成一个平面，主要缺少两件之间的枢轴缝、蓝色上缘倒角和踏盖落影。实物黑胶垫嵌在蓝踏盖内，BOSS 是黑色压纹。两侧插孔在踏盖肩部，LEVEL/GAIN 旋钮比当前预览更宽，黑色握把有明显凹槽。已完成外观审查，后续从 BD-2w 独立 Pack 继续。
- BD-2w 三视图与 Animals 上、下两张高清图已存入各自的 `authoring/references`，另存了当前 Pack 渲染用作对照。详见 [BD-2w 外观审查](Pedal%20Pack/Blues%20Driver%20BD-2w%20Waza%20Craft%20(Full%20Range%20Capture)/authoring/README.md) 和 [Animals 外观审查](Pedal%20Pack/Animals%20Pedals%20Push%20%26%20Pull%20Distortion/authoring/SOURCES.md)。Animals 优先复核浅色壳边与青绿印刷层、人物与动物的轮廓、手绘字及透明旋钮。本次完成审查和制作用参考归档，后续按独立 Pack 继续。
- BD-2w 1.1.3 已按三视图更新深蓝铸壳、活动盖肩部暗缝与上缘倒角、低反差胶垫压纹、独立 Waza 徽牌、肩部镍色插孔及旋钮和丝印比例。独立运行包位于 [BOSS-BD-2w-1.1.3.zip](build/pack-only/bd2w-1.1.3/BOSS-BD-2w-1.1.3.zip)，另有[全貌](build/previews/bd2w-1.1.3/comparison.png)和[局部](build/previews/bd2w-1.1.3/details.png)对比。29 项 Pack 测试、20/50/100/200% 控件命中、包内 SHA-256 和正式 0.76 VST3 的 Lite / Full 状态恢复与 −6 dB 输出检查通过。两档 NAM 权重与原参数定义逐项一致。保持 prototype，真机外形尺寸仍待实测。0.76 的公共硬件配方保留旋钮细纹和拉丝帽面，深凹槽外形及插孔露出尺寸待宿主绘制能力单独安排。
- Animals Push & Pull 0.6.3 按上下两张高清图对齐浅色铸壳和青绿内面，重绘手写字、人物和动物图案，校准硬件比例并补上烟灰灯罩与深色踏钉反光。已生成[单独运行包](build/pack-only/animals-0.6.3/Animals-Push-Pull-0.6.3.zip)与[前后对比](build/previews/animals-0.6.3/comparison.png)。29 项 Pack 测试、20/50/100/200% 命中、SHA-256 和正式 0.76 VST3 的 Lite / Full 状态恢复及 −6 dB 测试通过。NAM 权重及参数定义一致。保持 prototype，真机尺寸和外观待验收，错位侧插孔、中心折射和 LED 内芯的细化待公共绘制能力更新。

### 现有单块严格俯视精修（2026-11-20，0.77 历史评审）

- ODR-1 BC 0.1.3 按用户提供的 ODR-1X 两视图核对结构，并依据原有 BC 参考保留型号细节。电池盖有独立右侧铰链和下缘暗缝，完整的绿色踏板框承托嵌入式黑胶垫和同色 N 压纹。Pack 通过 20/50/100/200% 命中、无源运行、工程状态恢复和音频哈希对照。22 项 CTest 和整库 12 个 Pack 检查通过，486 个文件经校验后替换同版本评审包。对比图为 `previews/visual/0.77-review/odr-enclosure.png`，等待用户确认外观。

- 用户反馈后的 0.77 修订已替换同版本评审包。BigSky 恢复 0.76 的 1655 条云纹路径，保留可点选的固定类型名。ODR-1 和 BD-2w 用共用绘制器加强踏板与面板台阶的高光和投影。Animals 依据本地真机照重描插画、日文对白框和斜向丝印，生成源为包内 `authoring/build_panel.py`。四款缩略图和校验清单已更新。
- 修订版通过 22 项 CTest、全库 12 个 Pack 加载及四款面板的 20/50/100/200% 命中检查。四款共 151 个音频文件及参数定义与初版评审一致。发布工具校验了 485 个文件，日志为 `build/publish-0.77-revised.log`。修订对比见评审包的 `previews/visual/0.77-review/corrections.png` 和 `correction-details.png`。

初版评审记录如下。

- 用户要求按新版视觉制作规范精修现有单块。11 款面板更新为 `edge=cast`，收敛漆面明暗、补足共用硬件投影并重新生成透明缩略图及校验清单。Tidelight 0.2.0 沿用原面板资产。所有单块保持 prototype，尺寸沿用已有估计。
- RAT 保留从顶部看到的钢壳折边，BD-2w 与 ODR-1 保留橡胶踏板，Animals 保留原有多色图案。Timmy 的左右侧插孔按参考照片错开，BigSky 的十二个档位名使用固定丝印并保留点选。TCD 的内部 DIP 和各 Pack 的控件映射沿用现有模型。
- Pack Schema、C++、Python 与 Linux 预览源已同步。BigSky 的 14 mm 踏钉约为宽面板的 0.0814，Timmy 采用 `left_y` 与 `right_y`。这两项格式需要 0.77 或更高版本。系统安装的 0.71 无法加载新的 cast 工作区 Pack。
- Windows x64 独立版和 VST3 已打包至 `release/Pedal-Lab-0.77-review`，483 个文件通过交付校验。22 项 CTest、12 个 Pack、四档命中和 166 个音频文件哈希对照通过。评审包导出的 12 个 Pack 已通过无源运行和状态恢复检查，见 `build/runtime-exported-0.77.log`。两个旧配方用新版检查器复测逐像素一致。BigSky 十二项在四档缩放均绑定到预期宿主参数。独立 IR 夹具在系统剪贴板步骤中断，使用新旧面板素材均可复现。
- 前后与局部对比位于历史评审包 `previews/visual/0.77-review`。现有单块从独立 Pack 版本继续。详见 [0.77 评审记录](docs/0.77单块外观评审.md)。

### Shoreveil Reverb 算法单块包（2026-11-21）

- 现用 Pack 为 0.1.1，Hall（A）和 Shimmer（B）共用右上第三档，Room 在第一档两组共享，Plate / Cloud 和 Spring Pure / Tank 保持原位置。面板在对应名称旁显式印 A/B，放大 Bank 字母并支持点击。0.76 的 Pack 模板通过两根指针表达组合状态，实时显示完整模式名需宿主另行支持。0.1.0 工程的旧 B1 Shimmer 重选 B3，旧 B3 Hall 重选 A3，相关自动化也需对应迁移。Pack ID 和宿主参数槽位沿用。
- 0.1.1 运行包已更新到 `Pedal Pack/Shoreveil Reverb Pack`，独立 ZIP 和对应源码位于 `build/pack-only/shoreveil-0.1.1`。八种档位组合在正式 0.76 VST3 中成功恢复并产生尾音，44.1 / 48 / 96 kHz 脉冲输出与原版逐样本一致，Freeze、旁路、20/50/100/200% 控件命中及七项包内 SHA-256 通过。验证日志与透明面板预览在 `build/shoreveil-pack-0.1.1`。

- Shoreveil Reverb Pack 0.1.0 独立交付，ID 为 `wtdusk-shoreveil-reverb`。运行目录为 `Pedal Pack/Shoreveil Reverb Pack`，移植源码在 `Pedal Pack/Shoreveil Reverb/pedal-lab-pack`，完整 Windows x64 运行包与对应源码见 `build/pack-only/shoreveil-0.1.0/Shoreveil-Reverb-Pack-0.1.0-windows-x64.zip`。DLL 直接编译 Shoreveil Reverb 0.3.2 的算法源及 JUCE 9.0.5，宿主版本维持 0.76。
- 受 ABI v1 的 8 控件及四档模式限制，Bank A 按顺序为 Room、Plate、Hall、Spring Pure，Bank B 为 Shimmer、Cloud、Hall、Spring Tank。保留 Mix、Decay、Pre-Delay、Tone、Mod / Drive 和 Freeze，Size 50% / Width 100% 为原插件默认值。旁路时通过干声，停止向混响送入新信号并释放 Freeze，使尾音衰减。
- 七种引擎在 44.1 / 48 / 96 kHz 的脉冲测试中与原版 0.3.2 VST3 逐样本相同。Freeze、旁路、29 项 Pack 测试、20/50/100/200% 命中及正式 0.76 VST3 的八档状态恢复与尾音通过。日志在 `build/shoreveil-pack`。外观为原创虚拟外壳，标为 prototype，待用户听感与外观验收。最低支持 Pedal Lab 0.76，系统当前 0.71 需使用 0.76 VST3 或 0.76 独立版。

### Tidelight Delay 运行包精简（2026-11-21）

- 现用 `Pedal Pack/Tidelight Delay` 从 0.2.0 更新为 0.2.1，仅保留 7 个文件：Pack 清单、SHA-256 清单、许可、Library 缩略图、面板配方与 SVG、Windows x64 DSP 模块。运行资源逐字节一致，Pack ID 与参数定义沿用 0.2.0。原目录含未提交源码与 Git 历史，整体移至 `archives/tidelight-delay-development-20261121`。
- Pack 校验和 6 项 SHA-256 校验通过。宿主检查覆盖三档延迟、立体声、旁路尾音、Library 重定位和状态/槽位恢复。正式 0.76 VST3 加载精简包并成功恢复 0.71 工程状态、渲染回声。日志见 `build/tidelight-runtime-20261121/host.log` 和 `vst3.log`。当前面板沿用 0.2.0 的格式，需 Pedal Lab 0.76 或更新版本。此次仅交付单块，插件版本和系统安装仍为原状态。

### Tidelight 单块外观重设计（2026-11-20，0.76 已交付）

- 用户要求按 UI 参考做出真实单块感，又指出初版太像参考图 1（有抄袭嫌疑）、缺少立体阴影、真实性不足。用户随后认为日落画面和衬线字不符合生产实际，已改为双色平涂丝印纹样（LED 在太阳中央）和无衬线字标。现版为原创设计：暖砂粉体漆，青绿凹槽握把加象牙圆顶的旋钮，涨潮点阵刻度，镀镍侧面插孔、踏钉垫圈和 IN/OUT 丝印，踏钉两侧是逐渐变淡的落日回声。Pack 版本升至 0.2.0，尺寸 112×160×42 mm，补 thumbnail.png 并更新 checksums。
- 公共改动包括 `drawScallopedKnob`、`drawSideJack`、`knob_style=scalloped` 和可选 `side_jacks`，同步 C++、Python 和 Schema。深色 toggle3 档位名采用固定丝印，美术工具支持渐变。28 项 pack_tool 测试通过。
- 真实感修正（A 路线）：新增 `edge=cast`（纯俯视、无侧壁，圆边和投影统一按左上方光源绘制）。scalloped 旋钮去掉了侧壁。深色丝印的 toggle3 档位名改为固定印刷。Tidelight 改为 5 mm 圆角，踏钉缩到 0.125，采用漆面，并印上 TAPE / ANALOG / DIGITAL 档位名。缩略图和校验已更新。早期对比图为 `build/previews/tidelight-realism-compare.png`。
- 细节与"不完美"（2026-11-20 晚）：侧面插孔改为偏灰的镀镍六角螺母（上斜面高光、顶平面、下斜面映出木色地板）+ 带螺纹的套筒 + 贴墙垫圈，投影沿统一光向落在下右方（`drawSideJack` 新增 castLength 参数）。`drawMetalFootswitch` 新增 planView：edge=cast 时不再画向下错开的"螺母侧面"，螺母和柱塞阴影统一朝右下；其他单块仍走旧画法，Timmy、Rat 渲染不变。新增 `makePaintRelief`（漆膜厚薄斑驳 + 细微橘皮纹）和 `makeInkWear`（丝印针孔、局部薄印、油墨边缘微凸起），仅 edge=cast 启用，不改包格式。`build_panel.py` 中橙色版相对墨色版有 0.2 mm 套印偏差。缩略图和校验已更新，28 项 pack_tool 测试通过。对比图 `build/previews/tidelight-imperfection-compare.png` 与 `-detail.png`。
- Windows x64 独立版和 VST3 已发布到 `release/Pedal-Lab-0.76`。22 项 CTest、现用库 12 个 Pack、独立运行包、20/50/100/200% 的面板命中通过。迁移夹具补齐了清单引用的缩略图。Tidelight 参数定义和 DSP 模块 SHA-256 与 0.75 交付一致。发布器核验 478 个文件后清理了 0.75，保留 0.69。
- 测试宿主用导出的 Tidelight 0.2.0 恢复 0.71 状态并渲染回声。独立 REAPER 7.80 用同一 0.76 VST3 二进制复测了旧状态、UUID、槽位、Digital 档位、画布及木板新面板。用户外观确认待反馈。系统安装的 0.71 无法加载 0.2.0，首次使用新 Pack 需要 0.76 或更高版本。详见 [0.76 进度](docs/0.76Tidelight外观.md)。
- BigSky 当前完整 IR Pack 用 0.76 复测十二种混响、快速切换、工程身份及回调分配均通过，见 `build/bigsky-runtime-0.76.log`。0.70 听感仍待用户确认。
- 制作规范：Tidelight 返工的经验已整理为《单块视觉制作流程》第七节“真实感规范”，后续单块外观以此为准；规范包 Pack 表格（side_jacks、scalloped、cast）和 AGENTS.md 已同步。Linux 预览编译方法见 `tools/ui_preview/Makefile.linux`。

### Library 视觉分区（2026-11-20，0.75 已交付）

- Library 换为更明亮的蓝绿色背景，文件夹以带间距的圆角底板分组。单块卡片使用淡薰衣草紫实色，右键菜单和 Quality 子菜单使用浅薄荷绿实色。搜索栏、筛选控件及展开的下拉列表使用圆角边框。
- Windows x64 独立版和 VST3 在 `release/Pedal-Lab-0.75`。22 项 CTest、12 个现用 Pack 检查和 VST3 旧版 Tidelight 状态恢复通过。已核对 Library、筛选展开和单块右键菜单截图。发布工具校验版本及 SHA-256 后清理 0.74 交付目录。详见 [0.75 进度](docs/0.75Library视觉分区.md)。

### 描边按钮实色与字号（2026-11-20，0.74 已交付）

- Library 的「+ Add」、Settings 的 Session 和同类按钮采用浅青柠绿实色、深色粗体和按高度调整的字号。增加悬停、按下、选中及禁用的独立配色。Windows 截图确认 Library 短按钮和 1020×740 的 Session 长标签完整显示。
- Windows x64 独立版和 VST3 在 `release/Pedal-Lab-0.74`。22 项 CTest、12 个现用 Pack 检查和 VST3 旧版 Tidelight 状态恢复通过。发布工具校验版本及哈希后清理 0.73 交付目录。详见 [0.74 进度](docs/0.74按钮样式.md) 以及 `build/ctest-0.74.log`、`build/host-library-0.74.log`、`build/vst3-probe-0.74.log` 与 `build/publish-0.74.log`。

### 扁平画布与统一 Settings（2026-11-20，0.73 已交付）

- Windows 独立版把 Pedal Lab 标志、Settings、最小化和关闭放进一体顶栏，防反馈状态显示在工作区状态行。Settings 集中管理 Audio、Library 和原 Options 的会话操作，VST3 提供 Library 设置。Library 使用独立青绿色系、边框和标题分隔。画布使用靛蓝网格和纯色分类节点。详见 [0.73 进度](docs/0.73扁平画布.md)。
- Windows x64 交付位于 `release/Pedal-Lab-0.73`。22 项 CTest、现用 Library 和随包 Library 的 12 个 Pack 全部通过。交付 VST3 使用随包 Library 恢复 0.71 Tidelight 工程并渲染回声。版本和 SHA-256 校验通过后，发布工具清理了 0.72 交付目录并保留 0.69。
- 已在 Windows 独立窗口查看一体顶栏和青绿 Library。1020×740 的 Audio 和 Library 设置预览在交付的 `previews/workspace`。下一步按用户反馈复看实际 DAW。证据见 `build/ctest-0.73.log`、`build/host-library-0.73.log`、`build/runtime-0.73.log`、`build/vst3-package-0.73.log` 和 `build/publish-0.73.log`。

### 外壳界面统一：夜色黄铜（2026-11-20，0.72 已交付）

- 用户要求界面更艺术、更统一，并选定“夜色黄铜”方向。新增 `Source/UITheme.h/.cpp`，集中管理配色、字体、公共绘制函数和 `PedalLook`，已加入 CMake。顶栏、工具栏、Library、线路栏、画布、右键菜单和工具卡片均已改为同一套样式。单块硬件、Pack 素材和木质板不变。详见 [界面统一-夜色黄铜](docs/界面统一-夜色黄铜.md)。
- Windows x64 VST3 和 Standalone 已交付至 `release/Pedal-Lab-0.72`。发布工具核对版本、运行资产和 SHA-256 后清理了同区间的 0.71 交付目录，0.69 作为上一段最终版保留。Windows 编辑器已生成并检查板子、画布和 1020×740 最小窗口截图，用户 DAW 待复看。
- 22 项 CTest 全部通过。宿主固定性能场景通过 Pack ID 复用历史五款基准，引擎和单模型对比覆盖现用库的十款连续 NAM。12 个 Pack 在现用库和随包库均通过加载和工程恢复验证。
- 修复原生 DSP Pack 的旧路径恢复。旧工程指向所选 Library 之外仍存在的 Pack 时，按稳定 ID 到当前 Library 查找。交付中的 0.72 VST3 使用随包 Library 恢复 0.71 Tidelight 工程状态并渲染了回声。日志为 `build/ctest-0.72.log`、`build/host-library-0.72.log`、`build/runtime-0.72.log`、`build/vst3-package-0.72.log` 和 `build/publish-0.72.log`。详见 [0.72 进度](docs/0.72夜色黄铜.md)。

### Tidelight Delay 恢复开发状态（2026-11-20）

- 用户更正要求，恢复 `Pedal Pack/Tidelight Delay` 为可继续开发的工程，等待下一步指示。开发归档在更正前已删除。以同级 `Delay Plugin/Tidelight Delay` 的源码和 Git 历史为基线，按上次构建记录重建共享延迟引擎与 Pedal Lab 接口。旧构建缓存及原目录未提交文件的逐字节快照未恢复。
- Windows x64 的 `TidelightDSP` 目标使用项目 JUCE 9.0.2 重建成功。动态链接模块在 44.1、48、96 kHz 共 18 组固定参数及扫参、切换和旁路测试中，与现用 DLL 的输出逐样本一致。重建模块在临时 Library 通过三档延迟、立体声、旁路尾音和参数槽位恢复测试。证据为 `build/tidelight-restored-20261120/compare.log` 和 `host.log`。
- 同一构建目录下，原版 Tidelight DSP 渲染测试全部通过，独立 VST3 1.2.0 构建成功且可在测试宿主实例化。日志为 `render-test.log`、`vst3-build.log` 和 `vst3-probe.log`。
- 现用 Pack 仍为 0.1.2，继续使用通过验收的原 DLL。主插件仍为 0.71。[运行版 ZIP](build/tidelight-cleanup-20261120/Tidelight-Delay-0.1.2-windows-x64.zip) 可独立解压使用。

### Tumnus Deluxe 与 MXR Timmy 固定 EQ 试听包（2026-11-20）

- 用户指派制作两款固定 EQ 单块并省略 EQ 旋钮。Wampler Tumnus Deluxe 与 MXR Timmy 的 0.1.0 运行包已进入现用 `Pedal Pack`。两款面板只绑定 Gain、音量、档位和主旁路。音量使用 −36 至 +12 dB 平滑数字后增益，默认 0 dB。继续使用系统安装的 0.71。
- Tumnus Deluxe 固定 `B5 / M5 / T5`。Normal 的八点覆盖 `G2–G10`，默认 `G3`。Hot 的两点为 `G8/G10`，该档 Gain 全行程映射到实录范围 `G8–G10`。Timmy 两段 EQ 固定 12 点，三档各有 Gain 10/12/2 点，默认中间的轻对称削波和 12 点。两款 mode 索引按清单顺序保持稳定。
- 两款共使用 19 个源采样。每档训练 1850 步，独立演奏模拟输入下 Tumnus Lite/Full 的固定点 ESR 中位数为 0.095/0.115，Timmy 为 0.101/0.088。每档 Gain 扫动和模式切换均有限且有声，Python / C++ 最大样本差在 1e-7 量级。面板按参考改为两旋钮布局，视觉状态为试听原型。
- 四个品质状态均通过重定位加载、参数恢复和数字增益检查，实际安装的 0.71 VST3 在现用 Library 恢复四个状态并验证 −6 dB。两款通过 20/50/100/200% 命中。66 份原始 NAM、采集说明和参考照片移至 [固定 EQ 制作素材归档](archives/nam-sources-fixed-eq-20261120/)。制作配方、检查日志及对照报告见 `build/fixed-eq-pedals-20261120/`。
- 66 份源 NAM 与两个运行包的文件哈希复核通过，现用 Library 十二个运行包通过全库检查。交互回归的固定型号按 Pack ID 查找，消除了新增 Library 条目后测试误选不同单块的问题。复测 9 项均通过，日志为 `live-library.log` 与 `ctest-verified.log`。

### 三款连续 NAM 单块试听包（2026-11-20）

- 用户指派制作 EHX Big Muff Pi、EarthQuaker Hizumitas 和 Nobels ODR-1，授权缺少采样的音量直接数字化。三个 0.1.0 运行包已放入现用 `Pedal Pack`，可在系统安装的 0.71 中刷新使用。宿主程序与插件版本维持 0.71。
- 三款均为独立的 48 kHz 连续 Lite / Full WaveNet。Volume / Level 对 NAM 输出作平滑数字增益，范围 −36 至 +12 dB，默认 0 dB。Big Muff Pi 用 25 个点，两个音色旋钮的整段行程映射到已录的 1–9。Hizumitas 用 24 个去重采样，`Sustain 0 / Tone 3` 由模型估算。ODR-1 用 40 个点，Drive 为 0–10，Spectrum 映射实际采样 1.5–8.5。Bass Cut 使用内部 `sw1`，默认 Normal，正面绑定 Drive、Spectrum 和 Level。
- 面板按供应的俯视参考重绘，沿用已有金属、旋钮、橡胶踏板和路径化丝印。用户于 2026-11-20 确认三款验证完成。三个运行包带校验清单和新缩略图。113 份原始 NAM（含 Hizumitas 的 24 个重复文件）及原参考图片移至 [制作素材归档](archives/nam-sources-three-pedals-20261120/)，归档前按采集审计逐文件核对哈希。连续模型可用 `tools/distill/train_parametric.py` 和归档坐标清单重训，配方及日志在 `build/three-pedals-20261120/`。
- 用 30 秒制作激励逐 Pack 训练，每档 2100 步、8192 帧段、批量 8。六档 Python/C++ 最大样本差在 2e-7 以内。另用独立的演奏模拟信号做固定点与整段扫参，Big Muff Pi、Hizumitas、ODR-1 的 Full 代表位置波形 ESR 中位数分别为 0.047、0.068、0.088。ODR-1 的 Bass Cut 保留了两档，但相对采样的 45–180 Hz 电平变化偏差明显。例 S6/D5 处切换的参考为 +2.85 dB，Full 模型为 −2.97 dB。后续按用户听感优先复核。完整结果为各型号的 `validation/report.json`。
- 两个品质档均通过重定位运行、参数保存恢复和数字输出增益检查。用实际系统安装的 0.71 VST3 从现用 Library 恢复了六个状态，均得到湿声和正确的 −6 dB 输出比例。三个新包的运行资产及归档的 113 份源 NAM 均通过哈希复核。三款通过 20/50/100/200% 命中，现用 Library 的十个运行包通过全库检查，9 项相关 CTest 通过。证据见 `build/three-pedals-20261120/three-nam-runtime.log`、`installed-*.log`、`live-library.log` 和 `ctest-focused.log`。

### 新增 NAM 素材可行性审计（2026-11-20）

- 以无 `pack.json` 的 11 个素材目录为本轮范围。库内共 305 个候选 NAM 文件，Hizumitas 的两份目录逐文件 SHA-256 一致，去重后是 281 个采样。源文件均为 48 kHz、NAM 0.7.0 `SlimmableContainer`。审计仅在制作侧进行。
- 281 个采样分别通过 `PedalDistillRender` 的 Full 和 Lite 离线试跑。输入为 3 秒合成信号，所有输出长度符合预期、数值有限且有声。Pulp N Peel 的原始浮点输出有峰值超过满刻度，后续需要查电平。 [逐文件哈希、源元数据与离线结果](build/nam-feasibility-20261120/audit.json)
- EHX Big Muff Pi 的 Tone × Sustain 有完整 5×5 网格，适合先做连续单块。Hizumitas 的 5×5 网格缺 Sustain 0 / Tone 3。Nobels ODR-1 的 Drive × Spectrum × Bass Cut 为 5×4×2，需确认捕获版号和 Level 基准，BC 版的电池仓拨钮沿用内部控件规则。Op-Amp Big Muff 有 6×5 开启网格及 5 个 Tone Bypass 点，优先复核高 Sustain 噪声和源训练检查结果。以上固定音量的素材只支持先验证输出增益近似。
- BOSS TB-2W 的六点 Attack × 三档供电覆盖完整，先核验源 NAM 对真机低输入、拾音器负载与音量回卷的反应。Marshall BB-2 Ballbreaker Mod 的 Tone 只有两个采样位置且少一个 Drive 组合，先向采集者确认模式和标尺。Timmy 的 Bass/Treble 和 Tumnus Deluxe 的三段 EQ 都是联动坐标，需要独立补采。Mastotron 适合先评估 PW、Subs 与高段 Fuzz，Subs 跨档同时改了 Volume，Relax/Push 固定。Silt 主要是场景，完整还原要补 Contour/Harmonic 下的旋钮网格，并复用扩展第二个独立踏钉。Pulp N Peel Dirt 的三旋钮照片与文件中的 Tone 标记无法直接对应，先确认硬件修订、实际录制状态和控制坐标。
- 该次评估以 0.71 为基线。后续制作依用户指派，沿用 [单块 Pack 制作规范](docs/单块Pack制作规范v1.md)。第三方采样和面板素材的来源及发布许可随对应 Pack 核对。

### 单块在 DAW 中验收

- 用户要求将运行 Pack 放在现用 Library（项目根目录的 `Pedal Pack`），通过 DAW 已安装的主插件验收。单块测试沿用同一主插件。用户确认主插件只能新增可复用的通用运行层。算法、参数映射和资源随单块包交付。
- 0.71 主插件新增通用 Windows x64 DSP 模块接口。Tidelight 0.1.2 在 `Pedal Pack/Tidelight Delay`，算法模块在包内 `runtime/windows-x64/TidelightDSP.dll`。沿用稳定 Pack ID、宿主参数槽位和三档拨杆。主项目无需链接 Tidelight 源码。
- 已按常规流程发布 `release/Pedal-Lab-0.71`，正式发布文件哈希通过校验。经用户授权，已原位更新 `C:/Program Files/Common Files/VST3/Pedal Lab.vst3`，现用全局 Library 路径指向工作区的 `Pedal Pack`。
- 22 项 CTest、七个运行 Pack 的全库检查、重定位运行包和实际安装的 VST3 恢复与回声检查通过。日志为 `build/ctest-0.71.log`、`build/host-library-0.71.log`、`build/publish-0.71.log` 和 `build/installed-vst3-0.71.log`。协议与制作方式见 `docs/单块Pack制作规范v1.md`。

- 新建模单块从 [独立建模单块制作流程与可复用资产索引](docs/单块Pack制作规范v1.md#独立建模单块的制作流程071) 起步。共用模块接口、清单、视觉和检查工具，算法与校准数据由各个 Pack 独立维护。

### Tidelight Delay 历史原型（2026-11-19）

- 用户指派将 WTdusk 的 Tidelight Delay 接入 Pedal Lab。原插件与单块共享 Tape、Analog（BBD）、Digital 和混音、模式交叉淡化及保留尾音的旁路逻辑。48 kHz 双声道路由复用现有路径，单块沿用既有 UUID 与自动化槽位。Pack 的稳定 ID 为 `wtdusk-tidelight-delay`，包版本为 0.1.1。
- 面板有 Time、Feedback、Mix、Width、三档 Mode 拨杆和旁路。Mode 按用户要求从旋钮改为金属拨杆，从上到下为 Tape / Analog / Digital。点击档位直接切换，普通滚轮调档，Ctrl＋滚轮缩放。默认 Tape / 375 ms / 34% / 28% / 20%。控件范围及运行包见 `docs/单块Pack制作规范v1.md`。该版使用自由时间，模式专属参数沿用原插件默认值，Lite / Full 共享原版算法。画布往单声道 NAM 需要显式 Mono Sum。
- 试听入口为 `build/tidelight-toggle-20261119/Preview/Start-Tidelight.cmd`，内含独立程序、测试 VST3 和仅含清单、许可及面板素材的运行包。版本基线沿用 0.70。面板为原创原型，真实 DAW 与听感仍待用户验收。
- 48 kHz / 128 样本对照采用同一段吉他 DI，在相同设置下三个模式的最大样本误差为 0。覆盖 Time 扫动、模式切换、立体声旁路尾音与工程身份恢复，监测回调分配为 0。原 Tidelight 的宿主兼容和 DSP 渲染测试通过。三档拨杆的点选、自动化回显、普通滚轮与缩放命中通过专项测试。当前 Windows 构建及回归日志见 `build/tidelight-toggle-build.log`、`build/tidelight-toggle-ctest.log` 和试听目录上一级的测试记录。

### IR 制作阶段交接

- 用户明确表示当前不需要 GPU 路径。以 `docs/IR单块包制作流程与工具.md` 和 BigSky Compact Adaptive 作为后续 IR 制作与验证参考。新设备按实际参数、类型数量和采集方式适配，运行 Bank 当前仍要求十二种类型。
- Compact Adaptive 保留为便携试听构建。工程验证已记录，真实 DAW 低缓冲稳定性与用户听感尚未验收。后续收到具体反馈或新单块指派时再推进。
- 2026-11-19 完成资产整理，入口为 `docs/IR资产索引与恢复.md`。第一轮归档和去重净释放约 2.06 GiB。用户随后明确要求删除原材料，两份 BigSky 原材料 ZIP 均已删除，额外释放约 4.27 GiB。原版 BigSky VST3 由用户保存在自己的 VST 文件夹，需要历史原始音频的实验须重新采集。工作区完整 IR、正式 0.70、两版 Compact 和当前试听保留。

### BigSky Compact Adaptive（2026-11-19，便携试听构建）

- 延续体积优先。Magneto 和 Nonlinear 按三个 Decay 网格保留不同早段，算法尾音平滑混合固定延迟入口，保留共享输入历史。BigSky 完整运行包由 103,114,821 降至 63,854,936 bytes（98.3 → 60.9 MiB，−38.1%）。其他十种的 90 份矩阵与 24 项固定/扫动输出一致，v2 Bank 的两类目标类型另有 12 项音频哈希一致。
- Magneto 最短档尾音增益经原插件校准。三组额外拨弦设置的总能量差最终约 −0.94 至 +0.05 dB。另份八秒输入中两类十二组相对上一 Compact 为 −1.56 至 +0.31 dB。调制、反馈纹理与响应历史仍是近似。
- 真实运行包十二种产生算法尾音、快速切换、导出恢复、VST3 构建实例化及五项 CTest 通过，监测回调分配为零。CPU 相对上一个 Compact 的变化有正有负，本轮主要减小体积。v3 Bank 和旧 v1/v2 路径共存，Schema、Python、C++ 校验均已更新。
- 新入口 `build/bigsky-adaptive-20261119/Preview/Start-Compact.cmd`，声音对照 `Listening-Final/`，详见 `docs/BigSky-Compact轻量混响.md`。保留正式 0.70 和上一 Compact 作对照。

### BigSky Compact 算法化混响（2026-11-18，便携试听构建）

- 用户确认不必完全追求还原，当前优先利用混响算法减小运行包。十二种均已接入 C++ 运行时。短四通道 IR 保存起音，八路分频阻尼反馈网络生成扩散长尾，Magneto 用交叉回声，Nonlinear 保留较长的门控/反转前段。沿用 Swell 渐入、Shimmer 移调、全部通用旋钮及稳定身份。
- 144 份矩阵逻辑大小由 3,178,960,484 降至 102,780,096 bytes（−96.77%），完整 BigSky Compact 运行包为 98.3 MiB，节省不依赖文件系统属性。独立启动入口为 `build/bigsky-compact-20261118/Preview/Start-Compact.cmd`，使用独立 Library 设置。十二组原插件/Compact 配对试听位于同目录上一级的 `Listening/`。
- 本机单核 48 kHz / 128 样本块，以已优化完整 IR 为基线，十二种固定默认平均耗时降 20.5%，连续扫动降 44.1%，逆序八项复测降 41.3%。十二种均在短 IR 支撑结束后产生湿尾，实际包快速切换、无源导出后的工程参数恢复、测试 VST3 实例化、五项 CTest 与矩阵格式/哈希检查通过。所有音频检查有限有声，监测回调 `new=0`。
- 新版 Bank 为 v2，原 v1 继续支持，Schema/Python/C++ 同步。正式 0.70 及完整 IR 制作数据保留。最高反馈及扫动的尾音为近似，尚待用户 DAW 和听感复测。详见 `docs/BigSky-Compact轻量混响.md`，生成器 `tools/prepare_bigsky_compact.py`。

### BigSky CPU 与磁盘优化（2026-11-18）

- 制作库与本机 0.70 发布包的 144 份 WAV 矩阵分别启用 NTFS 透明压缩。每份矩阵库实际占用 3,178,960,484 → 2,324,852,736 bytes（−26.87%），合计释放约 1.59 GiB。两份库的矩阵 SHA-256、Bank SHA-256、正式交付清单均通过复核；Cloud、Magneto、Hall、Swell 在压缩前后的渲染输出哈希一致。收益依赖本机文件系统属性。工具 `tools/compact_ir_matrices.py` 支持测量、启用及还原。
- 实时路径按类型跳过未使用的移调、包络、直通延迟和通用 Mod 振荡器，延迟环索引改用边界回绕。48 kHz/128 样本本机单核离线对照，十二种固定旋钮平均耗时降低 10.26%，连续扫动降低 7.10%，四种类型逆序复测八组平均降 6.16%。32 组输出逐样本一致，音频回调监测 `new=0`。
- CPU 优化构建为测试版 VST3 和 `build/bigsky-efficiency-20261118/standalone/Pedal Lab.exe`。五项自动回归、真实包十二种运行及快速切换、测试 VST3 实例化通过。额外 IR 界面夹具在剪贴板粘贴步骤停止。正式交付的二进制为原 0.70，版本配置为 0.70。记录见 `docs/BigSky-CPU与硬盘优化.md`，日志在 `build/bigsky-efficiency-20261118/`。Chorale 音色候选与 Hall 算法长尾继续独立验证。

### BigSky Chorale 音色优化（2026-11-18，独立试听候选）

- 用户要求继续优化 BigSky，本轮优先处理 Chorale。对比原矩阵均衡、默认 Mod 重采，以及重采加离线最小相位频响校准。第三种方案在独立拨弦中改善最多。以原插件的 Chorale 默认 Mod 采集九份立体声矩阵，用 11 个宽频噪声条件拟合公共频响。原插件专有参数保持默认。
- 0.70 原 36 秒拨弦默认参数，湿声总能量偏差 +6.28 → +1.59 dB，11 频带平均绝对偏差 5.89 → 2.10 dB。新 24 秒拨弦默认参数为 +3.96 → +1.25 dB，频带 5.89 → 2.24 dB。新拨弦四组参数的两项指标均改善。偏亮、长衰减时仍有尾音偏重，12–13 秒约 +10.2 dB，暂不替换正式 Bank。
- `build/chorale-20261118/` 保留 `listen-original/`、`listen-new/`、三个实验 Bank、留出/拟合报告和日志。候选 144 矩阵格式、长度和 SHA-256 通过，135 份非 Chorale 矩阵完全相同，重建的候选矩阵哈希一致；回调监测 `new=0`，IR 专项 CTest 2/2。正式交付与工作区原 Bank SHA-256 仍为 `877ccb239a487f0051883319cd7ba4973f6b0476d899b89ce5529ab9b42bb1f3`，版本 0.70。
- 测量、复现与限制见 `docs/BigSky-Chorale校准实验.md` 和 `tools/measure_bigsky_chorale.py`。继续 Chorale 时优先在分频带内校准 Mod 对尾音的影响，验证高 Decay 的网格内插值及连续扫动。Hall 原型仍为独立实验。

### Hall 算法长尾范围验证（2026-11-15，当前实验）

- 用户要求继续利用数字混响规律降低空间/CPU。本轮独立实验使用 8,192 样本短 IR（末端 2,048 样本余弦渐出）、九点衰减与八段输出滤波校准、串联搁架反馈阻尼；正式 Pack/Bank、release 和版本均未改动，仍为 0.70。
- 九份矩阵由 175,149,480 降到 1,180,044 bytes，减少 99.326%；只代表 Hall 九份 WAV，不外推十二类型包。脉冲校准平均频谱偏差 0.40–0.88 dB；演奏诊断仍明显偏离：默认位置能量 -1.12 dB、频谱 MAE 2.63 dB；最大 Decay / 最高 Tone 能量 -2.74 dB，尾音仍过短。
- 最大 Decay / 最高 Tone 的 250 Hz–1 kHz 脉冲衰减时间由旧阻尼约 32.65 秒改善到 38.83 秒，完整 IR 约 76.51 秒。持续旋钮扫动有严重尾音历史差异，**不能替换正式 Bank，不要求用户验收本原型**。
- 96 秒新演奏诊断覆盖九网格、四中点、一扫动；十四任务均有限有声、两路径回调分配为 0。本机单核离线平均块耗时降幅约 14.8%–55.0%，默认约 18.2%；少量数值检查与部分渲染重叠，不能当最终隔离基准或 DAW 保证，也不能沿用前一原型约 47% 的默认 CPU 降幅。
- 1,681 个输出滤波插值位置稳定；C++ 对独立 FFT 滤波相对 RMS 误差 2.03e-5；三份历史默认 FDN 脉冲哈希在统一正负零后全部匹配。实验构建与 Python 语法检查通过。音乐输入不用于估计 T60，已从音乐报告去除无效衰减字段。
- 结果与方法：`docs/Hall算法化校准实验.md`；候选 `build/hall-fdn-prototype/shelves-20261115/`，校准与音乐验证报告独立保留。新增 `calibrate_hall_fdn.py`、`validate_hall_fdn.py`、`check_hall_fdn_calibration.py`。正式工作区与 release 的 Bank SHA-256 均为 `877ccb239a487f0051883319cd7ba4973f6b0476d899b89ce5529ab9b42bb1f3`。
- 清理本轮/历史无用实验音频 274,176,396 bytes，保留两组试听、干声、短 IR、模型和报告；Hall 实验总计约 67 MiB。原始 ZIP 与正式运行矩阵不动；回执 `docs/maintenance/hall-fdn-calibration-cleanup-20261115.json`。历史回归改存哈希，删除旧大 `.f32` 后再次检查通过。
- 下一步优先更细的反馈频率阻尼、延迟模态/扩散，以及连续参数的尾音历史策略。当前只验证 Hall，其余十一种类型没有替换。原型未达声音标准，不发布、不 bump。

### IR 制作方法与中间产物清理（2026-11-15）

- 新增可复用指南 `docs/IR单块包制作流程与工具.md`：说明 LTI/卷积原理、2×2 立体声矩阵、参数网格与连续插值、动态/调制边界、Bank/运行包结构、验证分层、工具复用边界及命令模板。明确 BigSky 的 144 矩阵是本项目选择，不是通用固定数量；版本仍为 0.70。
- 新增 `tools/cleanup_bigsky_intermediates.py`，默认 dry-run，`--apply` 只删除显式审阅过的 BigSky 替代渲染 `.f32` 与已确认无效的旧 72 份 `.wav`，保留报告、原始采集、有效矩阵、当前试听和运行包。执行回执为 `docs/maintenance/ir-cleanup-20261115T101511776467Z.json`。
- 本次共清理 202 个引擎渲染音频文件，释放 1,935,360,000 bytes（约 1.80 GiB）。此处旧 72 状态采集因位于子目录而未被前次顶层白名单覆盖，已在下述硬盘优化中补清理。需要复测时在新目录重新生成。
- 清理后校验：工作区 BigSky 148 个运行资产通过格式/哈希检查；候选检查通过十二类型 × 117 默认参数及 25 试听 WAV；正式交付独立核验 409 文件、144 矩阵和当前二进制/视觉哈希一致。清理 dry-run 已无剩余目标。声音验收状态仍为未通过，未重新拟合声音或重打交付。

### 硬盘占用优化（2026-11-15，运行包数据不变）

- build/distill_cache 原有 3,900,106,320 bytes 的可再生成 .f32 NAM 训练目标/激励缓存已清理，models.txt 清单保留。工具输出目录默认仍指向此处，后续训练会按需重建。
- 原始 BigSky 144 份矩阵 WAV 当时经 SHA-256 验证后归档，展开 WAV 移除，净省约 1.56 GiB。该原材料归档已于 2026-11-19 按用户要求删除，展开 JSON 报告仍可查看。
- 本轮两项合计减少约 5.19 GiB；保留制作目录、正式包、原始矩阵无损归档、所有校准和当前试听。docs/maintenance/bigsky-runtime-storage-profile.json 记录按类型的现有矩阵时长与容量；Cloud、Magneto、Nonlinear 等长尾占比高，任何截尾都会改变声音，本轮只测量分析，未改矩阵或采样网格。
- 可复用归档/恢复/缓存清理命令见 tools/manage_authoring_storage.py。清理默认预览，写操作需显式 --apply；回执位于 docs/maintenance/。当前格式强制 48 kHz 四通道 float32 WAV，未引入有损压缩或新解码器。
- 补查并清除旧 72 状态采集及制作副本共 144 个无引用旧 WAV，另减 276,494,976 bytes；加上上述缓存清理/归档，本轮共净减约 5.45 GiB，项目现约 13.7 GiB。前次清理的子目录遗漏已更正。
- tools/analyse_ir_storage.py 对每通道剩余尾能量作只读估算，-90/-80/-70 dB 门限仅约可省 7.61%/8.60%/10.68%；不支持此前粗估的 30%–70%。不凭此裁音或稀疏网格，运行声音保持不变。结果见 docs/maintenance/bigsky-tail-storage-analysis.json，完整说明见 docs/硬盘占用优化记录.md。

### 0.70 BigSky 试听验收候选（本轮）

#### 用户验收修正（2026-11-15，禁止升版本）

- **正式交付已完成**：用户回复“已关闭”后，已确认旧 VST3 占用解除，通过 release_manager 的占用预检、候选完整校验、安全移除旧残留和同卷迁移，将完整修正版恢复到 release/Pedal-Lab-0.70；review 临时目录已迁回，不再单独使用。版本仍为 0.70，未改 version.json。独立验证全部文件 SHA-256、144 矩阵、25 试听 WAV、32 逐样本一致性对照，构建与交付二进制/视觉哈希匹配；实际加载正式 VST3 报告 0.70，正式目录六包导出加载及独立参数恢复均通过。0.69、0.59 保留。证据 build/bigsky-review-formal-publish.log、bigsky-review-release-verify.log、bigsky-review-formal-runtime.log、bigsky-review-formal-vst3.log。用户现在从正式目录验收，本轮功能/音色仍待用户反馈。

- 历史发布阻塞已解决：原发布器曾先移除部分旧文件后遇到 REAPER 锁定。现已添加删除前占用预检，完整修正包经独立目录验证后恢复正式目录；不再保留“旧目录不完整/等待关闭”的当前状态。

- 用户六项反馈限定 BigSky。TYPE 放大到 .17、每档约 9 逻辑像素拖动、十二个名称可点击与高亮；rotary_angles/choice_labels 为公共数据驱动扩展，Python/C++/Schema 与制作文档同步。按包内正对俯视图从左上 BLOOM 顺时针排列，宿主索引/Bank 不重排。
- 板子和画布完整操作区不再因 loading 变化重建控件，修复拖动换一档即失去捕获；型号/品质/失败等结构变化仍照常更新。已测两视图控件身份、一次连续拖动跨档、全部名称直接点击、20/50/100/200% 命中。
- 重排六个通用控件、文字和品牌位置，MOD 留出右边距；下部增加固定种子的多层笔触云朵 SVG。生成器 tools/make_bigsky_prototype.py 同步真实包与纯合成界面夹具，不改运行矩阵。
- MorphConvolver 长分区 FFT 按现有样本预算连续处理蝶形及索引反转，保留运算/累加次序与时序。32 任务（12 类固定/扫动加 4 类复测）输出 SHA-256 全相同，监测 new=0。仅采用第二组单核、无并行构建/宿主检查的八项复测：平均 0.317630 → 0.274803 ms/128 样本（48 kHz），减少 13.48%；非全 DAW 保证。第一组性能时间受短暂 UI 检查干扰，不作受控结论。证据 build/bigsky-review-performance/comparison.json。
- 完整 CTest 21/21（72.10 秒）、IR Python 43/43、精确卷积与实际包十二类型/快速切换通过。详见 docs/BigSky验收修正.md，build/bigsky-review-*.log 与 previews-tests/bigsky-review-final、bigsky-review-real。版本维持 0.70；同版本 release 更新结果见本轮末尾发布校验记录。声音原有已知差异继续保留，不称已通过音色验收。

- 用户要求推进到可由其验收的进度。本轮将经过测量的 IR Hybrid 冻结为真实运行包，版本由 release_manager 精确增加至 0.70；不把此前实验结果改写为音色已还原。release/Pedal-Lab-0.70 已发布，build/publish-0.70.log 校验通过；build/verify-release-0.70.json / .log 独立核验全部 384 文件的 SHA-256、清单完整性、BigSky 149 个清单文件/144 矩阵和 25 试听 WAV，并确认不含原插件或作者素材。
- 新增 Pedal Pack/BigSky/pack.json，稳定 ID 为 strymon-bigsky-ir，显示 BigSky IR Hybrid (Preview)，包内容版本 0.1.0。144 份四通道矩阵约 2.96 GiB，覆盖全部十二类型；仅六个通用控件和主旁路，专有参数保持默认。ir/bank.json 从 calibrated-mod-experiment 冻结，运行矩阵在 ir/matrices/，不引用 build。原插件、旧实验 IR、117 参数快照和 authoring 不进入导出包。
- tools/prepare_bigsky_candidate.py 可复现冻结/生成新试听输入/导出 A/B 音频；冻结不做额外声音拟合或延长尾音。运行 notes、docs/0.70BigSky试听验收.md 列出各类型参数语义、后台切换、Lite/Full 同引擎、有限长尾与动态近似。
- 修正首个 IR 加载期间改选导致正常取消被报错或删除节点的问题；缓存命中也检查取消。耗时文件读/FFT 不再持有全局缓存锁，完成后短锁共享不可变数据，各实例保留独立运行历史。NodeSnapshot 增加活动 IR 类型便于验证最新选择实际提交。
- 目视检查发现重新打开画布模式的编辑器可能初始空白，现构造完成后补做布局；真实包初始画布尺寸/Type 控件检查及最终截图通过。
- build/ctest-0.70.log 完整 21/21（101.76 秒）；build/ir-host-0.70.log 精确矩阵、缓存/冷加载取消、六采样率/可变块长、状态/复制/撤销和控件命中通过。build/stability-0.70.log 使用真实包，十二类有声有限、两轮快速类型改选后最新选择提交、UUID/槽位保留、受监测回调 new=0。旧 NAM 性能/交互夹具明确筛选原五个 hasParametric 包，库发现仍包含全部六包；IR 不进入 NAM 加载器。
- build/bigsky-acceptance-listening/ 为冻结声音后新生成的 36 秒合成拨弦/和弦/短音材料，12 份原插件输出与 12 份 C++ 输出。tools/check_bigsky_candidate.py 验证每份源插件全部 117 参数与独立默认快照一致、源延迟 32 样本移除、实际输出有限有声且 new=0。25 份试听 WAV 同对使用相同增益，无独立响度拟合。该材料未用于修改声音算法。
- **声音仍有明确未通过项**：本材料 Chorale 总能量约 +6.28 dB（明显偏响），其余十一类型约 -0.78 到 +1.37 dB，仅作为诊断。Chorale 动态、Shimmer 移调、Swell 再触发/弱尾、其他 Mod 及极端持久反馈尚未完整还原。保留这些问题和对照，不以候选交付或能量接近称为音色验收成功。用户验收应同时给出 DAW 使用与音色反馈；下一步优先处理其反馈与 Chorale 动态，而非新增其他单块。
- 版本与 VST3 元数据均为 0.70，实际 VST3 加载见 build/vst3-load-0.70.log。旧 0.69、0.59 按跨区间规则保留。下一对外交付只可按已实际发布基线再加 0.01；同一候选的验收前修正应先核对本次发布状态，不能重复 bump。
- 发布后以导出的 Pedal Pack 独立加载全部六包并恢复工程，build/runtime-exported-0.70.log 全部通过，证明 BigSky 运行不依赖制作目录的原插件/快照。交付 previews/bigsky-listening 为 A/B 试听，docs/0.70BigSky试听验收.md 为用户步骤。下一步等待用户 DAW/听感反馈，同时明确 Chorale 等音色偏差仍未解决；不要重复称本轮尚无真实交付。

下文 BigSky 开发记录按历史阶段保留；其中“无 pack.json / 仍为 0.69 / 不发布”等描述已由上述候选状态取代，不代表本轮最终运行包不存在。

### BigSky IR 单块：开发中，尚未交付

- 用户本轮明确指派 `Pedal Pack/BigSky/BigSky.vst3`，要求覆盖全部 12 种混响、连续通用旋钮，专有参数保持默认且不提供对应旋钮。此次授权覆盖下文“不自行新增单块”的一般约定。
- 已制作 `PedalPluginProbe` 与 `tools/analyse_bigsky_ir.py`，原插件为 1.2.0、117 参数。`build/bigsky-ir-verification/` 保存全部 12 种默认参数的立体声脉冲、持续音与复测。Swell 的纯 IR 对持续音能量低约 134 dB，其他调制/移调类型也不能按静态 FIR 等同原算法。
- 用户已明确选择 **IR 为主，允许少量算法补足动态效果**。继续该路线，不再询问相同决策；必须保留默认专有参数，并如实记录近似范围。
- `build/bigsky-ir-capture/` 及 `Pedal Pack/BigSky/ir/` 的 72 份旧文件只是实验数据，含错误 Nonlinear 专有参数映射、单声道折叠及尾音截断，不能直接交付。`pack.draft.json` 是非运行草稿，不作为已支持单块。
- 有缺陷的早期运行集成已撤下，保存在 `build/bigsky-development/`，不得直接恢复。此后重新实现的实验 IR 引擎已接入源码：四通道 2×2 立体声、共享历史的多点平滑、后台按类型加载、独立追加 `ir_type/mix` 宿主参数；旧四档 `mode` 及 NAM 参数身份保留。版本仍为 0.69，未发布 BigSky。
- 撤下后基线检查：Pack 28/28、发布策略 11/11、workspace/free-routing/pedal-interaction 3/3 通过，见 `build/bigsky-baseline-regression.log`。这些检查不构成新 IR 单块验收。
- 本轮已完成 144 份独立 L/R 的四通道矩阵、30 份前延迟校准、9 份 Swell MLS 周期响应与另 2 份 Swell MLS 前延迟校准。原始采集位于 `build/bigsky-matrix-capture/`、`bigsky-predelay-capture/`、`bigsky-swell-mls-grid/`、`bigsky-swell-mls-predelay/`。每份保留原插件全部参数快照，检查专有参数未动；旧 `--audit` 已禁用。
- **音频尚未达到正式交付标准**：已补采三份 Nonlinear 中等 Time/最大反馈（约 142.005 秒）及一份 Plate 最大 Decay/最低 Tone（约 127.999 秒），均达到原两段 -70 dB 安静窗口规则，与旧采集重合部分逐样本一致。原先 16 份未收敛非 Swell 长尾现剩 **12 份**（Cloud 3、Magneto 6、Nonlinear 3）；Magneto 最大反馈可持续/增长，不能只延长静态 IR。Swell 九份置信窗口仍另记为未识别完整尾音。见 `build/bigsky-extended-tail-merge.log`。
- Swell 已用持续反相载波叠加中央起音补测：纯侧信号不触发，中央起音会重置**两声道**渐入，短音结束后继续上升；不能解释为侧信号永久绕过包络。运行改为初始开放、中央起音触发、两级约 0.3 秒渐入。复杂演奏、后期再触发和微弱尾音仍待还原。前延迟中点 4486、末端 71991 样本；直接路径为 742 样本、左右约 1.675775 倍，从矩阵分离后不受前延迟/Mod 移动。
- MLS 置信窗口原先误伤直接脉冲，现先移出稳健识别的直接分量，再做湿响应投影和窗口，最后恢复直接脉冲；新数据为 `build/bigsky-swell-mls-windowed-preserved-v2/`。高 Decay/Tone 原始输入列污染最高约 7%，不能声称九份状态都是完美单脉冲。新 C++ 默认输出 `build/bigsky-smooth-default-final/`：Swell 持续音能量约 +0.17 dB、复音约 -2.1 dB、短噪声约 -3.8 dB；这些材料已参与调参，不再称最终留出验收集，能量匹配不等于声音匹配。
- Mod 原插件校准已采集 12 类型 × 0/0.5/1 共 36 份，见 `build/bigsky-mod-calibration/`。本轮补采六类型 × 五档 Mod 共 30 份新音高/不等左右电平记录，Cloud 与 Reflections 已采用下文校准配方，其他类型继续原近似。不能仅凭频谱宽度推定内部 LFO；Chorale 动态与 Shimmer 移调补充也未完成校准。
- 修正长尾旋钮按 FFT 块发生增益台阶：overlap-save 计算前后完整共享历史输出，逐样本交叉淡化。65001 样本孤立延迟回归最大跳变由 0.499968 降至约 3.052e-5；基本矩阵、八角点/环回误差在 1e-6 内。长尾参数还经过各分区淡化时间，不能宣称所有部分都在 30 ms 内响应；未增加音频卷积延迟。见 `build/bigsky-smooth-convolution-final.log`。
- 长卷积的 FFT/乘加分散到后续有余量的样本；八角点混合、长分区历史环回与直接 FIR 对照最大误差 `3.85e-9`，基本矩阵与保留尾音检查通过。按类型加载替代原一次加载全部频谱；旧 6.4 GB/46 秒结果不再代表当前实现。测得回调尖峰改善、平均开销增加，仍不能外推所有宿主实时性；与编译并行运行的 `bigsky-hybrid-render-separated` 耗时受干扰，不能作基准。
- `build/bigsky-integration-regression-final.log` 为 ir_convolution/pack_format/ir_pack_format/release_policy/workspace/free_routing/pedal_interaction 7/7；Python IR 格式（含原 NAM）40/40 通过。`build/bigsky-ir-host-final.log` 已通过独立立体声、直接路径/前延迟分离、同对象切换未缓存类型、六采样率和可变块长、双视图、Mode 四档、UUID/槽位/新参数保存、复制、撤销/重做、控件缩放命中和受监测回调分配检查。宿主尾音由实际活动路径上的 IR 长度相加，不再对多个串联混响统一硬编码 182 秒。
- BigSky 通用控件外观原型位于 `Pedal Pack/BigSky/visual/` 和 `authoring/`，只提供六个通用旋钮与主旁路。`build/bigsky-ui-fixture/` 使用合成 FIR，**不是 BigSky 声音**；其外观截图 `build/previews-tests/bigsky-common/ir-common-controls.png` 已目视检查，20/50/100/200% 控件命中通过。真实尺寸与视觉未验收，保持 prototype。
- 详细格式、采样工具、证据和剩余工作见 `docs/IR单块制作与BigSky进度.md`。最新开发 Bank 为 **`build/bigsky-bank.calibrated-mod-experiment.json`**：先生成 side-preserved Bank，合并四组补采得到 smooth-tail Bank，再由 `tools/validate_bigsky_modulation.py assemble` 选择通过诊断的调制配方。BigSky 目录没有 `pack.json`，release 未改动；不得把合成界面测试包或实验音频当作已交付单块。
- 当前保留的平滑引擎构建见 `build/bigsky-retained-smooth-build.log` / `bigsky-retained-final-link.log`，宿主专项见 `build/bigsky-retained-host-final.log`；七项回归 `build/bigsky-retained-integration-final.log` 为 7/7（33.16 秒），Python 格式检查 `build/bigsky-smooth-python-tests.log` 为 40/40。
- 全范围连续扫动的现有测量见 `build/bigsky-sweep-host-fp-final/`：12 类有限且有声、受监测 C++ new 为 0；128 样本块平均 0.626–2.460 ms，每类最大实测 2.834–25.655 ms。已使独立渲染器的微小浮点数处理与真实宿主一致；旧未设置模式的扫动耗时不可代表宿主。未固定核心，不能外推 DAW 保证；极长尾多点移动仍偏重。尝试过先聚合频谱系数，数值对照通过但未稳定提速，**已撤回**该实验。下一步继续处理连续参数成本及上述声音问题，不发布。
- **最新保留的计算改进**：`MorphConvolver::advance` 在每个样本原有工作预算内，连续处理相邻频点，减少逐频点调度与索引开销，保留各矩阵/分区累加顺序。`build/bigsky-span-sweep-final/` 对上述同输入、同控件轨迹、同浮点模式的十二类型输出**逐样本完全相同**，受监测 new 为 0，见 `build/bigsky-span-parity.json`。本次平均块耗时为 0.489–1.287 ms，但仍有最高约 9.219 ms 的单次观测；运行未固定核心，不宣称 DAW 实时保证或受控提速百分比。最终构建 `bigsky-span-build.log` / `bigsky-span-link.log`；宿主 `bigsky-span-host.log` 通过，七项回归 `bigsky-span-integration.log` 为 7/7（32.81 秒）。下一步优先 Mod/Chorale/Shimmer 声音校准、剩余持续反馈和 Swell 微弱尾音，以及快速类型切换压力，不要求用户此时验收。

- 本轮声音推进：新增 tools/fit_bigsky_modulation.py / validate_bigsky_modulation.py，冻结模型后另采六类型 × 五档 Mod 的 431/2389 Hz、不等左右电平材料，共 30 份原插件输出，所有专有参数仍默认。Cloud 与 Reflections 在四个非零档位均通过频段分布改善与电平筛选，采用每类型 modulation 配方；Mod 0 保持不变。Room、Hall、Spring 部分档位不通过，Plate 电平仍有约 -6 dB 偏差，均未采用拟合结果。不能把频谱诊断称为听感验收；材料已用于选择采用类型，不再是最终留出集。
- 当前最终证据：bigsky-calibrated-mod-build.log / bigsky-calibrated-mod-link.log；bigsky-calibrated-mod-host.log 专项通过（含校准 Mod 0、直接路径不移动及非法速率/曲线拒绝）；bigsky-calibrated-mod-integration.log 七项 7/7（31.18 秒）；bigsky-calibrated-mod-python.log 为 42/42。bigsky-calibrated-mod-bank-check.log 验证真实 Bank 与 144 矩阵的格式、完整性、有限值和 SHA-256，共 145 资产。十二类型 Mod 0 的 32 秒输出对改动前逐样本完全相同，见 bigsky-mod-zero-parity.json；两类型十任务的实际 C++ 对固定离线候选模型最大误差约 8.24e-6，回调受监测 new 为 0，见 bigsky-mod-engine-check.json。此处所有日志位于 build/；本轮声音渲染有并行任务，不用其时间值宣称性能变化。
- 新配方只控制湿声后置近似，独立直接路径与干声不变；Schema、Python/C++ 校验和制作文档同步。仍需解决其余调制/动态类型、持续反馈、Swell 弱尾、快速类型切换；版本/release 保持 0.69，无真实 pack.json，尚不请用户验收。

## 1. 接手基线

以文首的 0.84 正式交付和当前 Library 为基线。整板预设、撤销/重做等功能的使用与验证见下方代码与资料地图。

## 2. 单块当前状态

开源面板制作进度和公开推送状态以[开源发布清单](docs/开源发布清单.md)为准。离线 SPICE 状态见[待做单块清单](docs/待做单块清单.md)。

## 3. 用户要求：接手时不可改回去

- 正面端正俯视，禁止整体倾斜、旋转、剪切来制造立体感。木质板面继续保留；库、工具栏、线路仍保持各自区域风格。
- 壳体只放当前视图真实可见的硬件。不能添加软件 Trim、原始 NAM、采样快照或虚构旋钮。TCD 的内部 DIP 只保留模型/宿主/工程身份。
- 右键使用紧凑内嵌菜单，提供 **Bypass、Delete、Initialize**。只有采样单块提供 **Quality → Lite / Full**，混合选区批量切换品质仅作用于采样单块。型号替换通过库拖拽覆盖。
- 排序是插入，其他节点相对顺序不变。**拖动中不要动态重排**；不要做相邻互换。实例 ID、参数槽位和自动化对象不因排序而改变。
- 命中区域保持窄间隙；八槽及最小窗口也必须留得下目标。不要重新把整条线路框、节点本体、边框和电平区算成插入目标。
- 普通滚轮调参不能禁用。Ctrl＋滚轮缩放，所有硬件和拖拽坐标共用面板变换。
- 程序版本每次 **+0.01**，由 `version.json` 唯一管理。一个 0.10 区间只留最新交付；跨到 0.60 时保留最终 0.59。仅经新包完整验证后，由发布工具清理旧包。
- 例行修改、验证和项目内交付可继续推进，无需重复确认；缺必要资料时问具体缺项，并继续不受影响的工作。

## 4. 后续优先级

开源面板按用户指派推进，当前待做项查阅[开源发布清单](docs/开源发布清单.md)第二节。

## 5. 代码与资料地图

| 文件/目录 | 作用 |
| --- | --- |
| `Source/PluginEditor.cpp/.h` | 木质板面、缩放、拖拽目标、松手提交、线路和内嵌菜单 |
| `Source/PedalStompboxUI.cpp` | Pack 到实体/硬件绑定、统一面板变换、印刷层绘制 |
| `Source/PedalHardwareRenderer.cpp/.h` | 漆面与木纹缓存、不同旋钮/拨杆/踩钉/橡胶踏板/壳体细节 |
| `Source/PackLibrary.cpp/.h` | Pack/visual 读取及运行时校验 |
| `Source/PluginProcessor.*`、`PedalChain.*`、`ParametricPedal.*` | 参数、状态、执行图和模型；纯视觉精修通常不需修改 |
| `tools/pack_tool.py`、`tools/test_pack_tool.py` | 清单校验、源快照剔除、运行导出及回归 |
| `docs/pack-format/visual.schema.json` | visual v1 Schema；新增字段与 Python/C++ 校验同步 |
| `tools/make_panel_artwork.py` | 排版 JSON 与本地字体生成文字路径化 SVG；制作端依赖 fonttools，运行端不依赖字体 |
| `Pedal Pack/*/authoring` | 已精修三款的排版源与来源记录；不进运行包 |
| `docs/pack-format/*example.json` | 已有黑漆、粉体漆/橡胶、喷砂银面与硬件布局模板 |
| `tools/HostCheck.cpp` | 视觉、交互、全库和无源快照运行测试、真实编辑器预览 |
| `tools/release_manager.py` | 精确版本递增、交付校验与按区间保留 |

早期 `docs/单块视觉向量规格.md` 是历史分析，含过时建议；当前要求以 AGENTS、本文件、现行制作规范和流程为准。不要重新引入历史动态排序或额外 LED。

## 6. 构建、验证与交付操作

以下在项目根目录的 PowerShell 执行。先核对正式交付和 `version.json`，正式发布时只通过发布工具递增一次版本。只改计划文档时版本沿用当前值。

### 构建

常规入口：`./scripts/build.ps1`。本机可用工具：

```powershell
$cmakePath = 'C:/Program Files/Microsoft Visual Studio/18/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'
$ctestPath = 'C:/Program Files/Microsoft Visual Studio/18/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/ctest.exe'
$msbuildPath = 'C:/Program Files/Microsoft Visual Studio/18/Community/MSBuild/Current/Bin/MSBuild.exe'
$version = (Get-Content version.json -Raw | ConvertFrom-Json).version
& $cmakePath --build build --config Release --parallel 6 --target PedalHostCheck PedalLab_VST3 *> "build/build-$version.log"
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
```

version.json 变化会触发重新配置和版本资源生成。不要并发运行两套构建。若独立程序正在使用，不强行关闭用户程序：先构建完共享代码，再用独立输出目录生成交付 exe：

```powershell
$stageDirectory = Join-Path (Get-Location) "build/standalone-$version/"
New-Item -ItemType Directory -Force -Path $stageDirectory | Out-Null
& $msbuildPath build/PedalLab_Standalone.vcxproj /t:Build /p:Configuration=Release /p:Platform=x64 /p:BuildProjectReferences=false "/p:OutDir=$stageDirectory" /m:4 *> "build/build-$version-standalone.log"
if ($LASTEXITCODE -ne 0) { throw 'Standalone build failed' }
```

### 必要验证

```powershell
& $ctestPath --test-dir build -C Release --output-on-failure *> "build/ctest-$version.log"
if ($LASTEXITCODE -ne 0) { throw 'CTest failed' }
& 'build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe' --library 'Pedal Pack' "build/previews-$version/library" *> "build/host-library-$version.log"
if ($LASTEXITCODE -ne 0) { throw 'Library check failed' }
```

- 先为被改包执行 pack_tool validate，再导出到一个**尚不存在**的 `build/runtime-<版本>/<pack-id>`，用 HostCheck `--runtime <运行库根目录> <预览目录>` 验证无源快照时声音、外观和状态恢复。
- 用 `--visual <包目录> <预览目录>` 生成透明 1×/2× 预览；全库命令生成实际编辑器预览，均需目视检查。新增视觉家族应有合理断言及 CTest 覆盖。
- 纯视觉修改时，把模型 SHA-256 与参数 controls 对照上一交付，证明没有改变声音契约；确认隐藏控件仍保存/恢复。
- 测试日志必须由本轮构建新生成并检查退出码，不能拿旧版成功日志凑发布条件。通过后无新改动不要无意义反复跑全库/原始快照大测试。
- 自动验证不替代 DAW 人工复测。不擅自关闭 DAW 或修改系统插件安装目录；项目内构建、离线预览和检查可独立完成。

### 发布

```powershell
python tools/release_manager.py plan
python tools/release_manager.py publish --standalone "build/standalone-$version/Pedal Lab.exe"
if ($LASTEXITCODE -ne 0) { throw 'Publish failed' }
```

发布前更新 README、本版进度、标准流程/模板及此文件；Pack 内容变化更新 pack_version，与插件 +0.01 规则分开。不要覆盖旧输出、手工删 release、再复制一套同区间备份。发布工具校验 VST3 元数据、exe 版本、当前 CTest、运行包和 SHA-256 后，才清理被替代的交付。

当前机器 Python 有时打印 `Failed to find real location ...Python313...` 但仍正常执行，必须结合实际退出码和结果判断。脚本读写中文/Ö 文件名时显式使用 UTF-8；Windows 控制台 GBK 可能让直接打印中文/Ö 失败，可用 ensure_ascii=True 输出 JSON。不要为此更名真实型号目录。

## 7. 每个里程碑交付时更新这里

记录：实际版本、完成项、证据日志、未完成/已知边界、用户反馈是否已确认、下一步和缺失资料。保留当前基线的含义，不把未来阶段标为完成。

0.67 已完成画布编辑并验收；0.68 将 NAM 单块容量扩展到 16 个。0.69 推进整板预设 Quick Load 管理，下一阶段继续实现 MIDI 控制与映射，再实现统一状态诊断；不安排整板 A/B、场景切换、单块包或新效果器开发。

### 0.70 Hall 短 IR + FDN 原型（2026-11-15，未交付）

- 用户要求评估利用 BigSky 数字混响规律降低 IR 空间和 CPU；本轮只做实验，不修改正式 Bank、发布包或 `version.json`。
- 从 `archives/bigsky-matrix-capture.zip` 校验 Hall 九宫格矩阵，保留 4,096 样本（85.3 ms）短 IR，长尾由四频带 FDN 生成。九份矩阵由 175,149,480 字节降到 590,220 字节，减少 99.66%。
- 默认 Hall 的拟合版总能量相对完整 IR 为 +0.12 dB；50 ms 尾音包络相关系数 0.9984；实测均值 CPU 从 0.0774 ms/块降到 0.0408 ms/块，降低约 47.3%，两种路径均无回调分配。
- 目前仍有频带偏差：相对完整 IR 为低频 -1.04 dB、250 Hz–1 kHz +1.45 dB、1–5 kHz +1.42 dB、5–20 kHz +2.97 dB；6–12 秒尾音能量约 +2.03 dB。因此只认定为可复现原型，未达到替换正式 Bank 的音色验收标准。
- 实验目录 `build/hall-fdn-prototype/ab-20261115/` 已清理完整矩阵展开 WAV 和临时 `.f32`，保留短 IR、最终试听 WAV、模型/拟合/分析报告及轻量渲染报告。原始 ZIP 归档不动。
- 下一步：先试听 `full-ir.wav` 与 `short-ir-fdn.wav`；若继续推进，优先做频带交叉分频、早期反射/FDN 过渡窗和调制参数校准，再考虑接入插件。未通过音色验收前不得改正式 Bank 或发布版本。

### Behringer Centaur Overdrive 独立建模包（2026-11-22，预览交付）

- 新增 Pack **0.1.0**，稳定 ID `behringer-centaur-circuit`，项目 Library 位于 `Pedal Pack/Behringer Centaur Overdrive`；本地构建与校准证据位于 `build/centaur-circuit-0.1.0`。
- 依据公开的人马/Centaur 家族电路资料整理输入缓冲、清音混合、双运放增益、反并联软削波、有源 Treble/低频网络与输出缓冲的独立实时近似；电荷泵供电和器件级偏置未建模。Gain／Treble／Output 绑定 `gain / tone / aux1`，默认 5／5／5。运行包不携带原始 NAM。
- 使用用户临时参考素材目录下 5 份 Behringer Centaur NAM（Gain 0／2／5／7／10，Treble 5）在 48 kHz 离线拟合。相对基频中位绝对误差 3.66→3.18 dB；H3 4.53→5.19 dB，说明目前只完成初始电路校准，尚未达到全旋钮硬件等价。
- 构建、7 采样率 API/旁路/静音/自动化/衰减测试、pack_tool validate、无源运行包 HostCheck 均通过；面板为严格俯视 prototype，真实硬件/DAW A/B 待用户验收。
- 本轮没有递增 `version.json`，没有发布插件本体；Pack 版本独立为 0.1.0。下一步如继续，应优先补齐 Treble／Output 轴和留出 DI 验证，之后再按真机素材精修外观。

### Behringer Centaur 外观修订（2026-11-22）

- 按用户反馈重绘面板印刷层：图案改为可识别的半人马（人形躯干、马身、四条马腿、马头与尾巴），CENTAUR / OVERDRIVE 字标移到右上独立区域，避免与图案和踏钉重叠。
- Pack 仍为 0.1.0，仅更新 `visual/artwork.svg`、校验清单与本地预览；DSP、参数契约及 NAM 校准不变。
- 新视觉包通过 `pack_tool validate` 与 `PedalHostCheck --runtime`；预览证据为 `build/centaur-circuit-0.1.0-artwork-2/host-preview/behringer-centaur-circuit.png`。

### Behringer Centaur CPU 优化（2026-11-22）

- 在不改变声音契约的前提下优化音频热路径：内部 RC/削波状态由 double 改为 float，删除未使用的高通状态，减少每帧通道循环和重复类型转换；控制平滑、参数槽位、模型常量与面板均不变。
- 本机 48 kHz、10 秒双声道 ctypes 基准从 0.449% 实时负载降到 0.416%（约 7.5% 相对下降）；新旧输出 RMS 差约 3e-8，最大采样差约 3e-7。
- 7 采样率、旁路、静音、自动化、衰减等检查继续通过；pack validate 与 HostCheck 继续通过。运行包仍为 Pack 0.1.0，不递增插件版本。


### Xotic EP Booster 独立电路模型（2026-11-23）

- 新增 Pack **0.1.0**，稳定 ID `xotic-ep-booster-circuit`，项目 Library 为 `Pedal Pack/Xotic EP Booster [Circuit Model]`。Windows x64 ZIP、DSP、面板元数据和复现材料位于 `build/ep-booster-circuit-0.1.0`。插件正式版本仍为 **0.78**，未改 `version.json`，未发布 `release`。
- 网上资料取 Aion FX 的 EP Booster V2 追线文档、Xotic 公开 EP Booster 资料以及公开构建资料作拓扑依据：JFET 共源增益、源极旁路 Boost、Bass/Flat 高频网络、发射极跟随器和输出缓冲。公开资料不能确认用户采集对应的具体 PCB 修订，故标为 prototype，不宣称器件级等价。
- 本地 `临时参考素材/EP Booster` 八份 48 kHz NAM（Unity/9 点/Noon/3 点 × Bass/Flat）已逐字节哈希，渲染探针并写入 `comparison.json`；八份源 NAM 不进运行包。当前初始电路基线的测试集基频中位误差约 4.33–7.40 dB，H2 约 2.98–8.43 dB，H3 约 10.29–23.57 dB，说明还未达到真机等价，仅完成首轮校准基线。
- 初版面板误将机内 Bass DIP 放到正面，已由 0.1.1 外观修订纠正。`pack_tool validate` 与运行包封装通过。ZIP SHA-256 待重新读取（Windows 进程仍持有该 ZIP 时无法读取）。
- 已知边界：资料版本/供电/录音链未完全识别，DSP 是实时电路近似；校准脚本当前保留探针和比较流程，下一步应先补全参数拟合（尤其电平、输出头间和高次谐波），再做真机/DAW A/B。不要把本轮作为插件正式发布或用户已验收。

### Xotic EP Booster 校准修订（2026-11-23）

- 更正上一条：原始比较脚本曾把扁平化探针错误拆成左右声道，前一版误差数字不能采信。现已改为同一完整单声道探针复制到左右声道，并重新生成比较结果。
- 完成一轮有效参数拟合，重新编译运行 DSP。当前留出组合的基频中位误差约 0.04–1.84 dB，H2 约 0.83–5.72 dB，H3 约 5.10–8.19 dB，RMS 约 0.01–1.85 dB。H3 仍显示模型和采集链存在差异，但已不再使用前一版错误测量结果。
- 运行包重新通过 `pack_tool validate`，验证库更新为 `build/ep-booster-circuit-0.1.0/verified-library/Xotic EP Booster [Circuit Model]`，项目 Library 已同步最新 DSP 与校验文件。插件正式版本仍为 0.78，未发布 `release`。
- 仍需真机或 DAW A/B 后才可称为用户验收；当前 Pack 是完成了首轮有效校准的 preview，不把公开追线资料等同于目标硬件的完整维修图。

### 电路图公开来源检索（2026-11-23）

- `本地参考图纸` 下已按 EarthQuaker Devices、Origin Effects、Walrus Audio 保存检索索引。The Warden 和 Dunes 有第三方原理图来源。Cali76 仅核实到未完成的追线线索。Ledges、Fathom、Slö 未找到可核实的公开原理图。
- 自动审批服务在联网下载时返回 404，图纸文件未落地，索引保留了原始来源。后续下载后核对文件可打开及对应修订。



### The Warden 仿真实验历史（2026-11-24）

先对用户图纸可见的 Tone、固定 LDR 与增益反馈支路做分段 AC；该结果不是最终 DSP 的完整频响。随后用第三方 Delegate 第 3 页补齐检波、LED、LDR 和输出，完成闭环瞬态。该参考图不等同于已确认原厂修订；光敏参数和器件模型为估值，电荷泵纹波未建模。0.1.1 已用闭环结果拟合并留出验证。实验摘要、假设和对照数据已移至 [最终校准归档](docs/maintenance/The-Warden-0.1.1/README.md)，临时网表和波形不再保留。
