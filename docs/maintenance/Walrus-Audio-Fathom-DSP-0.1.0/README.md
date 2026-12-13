# Walrus Audio Fathom [DSP Model] 0.1.0

2026-11-28。稳定 ID `walrus-fathom-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.80，`version.json` 未改动）。

## 算法架构与开源出处

实时 DSP（[FathomDSP.cpp](../../../pack-development/walrus-fathom-dsp/FathomDSP.cpp)）采用纯 C++17 从零实现（无 GPL 代码混入），核心立体声 8 字形调制混响 Tank 拓扑参考 Jon Dattorro（JAES 1997）与 Faust `reverbs.lib` `dattorro_rev`/`jpverb`（**MIT / STK-4.3 License**，上游 https://github.com/grame-cncm/faustlibraries/blob/master/reverbs.lib），并在 `FathomDSP.cpp`、`LICENSE`、`pack.json` 与 `Description.txt` 四处完整署名。

- **四档混响程序（`Program` / `mode`：`H` Hall / `P` Plate / `L` Lo-Fi / `S` Sonar）与 `X`（`aux1`）**：
  - `Hall`（`0`）：开阔大厅尺寸比例（`1.00×`），`X` 控制 `0–120 ms` 可变 Pre-Delay。
  - `Plate`（`1`）：致密明亮录音室板式混响（`0.68×` 尺寸缩放、更高扩散与更明亮阻尼基线），`X` 控制 `0–120 ms` 可变 Pre-Delay。
  - `Lo-Fi`（`2`）：复古滤波混响（`0.78×`），wet 通路内置 2 阶可变带宽带通滤波与柔和磁带饱和，`X` 将带宽从窄带 AM 收音机（`520–1900 Hz`）平滑展开至宽带温暖混响（`110–7800 Hz`）。
  - `Sonar`（`3`）：标志性双八度 Shimmer（`1.08×`），内置两路独立双窗口 Hann 交叉淡入淡出移调器（`-1 octave` 与 `+1 octave`）反馈注入混响 Tank，`X` 从纯 `-1 oct`（0%）平滑过渡到双八度均衡（50%）直至纯 `+1 oct`（100%）。
- **三档调制拨杆（`Mod` / `param1`：`Hi` / `Med` / `Lo`）**：调节 Tank 内双 LFO 调制深度与速率。
- **Dampen（`tone`）、Mix（`mix`）、Sustain（`param2`）与旁路尾音**：Dampen 控制高频阻尼与湿声亮度（`500 Hz–13 kHz`）；Mix 为等功率干湿混合（100% 全湿）；Sustain 平滑将反馈推向近无限延音；旁路时干声直通且既有混响尾音自然衰减。

## 硬件外观与控件映射

依据用户提供的 Walrus Audio Fathom 实机正面照构建严格俯视 `cast` 压铸外观（`66 × 121 × 38 mm`，`bevel_mm = 2.6`，`finish = powder`，`knob_style = fluted`，深海蓝绿漆面 `#0e5d77/#084459` 与浅海沫平涂丝印 `#cde2dc`）：
- 正面真实控件：上排 `Decay`（`gain`）、`Dampen`（`tone`）、`Mix`（`mix`）；中排 `X`（`aux1`）、中央居中三档拨杆 `Mod`（`param1`，`toggle3`，左侧 `HI/MED/LO`）、右侧四档离散旋转开关 `Program`（`mode`，`rotary`，`230°–490°`，四角 `H/P/L/S` 支持直接点击切档）；下排左侧暖黄状态灯（带黑灯座环）与镀铬 `bypass` 踏钉、右侧镀铬 `sustain` 开关（`param2`，`toggle`）。
- 印刷层路径化还原深海潜水器/ROV、双探照灯光束、海底礁石剪影、顶边 `▲/▼` 接口标记、Walrus Audio 徽章与 `FATHOM` 字样（无运行字体依赖）。

## 验证与交付

- `pack_tool.py validate`、`package` 与 31 项 `test_pack_tool.py` 单测通过（`PASS walrus-fathom-dsp: 6 runtime assets`）。
- `check_dsp.py` 通过：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、Hall/Plate/Lo-Fi/Sonar 四程序区分度、Sonar 双八度（`X=0` `-1 oct`/`+1 oct` 比 `0.070/0.001`，`X=1` 比 `0.007/0.130`）、Sustain 延音维持与旁路尾音。48 kHz 立体声 128 帧 Sonar 最重负载本机单核中位 `56.10 µs`、P95 `61.00 µs`（占 `2666.67 µs` 预算 `2.10%`）。
- `PedalHostCheck --panel`（4 档缩放命中）、`PedalHostCheck --runtime` 隔离运行时与 `PedalHostCheck --library "Pedal Pack"` 全库回归全部通过。
- 独立 ZIP 位于 [Walrus-Audio-Fathom-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/Walrus-Audio-Fathom-DSP-0.1.0-Preview/Walrus-Audio-Fathom-DSP-0.1.0-Preview-Windows-x64.zip)（SHA-256 `a215b001bea560f966843bc45979af2d2eee694544551ca1d61042dd41fbf6a4`），与 `Pedal Pack/Walrus Audio Fathom [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。

## 0.1.1 涂装重绘（2026-11-28）

- 依据用户反馈重绘正面深海潜水艇与探照灯画面：细化圆顶驾驶舱、前置圆形观察窗、顶部观察塔/潜望镜及双侧探照灯推进舱；用三层渐变质感平涂光锥、发散光线与水中微粒呈现水下探照灯光束；将两侧生硬折线礁石替换为柔和曲线海底烟雾云纹与水流细线。
- 重新通过 `pack_tool.py validate`、`PedalHostCheck --panel`（4 档缩放命中）与 `--runtime` 隔离运行时检查。最新独立 ZIP 位于 [Walrus-Audio-Fathom-DSP-0.1.1-Preview-Windows-x64.zip](../../../release/Packs/Walrus-Audio-Fathom-DSP-0.1.1-Preview/Walrus-Audio-Fathom-DSP-0.1.1-Preview-Windows-x64.zip)（SHA-256 `248afa4f8024e702b526d0266c96283cc550159e17f2ad3bd562fe7f7220d1e0`），与项目 Library 八文件逐字节一致。
