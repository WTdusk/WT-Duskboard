# Walrus Audio Slö [DSP Model] 0.1.0

2026-11-28。稳定 ID `walrus-slo-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.80，`version.json` 未改动）。

## 算法架构与开源出处

实时 DSP（[SloDSP.cpp](../../../pack-development/walrus-slo-dsp/SloDSP.cpp)）采用纯 C++17 从零实现（无 GPL 代码混入），核心立体声 8 字形调制环境混响 Tank 拓扑参考 Jon Dattorro（JAES 1997）与 Faust `reverbs.lib` `jpverb`（**MIT License**，作者 Julian Parker、Till Bovermann，上游 https://github.com/grame-cncm/faustlibraries/blob/master/reverbs.lib），并在 `SloDSP.cpp`、`LICENSE`、`pack.json` 与 `Description.txt` 四处完整署名。

- **三档核心纹理模式（`mode`：`Dark` / `Rise` / `Dream`）与 `X`（`aux1`）**：
  - `Dark`：在混响输入与反馈环路中注入双窗口 Hann 交叉淡入淡出 `-1 octave`（`-12 st`）下八度移调声部（附后置低通/高通调理，避免浑浊），`X` 控制下八度音量。
  - `Rise`：立体声包络跟随自动渐入（Auto-Swell）环境混响，平滑消除拨弦瞬态并生成 S 曲线弓弦/铺底渐强，`X` 控制渐入时间（`0.15 s–3.2 s`）。
  - `Dream`：带有 `Sustain` 冻结锁存（Latch）与立体声湿声颤音（Vibrato）的环境铺底混响；开启 `Sustain` 后静音新输入注入并将 Tank 反馈锁定于近单位增益维持铺底，`X` 控制铺底颤音深度。
- **三种调制波形（`param2`：`Mod Shape`，`0=Sine / 1=Warp / 2=Sink`）**：支持对称正弦（`Sine`）、非对称黑胶上翘（`Warp`）与非对称摇把下沉（`Sink`），配合 `Depth`（`aux2`）与自适应音乐速率耦合。
- **Filter（`tone`）、Mix（`mix`）、Sustain（`param1`）与旁路尾音**：Filter 同时控制 Tank 阻尼与后置湿声亮度（`450 Hz–11.5 kHz`）；Mix 为等功率干湿混合（100% 全湿）；旁路时干声直通且既有混响尾音自然衰减。

## 硬件外观与控件映射

依据用户提供的 Walrus Audio Slö 实机正面照构建严格俯视 `cast` 压铸外观（`66 × 121 × 38 mm`，`bevel_mm = 2.6`，`finish = powder`，`knob_style = fluted`，深钴蓝漆面 `#121f82/#0b1460` 与冰蓝平涂丝印 `#b8d6ea`）：
- 正面真实控件：上排 `Decay`（`gain`）、`Filter`（`tone`）、`Mix`（`mix`）；中排 `X`（`aux1`）、中央三档拨杆 `Mode`（`mode`，`toggle3`，左侧 `dark/rise/dream`，右侧 `sine/warp/sink`）、`Depth`（`aux2`）；下排左侧暖白状态灯（带黑色灯座环）与镀铬 `bypass` 踏钉、右侧镀铬 `sustain` 开关（`param1`，`toggle`）。
- 印刷层完整路径化还原标志性冰蓝月牙与陨石坑、星空点阵、月弧双人剪影、水面反射弧线、Walrus Audio 徽章与 `SLÖ` 字样（无运行字体依赖）。
- 副层 `Mod Shape`（`param2`，`0–2` 映射 `Sine/Warp/Sink`）作为宿主自动化参数保留，不在正面增设虚构控件。

## 验证与交付

- `pack_tool.py validate`、`package` 与 31 项 `test_pack_tool.py` 单测通过（`PASS walrus-slo-dsp: 6 runtime assets`）。
- `check_dsp.py` 通过：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、`Dark`/`Rise`/`Dream` 三模式区分度、`Dark` 下八度能量验证（`0.0111 -> 0.1725`）、`Dream Latch` 延音维持与旁路尾音。48 kHz 立体声 128 帧本机单核中位 `49.50 µs`、P95 `58.30 µs`（占 `2666.67 µs` 预算 `1.86%`）。
- `PedalHostCheck --panel`（4 档缩放命中）、`PedalHostCheck --runtime` 隔离运行时与 `PedalHostCheck --library "Pedal Pack"` 全库 46 包回归全部通过。
- 独立 ZIP 位于 [Walrus-Audio-Slo-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/Walrus-Audio-Slo-DSP-0.1.0-Preview/Walrus-Audio-Slo-DSP-0.1.0-Preview-Windows-x64.zip)（SHA-256 `8a18b35d857cf6b3a567454b049b0034b0d2a4a330fc21bfab0ae4b7f07596ff`），与 `Pedal Pack/Walrus Audio Slö [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。

## 0.1.1 视觉修正（2026-11-28）

- 修正中央 `Mode` 三档拨杆（`toggle3`）偏小且向左偏移的问题：补偿公共 `toggle3` 渲染器在控件左侧 45% 绘制拨杆的几何特性（`size = 21.5 / 66`，中心右移 `0.275 × 21.5 mm`），使金属拨杆直径达到约 `9.7 mm` 且精确居中于面板 `33.0 mm` 中轴，左右 `dark/rise/dream` 与 `sine/warp/sink` 丝印完全对称。
- 重新通过 `pack_tool.py validate`、`PedalHostCheck --panel`（4 档缩放命中）与 `--runtime` 隔离运行时检验。最新独立 ZIP 位于 [Walrus-Audio-Slo-DSP-0.1.1-Preview-Windows-x64.zip](../../../release/Packs/Walrus-Audio-Slo-DSP-0.1.1-Preview/Walrus-Audio-Slo-DSP-0.1.1-Preview-Windows-x64.zip)（SHA-256 `a744da73a452fa7185c665de3bbd807d6e1eaa3dafc220a68053939f9aaada58`），与项目 Library 八文件逐字节一致。
