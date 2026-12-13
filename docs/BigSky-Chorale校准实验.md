# BigSky Chorale 校准实验

2026-11-18。以 Pedal Lab 0.70 为基线。试听候选使用 48 kHz、全湿、相同通用旋钮值，原插件的 Resonance、Vowel、Hold 和 Inf/Freeze 均保持默认。

## 测量结果

原 0.70 在拨弦输入中低中频偏多，在宽频噪声输入中又因中高频不足而整体偏轻。实验比较了原矩阵均衡、默认 Mod 重新采集、重新采集后再均衡三种方案。最终试听采用第三种方案：以 Chorale 默认 Mod 重新采集 3×3 独立左右输入的矩阵，并用 11 个宽频噪声条件的分频带能量比拟合一条公共最小相位频响校正。校正离线写入九份矩阵。运行时仍使用 0.70 的卷积和 Mod 处理。

| 合成拨弦对照 | 湿声总能量偏差，0.70 → 候选 | 11 频带平均绝对偏差，0.70 → 候选 |
| --- | ---: | ---: |
| 0.70 原 36 秒试听，默认 | +6.28 → +1.59 dB | 5.89 → 2.10 dB |
| 新 24 秒试听，默认 | +3.96 → +1.25 dB | 5.89 → 2.24 dB |
| 新试听，默认 Decay/Tone、Mod 为零 | +1.78 → −0.93 dB | 6.14 → 1.98 dB |
| 新试听，偏暗、短衰减 | +4.17 → +2.01 dB | 6.76 → 3.35 dB |
| 新试听，偏亮、长衰减 | +5.31 → +2.42 dB | 6.29 → 2.86 dB |

两份拨弦均未用于拟合频响。原试听用于复核已知偏差，新试听覆盖四组参数。拟合用宽频噪声上，11 个条件的总能量平均绝对偏差从 4.09 降至 0.77 dB，11 频带平均绝对偏差从 6.22 降至 0.84 dB。

偏亮、长衰减的尾音仍偏重。新试听第 12–13 秒，原插件这段信号比其最响的一秒低约 17 dB，候选仍比原插件高约 10.2 dB。默认设置同一秒的尾音偏差约 +5.3 dB。频带统计只比较能量，尚缺调制相位、连续扫动、衰减插值和真实演奏的听感验证。候选矩阵约增加 0.73 MiB。此次没有得出 CPU 性能变化结论。

## 试听与证据

- `build/chorale-20261118/listen-original/` 保存原 36 秒素材的干声、原插件、0.70 和候选。文件名中的 `engine` 对应 0.70，`frozen-candidate` 对应本轮候选。
- `build/chorale-20261118/listen-new/` 保存新的干声和四组三路对照。`A_source` 是原插件，`B_0_70` 是现行 0.70，`E_recaptured_calibrated` 是候选。同一组使用同一增益。
- `frozen-comparison.json`、`holdout/final.json` 和 `calibration/variants.json` 包含频带、每秒湿声能量、立体声差异及回调分配记录。每组 C++ 渲染有限、有声，监测到的 `new` 分配为 0。
- `verify-candidate.log` 核验 144 份矩阵的格式、长度和 SHA-256，并确认其他十一种混响的 135 份矩阵及十二种类型定义均与 0.70 一致。`reassembly.log` 验证重新生成的矩阵哈希相同。`ctest.log` 记录卷积和 IR Pack 两项回归通过。
- 正式交付继续使用 0.70。本轮候选保留在 `build/chorale-20261118/bank-E_recaptured_calibrated/`，供后续尾音和 Mod 校准。
- 已清理 832,603,368 字节的临时引擎音频及重复输出。复测时用新的工作目录和渲染目录，拟合、参考和试听资产已保留。

## 复现

从项目根目录运行 `python tools/measure_bigsky_chorale.py --help`。`prepare` 生成拟合噪声，加 `--holdout` 则生成新拨弦。用 `PedalPluginProbe --references` 对 `jobs.json` 采原插件参考。`capture-jobs` 生成九份矩阵任务，再以 `PedalPluginProbe --capture` 采集。工具分别核对采集与参考的原插件 117 项参数及移除的 32 样本宿主延迟。

先用 `PedalIRRender` 渲染 `B_0_70`，由 `compare` 写出拟合集的 `baseline.json`。以 `assemble --capture` 生成 `D_recaptured` Bank 并渲染，再由 `compare` 写出包含该方案的 `comparison.json`。以 `assemble --capture … --calibration …` 生成最终候选。实验 Bank 供 `PedalIRRender` 使用项目根目录作为资产根，只有 Chorale 的资产指向新数据。独立运行库仍使用正式 Pack 的相对目录结构。
