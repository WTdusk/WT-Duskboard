# Strymon BigSky [DSP Model] 0.1.0

2026-11-28。稳定 ID `strymon-bigsky-dsp`，独立物理/算法建模单块包（Windows x64，适用 Pedal Lab 0.79，`version.json` 未改动）。原 IR 混响包 `Pedal Pack/BigSky`（`strymon-bigsky-ir` `0.1.4`）保持完全未改动。

## 算法架构与开源出处

实时 DSP（[BigSkyDSP.cpp](../../../pack-development/strymon-bigsky-dsp/BigSkyDSP.cpp)）为纯 C++17 从零独立实现（未混入任何 GPL 源码），支持 8–768 kHz 全采样率自适应、零音频线程内存分配、FTZ/DAZ 防非正规数、参数平滑与旁路尾音延续（Bypass Trails），并实现 12 种独立混响模式：

- **基础拓扑**：基于 Jon Dattorro (JAES 1997) 8 字形（Figure-Eight）立体声 Tank、4 级输入全通扩散、正交 LFO 调制全通、Dattorro 多抽头立体声读出及 Strymon 干湿混合曲线。参考 Faust `reverbs.lib` 中 `dattorro_rev`（`LicenseRef-STK-4.3`）与 `greyhole`（`MIT`）的参数化思路。
- **12 档 Mode（`0..11`）**：
  - `0: BLOOM`（渐强包络 + 额外反馈扩散器）
  - `1: CLOUD`（1.45× 大尺寸 Tank + 慢速宽调制）
  - `2: CHORALE`（Tank 后接 3 段元音共振峰 `A/E/I/O/U` 滤波器组）
  - `3: SHIMMER`（双窗口 Hann 加权颗粒移调 `+12 st` / `+7 st` 反馈循环）
  - `4: MAGNETO`（4 磁头立体声磁带延迟 `1:1.5:2:3` + 抖晃/饱和 + 混响）
  - `5: NONLINEAR`（16 抽头反转斜坡门限早反 + 短尾音）
  - `6: REFLECTIONS`（16 抽头立体声室内早反矩阵）
  - `7: ROOM`（0.54× 紧凑自然房间）
  - `8: HALL`（默认，1.12× 音乐厅混响）
  - `9: PLATE`（0.84× 密实快速金属板式）
  - `10: SPRING`（6 级色散全通弹簧啁啾链 + 软饱和）
  - `11: SWELL`（输入包络自动音量渐入 + 大空间混响）

## 0.79 兼容边界说明

- Pedal Lab 0.79 原生 Pack 清单校验与 `Source/PackLibrary.cpp` 仅允许 IR Pack 使用 `ir_type`（12 档 `rotary` 开关），原生 `native` Pack 的 `mode` 开关上限为 4 档。为不改动插件本体 `version.json` 及 `Source/`，本包将 12 档 `Type`（0–11）映射至 `param1` 旋钮（默认 `8` = `HALL`），其余 `Decay`（`gain`）、`Pre-Delay`（`aux1`）、`Tone`（`tone`）、`Mod`（`aux2`）、`Mix`（`mix`）与原面板一一对应。待后续插件本体扩展原生 `mode` 档位上限后，可直接切换为 12 档旋转开关。

## 验证与交付

- `pack_tool.py` 30 项单测与清单校验通过（`PASS strymon-bigsky-dsp: 6 runtime assets`）。
- `check_dsp.py`：8–768 kHz 七档采样率、变块长 `1–2048`、原地处理、NaN/Inf/极端输入恢复、12 档模式两两可区分性与能量响应、旁路尾音均通过。48 kHz 立体声 128 帧本机单核耗时：中位 `35.60 µs`、P95 `39.70 µs`（占 `2666.67 µs` 块预算 `1.33%`）。
- `PedalHostCheck --runtime` 隔离运行时加载、视觉元数据与 6 控件独立恢复通过。
- 独立 ZIP 位于 [Strymon-BigSky-DSP-0.1.0-Preview-Windows-x64.zip](../../../release/Packs/Strymon-BigSky-DSP-0.1.0-Preview/Strymon-BigSky-DSP-0.1.0-Preview-Windows-x64.zip)，与 `Pedal Pack/Strymon BigSky [DSP Model]` 八文件逐字节一致。真机听感与外观签收仍待验收。
