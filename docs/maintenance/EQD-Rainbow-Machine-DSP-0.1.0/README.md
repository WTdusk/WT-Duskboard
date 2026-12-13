# EarthQuaker Devices Rainbow Machine [DSP Model] 0.1.0

2026-11-28。稳定 ID `eqd-rainbow-machine-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.80，`version.json` 未改动）。

## 算法架构与开源出处

实时 DSP（[RainbowMachineDSP.cpp](../../../pack-development/eqd-rainbow-machine-dsp/RainbowMachineDSP.cpp)）采用纯 C++17 从零实现（无 GPL 代码混入），FV-1 风格粗延迟 + 双窗重叠移调 + 再生反馈拓扑参考 SpinCAD Designer 社区参考 `choir-saw.spn`（fv1-programs archive，上游 https://github.com/mstratman/fv1-programs），并在 `RainbowMachineDSP.cpp`、`LICENSE`、`pack.json` 与 `Description.txt` 四处完整署名。

- **七项正面完整控件（占用原生 ABI v1 7/8 槽位）**：
  - `Primary`（`mix`，`0–100%`，默认 `55%`）：在模拟直通单位增益干声上混合主移调湿声电平（约 2 点方向单位增益，继续顺时针轻度激励）。
  - `Pitch`（`param1`，`0–100%`，默认 `50%`）：复音双窗 Hann 移调，逆时针 `-5 st`（下四度）→ 12 点 `0 st`（同度 + 细微正交立体声合唱微失谐）→ 顺时针 `+4 st`（上大三度）。
  - `Secondary`（`aux1`，`0–100%`，默认 `50%`）：串联在主移调之后的副八度移调；12 点关闭，逆时针混入 `-1 Octave`，顺时针混入 `+1 Octave`。
  - `Magic`（`gain`，`0–100%`，默认 `45%`）与 `Magic Switch`（`param2`，`Off / Magic`）：开启时接通主/副移调至 `Tracking` 延迟线的立体声交叉再生回路（配软限幅与隔直），产生标志性的音高爬升/俯冲回授与自激震荡。
  - `Tone`（`tone`，`0–100%`，默认 `75%`）：2 阶低通高频衰减（`450 Hz – 16 kHz`），同时塑造湿声与 Magic 反馈回路亮度。
  - `Tracking`（`aux2`，`0–100%`，默认 `65%`）：控制干湿声之间的滞后延迟（顺时针紧贴 `~18 ms`，逆时针长尾 `~320 ms`），搭配正交立体声 LFO 合唱调制与旁路尾音。

## 硬件外观与兼容边界

依据用户提供的 EarthQuaker Devices Rainbow Machine V2 实机正面照构建严格俯视 `cast` 压铸外观（`93 × 118 × 38 mm`，`bevel_mm = 2.6`，`finish = powder`，`knob_style = fluted`，亮洋红粉漆面 `#f25aa2/#df3e8b`、白色圆角上半面板与白色棱纹旋钮）：
- 正面 3×2 白色棱纹旋钮配双层粉色同心环：`Primary`、`Pitch`、`Secondary`（上排，粉字白底）；`Magic`、`Tone`、`Tracking`（下排，白字厚粉描边叠加在粉白同心彩虹拱纹之上）。
- 下排：左侧黑灯座晶白 LED + `Magic` 开关（`param2`）；右侧黑灯座暖白 LED + 镀铬 `Activate` 踩钉。
- 印刷层路径化还原顶部 `▲ / 9V 极性 / ▼`、左侧竖排 `EXP`、粉白同心彩虹、卷曲装饰体 `Rainbow Machine` 与 `EarthQuakerDevices` 字样（无运行字体依赖）。
- **兼容边界**：当前插件本体（0.80）尚无独立第二镀铬踩钉硬件样式，左下角 `Magic` 开关暂复用 `toggle` 样式（功能完整可交互），待插件本体后续扩展双镀铬踩钉后升级外观。

## 验证与交付

- `pack_tool.py validate`、`package` 与 31 项 `test_pack_tool.py` 单测通过（`PASS eqd-rainbow-machine-dsp: 6 runtime assets`）。
- `check_dsp.py` 通过：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、Primary `Pitch`（`-4th` 至 `+3rd`）移调、Secondary `-1/+1` 八度移调、Magic 开关再生对比与稳定性、Tracking 顺/逆时针延迟跨度与旁路尾音。48 kHz 立体声 128 帧 Magic ON 最重负载本机单核中位 `37.90 µs`、P95 `41.31 µs`（占 `2666.67 µs` 预算 `1.42%`）。
- `PedalHostCheck --panel`（4 档缩放命中）、`PedalHostCheck --runtime` 隔离运行时与 `PedalHostCheck --library "Pedal Pack"` 全库 50 包回归通过。
- 独立 ZIP 位于 [EQD-Rainbow-Machine-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/EQD-Rainbow-Machine-DSP-0.1.0-Preview/EQD-Rainbow-Machine-DSP-0.1.0-Preview-Windows-x64.zip)（SHA-256 `11b4323c3975528854909092cd61b02db78e8b1c7ba7ebe961ab9fc0305cdcc8`），与 `Pedal Pack/EarthQuaker Devices Rainbow Machine [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。
