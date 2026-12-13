# Walrus Audio Fable [DSP Model] 0.1.0

2026-11-28。稳定 ID `walrus-fable-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.80，`version.json` 未改动）。

## 算法架构与开源出处

实时 DSP（[FableDSP.cpp](../../../pack-development/walrus-fable-dsp/FableDSP.cpp)）采用纯 C++17 从零实现（无 GPL 代码混入），双级串联延迟 + 立体声颗粒合成与嵌套反馈拓扑参考 bkshepherd DaisySeedProjects `granulardelay_module.cpp` & `Delays/delayline_revoct.h`（**MIT License**，上游 https://github.com/bkshepherd/DaisySeedProjects）及 Mutable Instruments `clouds`/`beads` 颗粒合成理念（**MIT License**，上游 https://github.com/pichenettes/eurorack），并在 `FableDSP.cpp`、`LICENSE`、`pack.json` 与 `Description.txt` 四处完整署名。

- **五档程序（`Program` / `param3`：`I`–`V` 离散 5 档旋转开关）**：
  - `I: Reverse`（`0`）：双窗 Hann 交叉淡变反转延迟串联 4 声部立体声反转颗粒（`speed = -1.0`），结合 `Feedback`/`Regen` 嵌套回授形成回文翻转声景。
  - `II: Octave Up`（`1`）：清晰立体声正向调制延迟串联 `+1 Octave`（`speed = +2.0`）4 声部立体声颗粒与柔和上八度高频阻尼，产生天使般向上瀑布流。
  - `III: Octave Down`（`2`）：复古 BBD 温暖低通与非对称软饱和模拟延迟串联 `-1 Octave`（`speed = +0.5`）4 声部立体声颗粒，形成深沉大提琴/地下低频铺底。
  - `IV: Multi-Tap`（`3`）：多抽头颗粒云串联多抽头颗粒扩散（附加立体声全通柔和弥散），构建有机颗粒混响（Grain-Verb）空间。
  - `V: Random Pitch`（`4`）：正向延迟串联随机音高颗粒（按音阶/泛音比例池 `{0.5, 0.75, 1.0, 1.25, 1.5, 2.0, -1.0}` 确定性采样），`X` 同时缩放颗粒尺寸与音高散射密度。
- **全 8 槽位正面参数与旁路尾音**：
  - `Feedback`（`gain`）控制第一级延迟反馈，`Regen`（`aux1`）控制第二级颗粒再生并联动外环交叉反馈；
  - `Mod`（`aux2`）控制正交立体声 LFO 调制深度，`Mix`（`mix`）控制等功率干湿混合；
  - `X`（`param1`）控制颗粒窗口长度（逆时针 `~230 ms` 平滑绵长，顺时针 `~28 ms` 短促切碎），`Time`（`param2`）对数控制延迟时间/颗粒缓冲跨度（`80–1150 ms`）；
  - `Tone`（`tone`）为合成器风格 2 阶谐振低通 SVF（`320 Hz – 13.5 kHz`），作用于完整湿声与再生回路；
  - 旁路时切断新信号输入并保留既有颗粒尾音自然衰减。

## 硬件外观与兼容边界

依据用户提供的 Walrus Audio Fable 实机正面照构建严格俯视 `cast` 压铸外观（`93 × 123 × 38 mm`，`bevel_mm = 2.8`，`finish = powder`，`knob_style = fluted`，板岩灰蓝漆面 `#626e74/#4c575d` 与暖白/古铜/暗松色平涂丝印）：
- 正面 4×2 旋钮排布：`Feedback`、`Regen`、`Mod`、`Mix`（上排），`X`、`Time`、`Tone`、`Program`（下排，`param3` 5 档离散 `rotary`，`296°–424°`，上方 `I`–`V` 罗马数字均支持点击切档）。
- 下排：左侧黑灯座暖白 `bypass` LED + 镀铬 `bypass` 踩钉；右侧黑灯座青蓝 `tap` LED + 静态俯视镀铬 `tap` 踩钉。
- 印刷层路径化还原顶部 `△/▽` 接口标记、满月与顶部金褐墨点、树人精灵（手杖、发光双眼、敞开星空胸腔、发光飞蛾与托举木手）、Walrus Audio 徽章与 `FABLE` / `WALRUS AUDIO` 字样（无运行字体依赖）。
- **兼容边界**：当前插件本体（0.80）原生 ABI v1 上限为 `PEDAL_NATIVE_MAX_CONTROLS = 8`，且尚未支持第二独立镀铬踩钉硬件样式；Fable 正面 8 颗旋钮（含 5 档 `Program`）已完整占用全部 8 个原生参数槽位，且 `Time` 旋钮可直接调节时间跨度，故右下角 `Tap` 踩钉（Tap Tempo / 按住 Dive-Rise）暂作静态外观还原并留待插件本体扩展 `> 8` 参数与双镀铬踩钉后接入。

## 验证与交付

- `pack_tool.py validate`、`package` 与 31 项 `test_pack_tool.py` 单测通过（`PASS walrus-fable-dsp: 6 runtime assets`）。
- `check_dsp.py` 通过：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、五档程序区分度与立体声宽度、Program II (`+1 oct`) 与 Program III (`-1 oct`) 音高移调验证、Tone 谐振低通扫频与旁路尾音。48 kHz 立体声 128 帧 Program IV Multi-Tap 最重负载本机单核中位 `51.30 µs`、P95 `56.50 µs`（占 `2666.67 µs` 预算 `1.92%`）。
- `PedalHostCheck --panel`（4 档缩放命中）、`PedalHostCheck --runtime` 隔离运行时与 `PedalHostCheck --library "Pedal Pack"` 全库回归通过。
- 独立 ZIP 位于 [Walrus-Audio-Fable-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/Walrus-Audio-Fable-DSP-0.1.0-Preview/Walrus-Audio-Fable-DSP-0.1.0-Preview-Windows-x64.zip)（SHA-256 `0f00fc0214c040cd3d1e427d7b44328f14a1ec2596653f2a89806959ff22e4f7`），与 `Pedal Pack/Walrus Audio Fable [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。
