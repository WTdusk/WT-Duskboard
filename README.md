# WT Duskboard

**WT Duskboard**（原 Pedal Lab）是一个面向吉他与音频效果处理的模块化单块效果器宿主（Windows x64 VST3 / Standalone），采用 JUCE 与原生 C++ DSP 插件包（Pedal Pack）架构，支持经典木质单块板视图与自由节点路由画布。

当前版本：**0.85**（唯一版本配置见 [version.json](version.json)） · 开发者：**WTdusk**。

---

## 实机演示

### 木质单块板视图（Pedalboard View）

![WT Duskboard Pedalboard View](docs/screenshots/board-view.png)

### 自由路由画布视图（Free Routing Canvas & Pedal Inspector）

![WT Duskboard Routing Canvas View](docs/screenshots/canvas-view.png)

---

## 核心特性

- **双视图工作区**：
  - **单块板（Board）**：经典木质单块板视图，严格俯视硬件渲染、拖拽间隙插入排序、Ctrl＋滚轮围绕指针缩放（20%–200%）、右键快捷菜单（Bypass / Delete / Initialize）。
  - **自由路由画布（Canvas）**：支持任意串并联路由、内建画布工具（Splitter / Mixer / Mono Sum）、框选多选整体平移、延迟自动对齐与主路径自动提取。
- **原生单块引擎与扩展能力（ABI v1 / v2）**：
  - 支持最高 32 个控件槽位、线性推子（`fader_v` / `fader_h`）、瞬时踩钉（`momentary`）、最多 64 颗独立 LED、宿主 BPM/PlayHead 同步、面板动态显示（如实时调音表）及原生单块固定延迟补偿。
  - 内建用户自备文件加载器：`IR Loader`（零延迟分区卷积，加载用户本地 `.wav` IR）与 `NAM Loader`（加载用户本地 `.nam` 神经模型）。
- **整板预设与全局单块库**：
  - 支持多步撤销/重做（保留实例 UUID 与宿主自动化槽位身份）、整板预设管理与全局共享 Pedal Library 目录。

---

## 内置开源单块库（Pedal Pack）

`Pedal Pack/` 目录包含 **Pedal Lab Factory** 的开源原厂单块与独立建模单块包（不含任何第三方 `.nam` 采样模型或 `.wav` 脉冲响应文件）：

- **原厂原创与工具单块（11 款）**：`Chromatic Tuner`、`Noise Gate`、`IR Loader`、`NAM Loader`、`Contour EQ Pack`、`Crestfall Compressor Pack`、`Glasswake Flanger Pack`、`Interval Phaser Pack`、`Shoreveil Reverb Pack`、`Stillspan Chorus Pack`、`Tidelight Delay`。
- **独立建模单块（29 款已放行）**：覆盖过载、失真/法兹、激励/压缩、调制与延迟/混响/移调等类别，均采用独立编写的电路物理建模（离线 SPICE 校准）或纯 C++17 数字算法实现，并配备原创矢量面板丝印。

---

## 构建与验证

### 前置依赖

本仓库不直接包含外部框架源码，构建前请按 [dependencies.lock.json](dependencies.lock.json) 准备以下依赖：

1. **JUCE 9.0.2**：放置于仓库根目录 `JUCE-9.0.2/`。
2. **NeuralAmpModelerCore**（含 `Dependencies/eigen` 与 `Dependencies/nlohmann`）：放置于 `third_party/NeuralAmpModelerCore/`。
3. **工具链**：Windows x64、Visual Studio / MSVC（C++20）、CMake ≥ 3.22、Python 3。

### 构建与测试命令

```powershell
# 构建 VST3、Standalone 与验证工具
powershell -ExecutionPolicy Bypass -File scripts/build.ps1

# 运行 Pack 格式与导出单元测试
python -m unittest discover -s tools -p test_pack_tool.py

# 校验单个单块包
python tools/pack_tool.py validate "Pedal Pack/Noise Gate"

# 导出无源快照的独立运行包
python tools/pack_tool.py package "Pedal Pack/Noise Gate" --output "build/exported-packs/noise-gate"
```

更多工程文档见：
- 交接基线与进度：[HANDOFF.md](HANDOFF.md)
- 单块 Pack 制作规范：[docs/单块Pack制作规范v1.md](docs/单块Pack制作规范v1.md)
- 单块视觉制作流程：[docs/单块视觉制作流程.md](docs/单块视觉制作流程.md)
- 版本与交付规则：[docs/版本与交付规则.md](docs/版本与交付规则.md)
- 开源发布边界清单：[docs/开源发布清单.md](docs/开源发布清单.md)

---

## Disclaimer / 免责声明

> All modeling pedal packs distributed in this repository are independent circuit-level or algorithmic DSP implementations created for educational and musical purposes. Any references to classic hardware units or circuit topologies are strictly descriptive to indicate sonic inspiration. All third-party product names, brand names, and trademarks belong to their respective owners. WT Duskboard is not affiliated with, endorsed by, or sponsored by any hardware manufacturer.
>
> 本仓库中包含的所有建模单块包均为独立编写的电路物理建模或数字算法实现。文档中提及的任何经典硬件名称仅用于客观说明音色参考与电路拓扑来源。所有第三方品牌名、产品名与商标均归其各自权利人所有，WT Duskboard 与任何硬件厂商均无官方关联、授权或背书关系。

---

## License

Copyright (C) 2026 **WTdusk**.

本仓库主程序依据 **GNU Affero General Public License v3.0 (AGPLv3)** 开源，详见 [LICENSE](LICENSE)。各独立单块包的协议与第三方算法署名详见各自目录下的 `LICENSE` 与 `Description.txt`。
