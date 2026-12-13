# 单块 Pack 格式与制作流程 v1

自带实时 DSP 的单块使用 [独立建模单块的制作流程](#独立建模单块的制作流程071)。

历史记录（0.58）：引入可选 render 配方与可复用视觉制作流程，运行格式为 visual.version=1。旧包不带 render 时继续使用原主题。当前五包仍标记 prototype；RAT、BD-2w、TCD 和 Animals 已作为精修样板，尚未逐项验收为 approved。

历史记录（2026-11-15）：新增实验性 48 kHz 四通道 IR 引擎定义、独立 `ir_type/mix` 角色与离散实体旋钮 `style=rotary`，详见 [IR 单块制作与 BigSky 进度](IR单块制作与BigSky进度.md)。以下 NAM 条件输入约定继续有效；BigSky 尚未正式交付，不能将实验格式或合成测试包当作已验收单块。

## 1. 制作目录与运行包分离

制作目录可保留采集源、训练数据、原始 NAM、参考照片、建模工程和视觉源稿；插件运行包只包含连续模型和运行素材。

```text
<pack-id>/
  pack.json
  description.txt          # 可选，pack.json 明确引用
  thumbnail.png            # 可选，库卡片缩略图
  parametric/
    lite.nam
    full.nam
  visual/
    visual.json
    artwork.svg            # 或带透明背景的 PNG 面板印刷层
  checksums.json           # 导出工具生成
```

插件内没有 RAW、原始采样列表或 Snap to Capture 入口。源快照只属于制作/训练/开发比对资料，不打进运行包。运行包可直接解压/复制到 Pedal Pack 的一个子目录，不依赖制作目录中的原始快照。

## 2. 音频清单

`pack.json` 最小示例：

```json
{
  "schema_version": 1,
  "pack_version": "1.0.0",
  "id": "maker-model",
  "name": "Maker Model",
  "manufacturer": "Maker",
  "effect_types": ["Overdrive"],
  "visual": "visual/visual.json",
  "parametric": {
    "lite": "parametric/lite.nam",
    "full": "parametric/full.nam",
    "controls": [
      {"id":"gain","name":"Drive","type":"knob","min":0,"max":10,"default":5},
      {"id":"level","name":"Output Trim","type":"post_level_db","min":-24,"max":12,"default":0}
    ]
  }
}
```

- `id` 一经发布不随展示名或目录搬迁改变，`pack_version` 标记该包内容版本，`schema_version` 标记格式版本。
- v1 宿主参数角色限定为 `gain / tone / aux1 / aux2 / level / mode / sw1 / sw2`；每个角色只出现一次。同一型号含义发布后固定。
- `knob` 是模型条件输入，`switch` 也占一个条件通道；`post_level_db` 是模型输出后的软件增益，只能使用 `level`。`mode` 最多四档，`sw1/sw2` 最多两档。条件通道顺序严格等于清单顺序跳过 `post_level_db`，不能按显示位置排序。
- 模型输入为 1 路音频加 N 路归一化参数，N 为 1–8；48 kHz、单输出。Lite/Full 必须使用相同参数顺序、范围和归一化方式。
- 参数的 `type` 不代表一定是真实面板控件；真实控件只能由 visual.hardware 声明。比如 RAT 的软件 Trim 不能变成第四个 RAT 旋钮；0.5.1 右键菜单不提供额外参数编辑。
- 模型、图片、说明、贴图全部使用包内相对路径。禁止绝对路径和 `..` 越界。
- visual.hardware 只列正面真实可见的控件。TCD 的内部 Fat/Diode DIP 保留为模型及宿主参数，不能因此在正面新增拨钮；已有工程中的值继续恢复，右键菜单仍限于三项。
- 不添加无训练依据的可调参数。真机六个旋钮而模型只覆盖三个时，必须记录缺失能力，不能把同一参数复制绑定到多个假旋钮。

JSON 结构参见 `docs/pack-format/pack.schema.json`；跨字段、模型通道和路径检查由 `tools/pack_tool.py` 执行，插件加载时另有必要校验。

## 3. 真实硬件与三维视觉

`visual.json` v1 包含：

| 字段 | 规则 |
| --- | --- |
| version | 1 |
| fidelity | prototype 或 approved；只有视觉逐项验收后才能 approved |
| dimensions_mm | 宽、长、厚，单位 mm，每项 1–1000（支持 19 英寸机架等宽面板，0.82 起）。未实测的数据需保持 prototype |
| outline | 3–128 个沿边界有序的归一化点，0–1，凸多边形；圆形可均匀采样，多边形法兹可直接定义轮廓 |
| bevel_mm | 倒角深度，0 到厚度的一半 |
| slope_mm | 顶面前后高度差，绝对值不超过厚度的 80%；用于楔形壳体 |
| hardware | 真机控件与模型参数的绑定，每项 id / label / position / size（0.01–0.8），可选 `style=default / slide / toggle / toggle3 / rotary / footswitch / footswitch_brass / button / fader_v / fader_h`。`slide`/`toggle` 用于两档开关，`toggle3` 用于三档开关，`rotary`、`footswitch`、`footswitch_brass`、`button` 支持任意 ≥2 档开关，`fader_v`/`fader_h` 用于连续 `knob`/`post_level_db` 推子（可选 `fader_size: [w, h]`，各项 0.01–0.8）。两档开关可附加 `momentary: true`（0.83 起，按下为 1、松开为 0）。position 为顶面归一化坐标，size 为相对面板宽的控件尺寸 |
| stomp | 当前受支持的主旁路脚踏中心位置；0.82 起支持 `null`（0 踩钉机架面板） |
| stomp_hit_area | 可选，踏钉点击矩形 `[x, y, width, height]`，各项按面板宽高归一化。矩形须在面板范围内并包含 `stomp`，随面板缩放，重叠时其他硬件控件优先。省略时沿用现有默认命中范围 |
| stomp_diameter_mm | 可选，金属踏钉螺母外径（mm），支持此字段的宿主优先用于绘制，范围 `0.02..0.5 × width_mm`。面向正式 0.76 的包仍需提供 `render.footswitch_size`（0.02–0.50）作为回退值 |
| led | 灯位；没有灯用 null，不凭插件状态需要而凭空添加灯 |
| leds | 可选（0.82 起），0–64 颗独立 LED 数组，每项含 `position`、`color`（可选 `#RRGGBB`）、`size`（可选 `0.004–0.2`）、`bind`（`"enabled"` 或控件 `id`）及可选 `choice`（绑定多档开关索引）；旧 `led` 字段继续兼容 |
| artwork | 包根目录相对路径，SVG 或 PNG，表示完整面板的图样、文字、丝印层，不含重复旋钮/背景/拍摄阴影 |
| render | 可选完整外观配方：漆面、颜色、边缘、标签来源、硬件家族、纹理与踏钉尺寸。字段见下文 |
| panel_break | 可选，0.10–0.60；控制区与前部壳体的折面位置，占面板长的比例。未指定时不绘制 |
| treadle_size | 可选，橡胶踏板的宽/面板宽、长/面板长；每项 0.10–0.95，围绕 stomp 不得越过面板。必须使用 rubber 家族 |
| hardware_artwork | 可选，包根相对路径；透明 SVG/PNG，绘制在踏板等硬件之上，用于浮雕字、徽牌等，仍使用完整面板画布 |
| display_slot | 可选，嵌入式 OLED/动态显示区 `[x, y, width, height]`（宽高均 ≥ 0.02）。`loader` 包用于 IR/NAM 加载；0.83 起支持 ABI v2 的原生 DSP 包可回传只读状态（调音表 / GR·VU 电平表 / 字符屏） |
| side_jacks | 可选，0.76 起使用共同的 `y`，0.77 起可改用成对的 `left_y` 与 `right_y`，0.82 起支持每侧 0–8 孔数组（如 `[0.3, 0.7]`）。位置为面板长度的 0.05–0.95。金属用 `metal` 选择 `nickel` 或 `brass`。沿用真机左右接口位置 |

0.5.1 按用户参考采用端正俯视，顶面无剪切、旋转或深度位移，外壳的倒角、材质、旋钮/踏钉及接触阴影体现厚度。贴图、控件和鼠标逆变换共用统一缩放平移。轮廓和尺寸数据仍可描述圆形、多边形与楔形外壳；俯视不会显示大面积侧壁。UI 绘制不进入音频线程，尚不支持通用 GLB/任意凹网格或自由相机。

SVG 应保留完整画布：推荐宽 300，长按实体长宽比计算，viewBox 与画布一致。PNG 为相同长宽比的透明印刷层，建议 2× 或更高像素密度。素材坐标始终对应顶面，不预先烘焙另一套透视。

软件功能不进入壳体。0.5.1 右键只打开紧凑小菜单：Bypass、Delete、Quality → Lite / Full；没有大侧栏或独立窗口。替换只通过库拖拽覆盖，排序采用间隙插入。真机旋钮拖动只调参数，拖动壳体空白处才发起排序；拖动中仅显示插入线，松手后提交。

### 3.1 可复用外观配方（0.55–0.58）

Animals 的松石青插画/透明花瓣旋钮见 [illustrated/acrylic 模板](pack-format/render-illustrated-acrylic.example.json)。复用现有枚举，不增加格式字段；透明硬件、印刷与命中仍共用面板变换。

从 [褶皱黑漆模板](pack-format/render-crinkle.example.json) 复制完整对象到 visual.render。配置完整时不需要为每个新型号增加 C++ 绘制分支；不要只复制其中几个字段。橡胶踏板家族另见 [粉体蓝漆模板](pack-format/render-powder-rubber.example.json) 和 [硬件布局补充模板](pack-format/rubber-hardware.example.json)。喷砂银面及金属拨杆见 [TCD 配方模板](pack-format/render-bead-toggle.example.json)。

| 字段 | 可选值 / 单位 |
| --- | --- |
| finish | powder / crinkle / sparkle / bead / illustrated |
| body_top / body_bottom | 顶面受光端、暗端；不透明 #RRGGBB |
| silk | 自动生成标签颜色；artwork 模式的印刷颜色由 SVG 本身定义 |
| edge | rounded 圆润铸壳 / folded 折边钢壳 / cast 纯俯视压铸壳（0.76 起；看不到侧壁，顶面圆边、所有投影按统一左上方光源，并自动加漆面斑驳/橘皮纹与丝印油墨质感）。新单块默认 cast，规则见 [真实感规范](单块视觉制作流程.md#七真实感规范cast-路线076-起) |
| labels | generated 自动控件标题 / artwork 控件标题使用印刷层；后者必须有 artwork。可点击的旋钮档位名由硬件项的 `choice_labels_printed` 单独声明。为 0.76 制作可点选档位名时，从印刷层移除这些文字并声明 `false`，由宿主绘制名称与选中高亮 |
| knob_style | fluted / boss / acrylic / smooth / knurled / scalloped（0.76 起：凹槽握把 + 圆顶帽） |
| knob_cap / knob_skirt / pointer | 帽面、裙边、指针颜色，#RRGGBB |
| footswitch_style | chrome / brass / rubber / button（0.82 起）；仍绑定已有主旁路，不增设虚假硬件 |
| footswitch_size | 金属踏钉/按键宽度占面板宽比例，0.82 起为 0.02–0.50。橡胶踏板使用 `treadle_size` |
| grain | 纹理强度，0–1；0 表示关闭颗粒 |
| seed | 确定性纹理种子，整数 0–65535 |
| led_color | 可选，真实指示灯颜色，#RRGGBB；未指定保留旧主题颜色。新增有灯样板应显式指定，led:null 时不绘制灯 |

Schema、Python 校验和 C++ 加载器使用相同字段、枚举和范围；未知字段、缺字段、非法颜色及非有限数值均拒绝。相同配方应在不同 pack.id 下得到相同外观。渲染仍是固定俯视的向量外壳和硬件，不是通用三维网格或 GLB 支持。

细化操作、印刷层生成与样板资料见 [单块视觉制作流程](单块视觉制作流程.md)。新单块的视角、光源、比例、丝印、材质和不完美程度必须符合该文第七节“真实感规范”。

## 4. 制作步骤

1. **建立型号资料**：确定稳定 id、真机版本、实测尺寸、旋钮与开关语义、输入电平参考、采样率、控件行程与极性。保存正面/侧面/细节照片及素材来源。
2. **采集与整理训练源**：按控制坐标记录真实设置、音频校准、开关组合、有效音色范围；原始快照留在制作目录，缺失区域明确标记。
3. **训练与导出**：使用现有离线渲染/蒸馏管线训练 Lite/Full。冻结参数顺序，导出 48 kHz 连续 NAM；验证 Python 与 C++ 输出、保留测试集误差、连续扫参、开关跳变和幅度边界。不得只用训练点证明整段硬件等效。
4. **制作外壳与涂装**：建模源可保存为 Blender 等工程；v1 运行格式导出凸轮廓、尺寸、厚度、斜面和贴图。复杂凹造型、双独立踩钉、完整 JHS 六旋钮映射等超出当前能力的内容，先列明差距，再扩格式，不以错误功能填补。0.55 起优先选用 render 模板描述材质与硬件，参考 RAT 样板；仅超出现有家族时扩公共绘制器。
5. **绑定真实控件**：将每个 hardware.id 绑定到已有模型角色；位置、旋转方向、可用档位与真机一致。软件功能留在内嵌菜单。
6. **校验**：运行工具检查清单、资产路径、模型通道、有限权重、控制范围、凸轮廓和绑定；再用插件核对音频、保存恢复、20%/50%/100%/200% 缩放命中、普通滚轮调参、Ctrl＋滚轮缩放和松手排序。
7. **视觉验收**：逐一对比外形比例、侧壁厚度、倒角、漆面、插画、丝印、旋钮、开关和灯位。只有通过才把 fidelity 改为 approved。当前五包的初版插画/尺寸不代表完成真机级还原。
8. **导出与发布**：运行 package，得到只含连续模型和视觉素材的目录及 SHA-256 清单。确认模型与图片/品牌素材的来源和使用记录，填写 asset_rights；本地原型尚未填写时工具会提示，不自动声称获得分发许可。

## 5. 命令

在项目根目录运行：

```powershell
python tools/pack_tool.py validate "Pedal Pack/ProCo Rat 2 - Distortion Pedal"
python tools/pack_tool.py package "Pedal Pack/ProCo Rat 2 - Distortion Pedal" --output "build/exported-packs/proco-rat2"
python -m unittest discover -s tools -p test_pack_tool.py
```

导出目标必须尚不存在，工具不会覆盖已有发布目录。更换输出目录或增加版本号后重导。

当前标准覆盖已实现的运行格式与制作交付流程；真机级视觉资产和复杂几何是独立验收项，不能因格式校验通过就宣布完成。

## Library 分类元数据（0.61）

新制作包在 pack.json 根对象声明 manufacturer（厂商字符串）与 effect_types（1–16 个不重复的效果类型字符串，可多分类，例如 ["Overdrive", "Distortion"]）。名称必须非空、不全为空格、不含控制字符，UTF-8 不超过 120 字节。类型应复用现有通用英文分类名。旧包缺少字段仍可加载，界面回退到 Unknown / Uncategorized。分组和搜索读取元数据，不从型号或目录名推断厂商。

Python 与 C++ 同时校验上述字段，Schema 描述结构与长度。导出运行包保留这些分类信息，不改变 controls、权重、实例 ID 或宿主参数身份。内建路由工具不伪装成 NAM 包，内部提供 Pedal Lab / Tools 元数据。

用户在 0.61 明确扩展右键菜单：单块为 Bypass / Delete / Quality 子菜单 / Initialize；工具为 Bypass / Delete / Initialize。此约定覆盖本文历史三项菜单限制。Initialize 恢复全部 Pack 参数初始值（包括正面隐藏但保留身份的参数），不新增正面硬件。工具初始化会删除所有关联连线，Mixer 同时恢复初始混音参数。

### Library 构建类型

Library 根据 Pack 的音频入口显示构建类型。NAM 快照和由采样训练的连续模型显示 `Sampled`，声明 `ir` 的包显示 `IR`，声明 `native` 的包显示 `DSP Model`。分类沿用现有清单字段，内建路由工具不显示构建类型。同一硬件型号的多个构建可使用相同显示名，每个 Pack 使用不同的稳定 ID，以便工程按 ID 恢复。

## 独立建模单块的制作流程（0.71）

此流程适用于自带实时 DSP 的单块。兼容现有模块接口的单块通过项目的 `Pedal Pack` Library 交付，使用同一个正式 VST3 在 DAW 验收。算法源码、编译目标、参数映射、声音素材及运行模块由各自的 Pack 管理。

基于电路图、PCB 追线或实物电路的新建/重做单块，须先满足 [SPICE 仿真校准流程](电路建模与仿真校准流程.md) 的正式交付门槛，再按本节验证实时模块与宿主。

### 1. 定义算法和参数契约

从新单块的音色目标、参考资料及实测出发。逐项记录控件语义、范围、单位、默认值、离散索引、参数扫动方式、声道行为和旁路策略。先做可离线渲染的算法核心，使用该单块自己的参考声音验证固定档位、动态输入和参数变化。测试信号生成方法可以复用，验收阈值按新算法确定。

为 Pack 分配稳定 ID。把实际控件映射到现有宿主槽位，记录清单顺序和离散值的含义。已交付的槽位和索引保持原有语义，以便恢复旧工程和自动化。ABI v1 与 ABI v2 均支持 **1–32 个**有序控件（0.82 起由 8 扩至 32），启用状态由宿主单独传入。

从 Pedal Lab 0.79 起（0.82 起扩展至 `param1`–`param32`），原生 Pack 可在 `native.controls` 中使用 `param1` 至 `param32` 作为连续 `knob`、`post_level_db` 或离散 `switch` 槽位，并可与原有角色混用。每个 ID 只出现一次，控件总数 1–32。清单为每个槽位定义名称、范围、单位、默认值及 DSP 输入顺序。`visual.hardware[].id` 引用同一槽位。DSP 模块按同一顺序报告角色并接收归一化值。DAW 使用固定的 `Slot N Parameter M` 参数身份（`param9`–`param32` 追加注册在旧参数之后，不移动旧自动化索引），单块面板使用清单中的硬件名称。

### 2. 在单块包内构建模块

从 [PedalNativeAbi.h](../Source/PedalNativeAbi.h) 实现 `pedal_native_get_api`，提供版本、控件角色顺序、尾音时长及创建、销毁和处理入口。宿主优先请求 `PEDAL_NATIVE_ABI_V2`（若模块仅支持 ABI v1 则自动降级兼容）：
- **ABI v2 宿主速度同步**：宿主在 `process_v2` 中传入只读 `PedalHostContext`（包含 `bpm`、`time_sig_num/den`、`is_playing`、`is_recording`、`ppq_position`、`bar_start_ppq`；独立版默认 `120.0 BPM`）；
- **ABI v2 动态显示回传**：模块可提供线程安全的只读 `read_display(instance, &PedalDisplayState)`，由 UI 定时轮询驱动面板 `display_slot` 渲染调音表（`PEDAL_DISPLAY_TUNER`）、电平/压缩量表（`PEDAL_DISPLAY_METER`）或 OLED 字符屏（`PEDAL_DISPLAY_TEXT`），音频线程保持零分配、无锁。
- **可选原生延迟导出**：Pedal Lab 0.84 起识别 `pedal_native_latency_48k()`。返回 0–2048 个 48 kHz 模型采样。返回非零时启用与旁路必须具有相同的固定延迟。宿主使用该值对齐自由路由合流并折算为宿主采样率上报。旧模块未导出此符号时按零采样处理。

宿主校验角色顺序，并在音频线程外创建实例。实例独立持有状态和缓冲，按 `create` 提供的采样率与最大块长准备。当前宿主提供 48 kHz 的双声道平面缓冲，每次处理实际传入的帧数。

宿主按清单顺序传入 0–1 参数，离散选择在此区间均匀编码。模块负责把这些值转换为该算法的实际参数，并处理平滑、模式转换及旁路时的干声和适用尾音。音频处理阶段使用已分配的缓冲，避免锁、文件读写和动态加载。模块内部处理异常，保证异常不会跨越接口。

在该单块自己的构建目标中生成 Windows x64 DLL，将算法依赖一并链接进该模块，运行时依赖 Windows 系统库。ABI v1 的导出携带指定模块及清单引用的资产。主插件从当前 Library 内的包加载模块。使用可信来源的模块，因为代码在 DAW 进程中运行。

### 3. 组装并导出 Pack

- 在 `pack.json` 提供稳定 ID、包版本、真实厂商和效果分类。声明 `native.version: 1`、`native.platform: "windows-x64"`、模块包内相对路径 `native.module`、有序 `native.controls` 及 `license`。`native`、`parametric`、`ir` 三种入口互斥。
- 按 [单块视觉制作流程](单块视觉制作流程.md) 编写 `visual.json`，用公共绘制器和透明印刷层组合自己的面板。硬件布局和交互以这款单块实际支持的控件为准。
- 用 `pack_tool.py validate` 校验制作包，再用 `package` 导出到一个新的校验目录。核对导出清单、资产哈希、模块及授权文件。运行包通过清单引用文件，算法源码、调试产物和建模资料留在制作仓库。

```powershell
python tools/pack_tool.py validate "Pedal Pack/<单块目录>"
python tools/pack_tool.py package "Pedal Pack/<单块目录>" --output "build/exported-packs/<pack-id>"
```

### 4. 验证并交付

| 范围 | 验证事项 |
| --- | --- |
| 包与模块 | 用导出的运行包在另一 Library 加载，检查脱离制作目录后可用。校验缺模块、路径越界和接口不匹配的失败行为。 |
| 声音与实时性 | 验证双声道、静音与高电平输入、快速自动化、旁路及适用尾音。覆盖不同宿主采样率与块长。检查多实例状态独立，并按该算法的实际成本记录表现。 |
| 面板与工程 | 验证点按、普通滚轮调参、Ctrl＋滚轮缩放和缩放后命中。检查工程、预设及自动化恢复，确认稳定 ID 与槽位一致。 |
| DAW 验收 | 把验证通过的运行 Pack 放进现用 Library，通过已安装的正式主插件验收。仅当交付依赖通用接口变更时，才走主插件的常规版本流程。 |

### 可复用资产索引

| 资产 | 后续用途 |
| --- | --- |
| [模块接口](../Source/PedalNativeAbi.h) 与 [通用加载器](../Source/NativePedal.cpp) | 复用模块生命周期、参数传递及宿主接入。新算法在各自的包内实现。 |
| [Pack Schema](pack-format/pack.schema.json) 与 [Visual Schema](pack-format/visual.schema.json) | 复用清单和面板契约。`pack-format` 内的视觉示例可用来查阅材质和硬件字段。 |
| [硬件绘制器](../Source/PedalHardwareRenderer.cpp) 与 [面板印刷工具](../tools/make_panel_artwork.py) | 复用外壳、材质、控件绘制和文字转路径流程。外观配方及印刷层按新单块制作。 |
| [Pack 工具](../tools/pack_tool.py) | 复用校验、运行包导出和 SHA-256 清单。 |
| [宿主检查器](../tools/HostCheck.cpp) 与 [VST3 检查器](../tools/PluginProbe.cpp) | 复用 `--runtime` 运行包检查、`--visual` 预览和 VST3 实例检查。按新单块添加声音断言及参考输入。 |
| [版本与交付规则](版本与交付规则.md) | 复用正式主插件交付和版本校验流程。 |

算法拓扑、模式名、参数曲线、默认值、内部滤波、反馈状态、校准素材和听感阈值归各自的 Pack。新单块从自己的建模契约起步，以本节索引作为工程接口和工具入口。单品实现和测试夹具留在单品维护范围内。
