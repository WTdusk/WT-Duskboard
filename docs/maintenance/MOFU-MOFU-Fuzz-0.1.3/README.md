# MOFU MOFU Fuzz 0.1.3 算法校准与实时验证

2026-11-30。稳定 Pack ID 为 `ehx-big-muff-pi-circuit`，控件槽位依次为 `gain`（Sustain）、`tone`（Tone）、`aux1`（Volume）。

## 电路与参考

- 图纸为本地 `单块图纸.7z` 内的 `Electro-Harmonix/Big Muff.PDF` 第 1 页，Tonepad Gran Mango 3.1416 Rev.1 Stock。保留图纸元件值、完整四级晶体管通路、两组二极管反馈及被动 Tone 网络。假设为 9 V 电源、10 kΩ 源阻抗、1 MΩ 负载、27 °C、100 kΩ 对数 Sustain/Volume（中点约 10%）及线性 Tone。晶体管为简化 2N5088 Ebers–Moll 模型，二极管按 1N914 的标称指数特性建模。器件离散、晶体管内部寄生参数和真实上下游阻抗仍属近似。
- 用 ngspice 47 运行完整 DC、30 Hz–12 kHz AC、瞬态和衰减双音。5 组拟合单音仅求全局输出比例 `1.0000438155683626`。最终留出包括 5 个 AC 档、6 个独立单音设置、2 个双音设置和一个 7.1 kHz 混叠探针。SPICE 瞬态在高采样率下通过与输出同带宽的滤波器再采样，单音使用 200 ms 稳态窗。0.1.2 基线用 42.25 samples 对齐后与同一组新参考比较。见 [逐组结果](holdout.json) 与 [旧版基线](baseline.json)。因器件假设、激励与测法发生变化，本表与 0.1.1 历史归档的数字不可直接比较。
- 步长约 2.604 µs 减半至 1.302 µs 后，基频差 0.00016 dB，波形差 0.0211%。DC 输出为 0 V，Q1/Q2/Q3/Q4 集电极分别约 4.061、4.061、4.035、3.903 V。以 47 kΩ 源阻抗和 10 kΩ 负载替换后，小信号电平约低 12.8–13.2 dB。[仿真复核](reference.json)

| 独立留出指标 | 0.1.2 最差 | 0.1.3 最差 | 门槛 |
| --- | ---: | ---: | ---: |
| AC 幅度误差 | 5.496 dB | 0.217 dB | 0.75 dB |
| AC 相位误差 | 14.974° | 0.520° | 10° |
| 基频误差 | 3.523 dB | 0.0021 dB | 0.40 dB |
| 有效谐波误差 | 6.079 dB | 0.035 dB | 5 dB |
| 单音波形 nRMS | 50.435% | 0.122% | 5% |
| 双音波形 nRMS | 43.194% | 0.015% | 5% |
| 混叠最大峰 | −88.54 dBc | −113.99 dBc | ≤ −45 dBc |

## 实时与兼容

稀疏矩阵的消元顺序由拓扑预生成，固定结构展开求解，电容用梯形积分，半导体用有界迭代和指数查表。在 48 kHz 下以 8× 运行。双声道信号一致时共享电路求解，输入首次分离时复制状态。旁路仅走 28 样本干声延迟线，重新启用时以延迟干声平滑过渡。Pack 原生 ABI v1 的可选延迟导出供 Pedal Lab 0.84 读取。0.83 可加载该 Pack，其自由路由合流与 DAW 延迟仍需使用 0.84 才能自动补偿。

在 48 kHz、128 帧和三旋钮居中的双声道探针下，0.1.3 中位/P95 为 0.959/1.164 ms，旁路为 1.3/1.5 µs。普通双声道、相同双声道、旁路、高输入和快速自动化各测 200 个块，共 1000 块均在 2.67 ms 本机预算内。快速自动化最慢块 2.655 ms。ABI 验证涵盖 8–768 kHz 七档、17/128 帧块长一致性、非有限值、同步旁路及启用边界。宿主验证涵盖 48 kHz 并联脉冲样点对齐、96 kHz 延迟换算和移除后延迟恢复。[实时实测](realtime.json) · [ABI 检查](abi.json)

## 复现

在项目根目录执行下列命令。最终留出仅用于验收，拟合结果和旧版基线保存在本目录。

```powershell
python pack-development/mofu-mofu-fuzz/dsp/circuit.py
& pack-development/mofu-mofu-fuzz/dsp/build.ps1 build/mofu-dsp-repair/final
python pack-development/mofu-mofu-fuzz/dsp/verify.py check build/mofu-dsp-repair/final/MuffDSP.dll build/mofu-dsp-repair/final-holdout
python pack-development/mofu-mofu-fuzz/dsp/verify.py reference build/mofu-dsp-repair/final/MuffDSP.dll build/mofu-dsp-repair/reference
python pack-development/mofu-mofu-fuzz/dsp/verify.py abi build/mofu-dsp-repair/final/MuffDSP.dll build/mofu-dsp-repair/final-abi
python pack-development/mofu-mofu-fuzz/dsp/verify.py realtime build/mofu-dsp-repair/final/MuffDSP.dll build/mofu-dsp-repair/final-realtime
```

单块 ZIP SHA-256 为 `4a7a23ba5bffe60464169b6d97869ab6cf0747f338a591d50f00ec858863748e`。DSP DLL SHA-256 为 `7c08c9904ee909708a746e642fa5ee80871d1aa3724f0b0a22d65534ea2dc378`。校准参考是给定器件模型下的模拟电路，真机试听与外观签收另行验收。
