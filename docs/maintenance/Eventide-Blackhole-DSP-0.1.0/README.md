# Eventide Blackhole [DSP Model] 0.1.0

2026-11-28。稳定 ID `eventide-blackhole-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.79，`version.json` 未改动）。

## 算法架构与开源出处

实时 DSP（[BlackholeDSP.cpp](../../../pack-development/eventide-blackhole-dsp/BlackholeDSP.cpp)）采用纯 C++17 独立实现，核心调制 FDN 拓扑改编自 Faust `reverbs.lib` 的 `greyhole` 算法（**MIT License**，作者 Julian Parker、Till Bovermann，上游 https://github.com/grame-cncm/faustlibraries/blob/master/reverbs.lib），并在 `BlackholeDSP.cpp`、`LICENSE`、`pack.json` 与 `Description.txt` 四处完整署名。

- **12 级立体声旋转扩散级联**：3 组 × 4 级正交 90° 旋转全通扩散器（素数延迟线，`Size` 缩放 `0.45×–2.45×`），配合交替扩散角符号。
- **双向 Gravity（`gain`，`-100%..+100%`）**：正值进入致密指数衰减宇宙混响区；负值进入低扩散角延迟堆积区并混入 12 抽头反转指数斜坡簇，呈现标志性逆重力渐强（Inverse Gravity）效果。
- **长调制立体声反馈延迟线**：正交 `sin/cos` LFO 调制长延迟（`60 ms–920 ms`，`param2` 调制深度 `Mod Depth` 对应硬件第二层功能），配合 `Feedback`（`aux1`）与柔和防爆顶限幅。
- **双段 Lo / Hi 架式均衡（`tone` / `param1`）**：±9 dB（280 Hz / 3.2 kHz）独立低/高架式滤波。
- **Freeze（`sw1`）与旁路尾音**：开启 Freeze 后平滑静音输入注入并将反馈锁定于近单位增益维持冻结音景；旁路时干声直通且既有混响尾音自然衰减。

## 硬件外观与控件映射

依据用户提供的 Eventide Blackhole 实机三视图构建纯俯视 `cast` 压铸外观（`102 × 108 × 43 mm`，`bevel_mm = 2.8`，`finish = bead`，`knob_style = knurled`）：
- 正面真实控件：上排 `Mix`（`mix`）、`Gravity`（`gain`）、`Feedback`（`aux1`）；中排 `Size`（`aux2`）、`Lo`（`tone`）、`Hi`（`param1`）；右下 `FREEZE`（`sw1`）与左下 `ACTIVE` 踩钉/红色指示灯；印刷层还原左侧 5 颗 Preset LED 梯柱、右上副层按键、中央黑洞暗盘及 `BLACKHOLE` / `Eventide` 丝印。
- 第二层参数 `Mod Depth`（`param2`）作为宿主自动化参数保留，不在正面增设虚构第七颗旋钮。

## 验证与交付

- `pack_tool.py validate` 与 `package` 通过（`PASS eventide-blackhole-dsp: 6 runtime assets`）。
- `check_dsp.py` 通过：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、正/逆 Gravity 差异、Freeze 维持与旁路尾音。48 kHz 立体声 128 帧本机单核中位 `43.60 µs`、P95 `46.91 µs`（占 `2666.67 µs` 预算 `1.64%`）。
- `PedalHostCheck --runtime` 隔离运行时与 `PedalHostCheck --library "Pedal Pack"` 全库回归通过。
- 独立 ZIP 位于 [Eventide-Blackhole-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/Eventide-Blackhole-DSP-0.1.0-Preview/Eventide-Blackhole-DSP-0.1.0-Preview-Windows-x64.zip)（SHA-256 `52ef1f06831fe01b6fc0aa388af6772490296d0c2c8193f6d508c1ced402bb94`），与 `Pedal Pack/Eventide Blackhole [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。
