# Walrus Audio ARP-87 [DSP Model] 0.1.0

2026-11-28。稳定 ID `walrus-arp87-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.80，`version.json` 未改动）。

## 算法架构与开源出处

实时 DSP（[Arp87DSP.cpp](../../../pack-development/walrus-arp87-dsp/Arp87DSP.cpp)）采用纯 C++17 从零实现（无 GPL 代码混入），立体声调制多算法延迟拓扑参考 Audiofab FV-1 SpinASM `Modulated_Eight_Tap_Delay.spn`（fv1-programs archive）与 bkshepherd DaisySeedProjects `multi_delay_module.cpp`（**MIT License**，上游 https://github.com/bkshepherd/DaisySeedProjects），并在 `Arp87DSP.cpp`、`LICENSE`、`pack.json` 与 `Description.txt` 四处完整署名。

- **四档延迟程序（`Program` / `mode`：`D` Digital / `A` Analog / `L` Lo-Fi / `S` Slap）与 `X`（`aux1`）**：
  - `Digital`（`0`）：通透宽频响立体声数字延迟，`X` 控制正交正弦 LFO 立体声合唱调制深度（`0–±3.2 ms`）。
  - `Analog`（`1`）：复古 BBD 模拟延迟，反馈回路内置双极点高频滚降、`~460 Hz` 温暖中频体量与压扩器风格软饱和，`X` 控制厚重正交调制深度（`0–±4.6 ms`）。
  - `Lo-Fi`（`2`）：复古劣化延迟，`X` 将 2 阶带通滤波从宽带温暖（`95–6800 Hz`）平滑收窄至 AM 收音机/电话筒质感（`551–1768 Hz`），并联动磁带软削波与双频 Wow/Flutter 抖晃。
  - `Slap`（`3`）：紧凑短回声（`45–155 ms` 区间，随 `Tempo` 与 `Ratio` 精细缩放），叠加 `0.5×` 轻辅抽头增加回弹脆度与高通清底，`X` 控制轻度短调制。
- **四档节拍分频（`Ratio` / `param1`：`1/4` / `Dotted 1/8` / `1/8` / `Triplet`）**：对应 `1.0× / 0.75× / 0.50× / 0.333×` 四分音符基准时间。
- **Level（`mix`）、Dampen（`tone`）、Repeats（`gain`）、Tap（`param2`）、Tempo（`param3`）与旁路尾音**：
  - 模拟干声直通并联，`Level` 控制湿声电平（`0` 至 `1.15×`）；`Dampen` 对数扫频控制反馈/湿声低通截止；`Repeats` 结合软限幅支持至自激边缘；
  - 右下角 `Tap` 踩钉支持点击边沿间隔测速（`150–1550 ms` 实时锁定基准四分音符）；`Tempo`（`40–240 BPM`，默认 `120 BPM`）作为宿主自动化参数保留，不虚构正面旋钮；
  - 旁路时切断新信号注入并保留既有延迟尾音自然衰减。

## 硬件外观与兼容边界

依据用户提供的 Walrus Audio ARP-87 实机正面照构建严格俯视 `cast` 压铸外观（`66 × 121 × 38 mm`，`bevel_mm = 2.6`，`finish = powder`，`knob_style = fluted`，深太空炭灰漆面 `#383b3e/#232528` 与浅月白丝印 `#e4e8e5`）：
- 正面真实控件：上排 `Level`（`mix`）、`Dampen`（`tone`）、`Repeats`（`gain`）；中排 `Ratio`（`param1`，4 档离散 `rotary`，`230°–490°`，四角音符支持点击切档）、`X`（`aux1`）、`Program`（`mode`，4 档离散 `rotary`，`230°–490°`，四角 `D/A/L/S` 支持点击切档）；下排左右黑灯座暖黄 LED、左镀铬 `bypass` 踩钉、右 `tap` 开关（`param2`）。
- 印刷层路径化还原顶部 `△/▽` 接口标记、右上方径向明暗渐变与细密蚀刻线巨型行星、左下小弯月、星空点阵、复古科幻星际战舰、Walrus Audio 徽章与 `ARP-87` 字样（无运行字体依赖）。
- **兼容边界**：当前插件本体（0.80）`hardware` 控件仅支持 `default`/`slide`/`toggle`/`rotary`/`toggle3` 五种样式，尚无独立第二镀铬踩钉样式，故右下角 `Tap` 暂复用 `toggle`（与 Fathom/Slö 一致），待插件本体后续扩展后再升级外观。

## 验证与交付

- `pack_tool.py validate`、`package` 与 31 项 `test_pack_tool.py` 单测通过（`PASS walrus-arp87-dsp: 6 runtime assets`）。
- `check_dsp.py` 通过：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、Digital/Analog/Lo-Fi/Slap 四程序区分度、4 档 Ratio 精确时序（`120 BPM` 下 `500 / 375 / 250 / 166.7 ms`）、Tap 边沿测速（`300.3 ms`）与旁路尾音。48 kHz 立体声 128 帧 Lo-Fi 最重负载本机单核中位 `36.05 µs`、P95 `38.60 µs`（占 `2666.67 µs` 预算 `1.35%`）。
- `PedalHostCheck --panel`（4 档缩放命中）、`PedalHostCheck --runtime` 隔离运行时与 `PedalHostCheck --library "Pedal Pack"` 全库回归通过。
- 独立 ZIP 位于 [Walrus-Audio-ARP-87-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/Walrus-Audio-ARP-87-DSP-0.1.0-Preview/Walrus-Audio-ARP-87-DSP-0.1.0-Preview-Windows-x64.zip)（SHA-256 `d3b19cc767a9997f7caaf580a3e30a6270d277645710462471e601e3a3b08742`），与 `Pedal Pack/Walrus Audio ARP-87 [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。
