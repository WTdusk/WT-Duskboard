# Blue Phone 0.1.3

## 面板设计

- 原 `Pedal Pack/EarthQuaker Devices Dispatch Master (Circuit Model)` 的原创去标面板，已迁至 `Pedal Pack/Blue Phone`，Pack 版本 `0.1.2 → 0.1.3`；Library 厂商署名 `Pedal Lab Factory`，效果类型保持 `Delay`、`Reverb`，稳定 Pack ID 保持 `eqd-dispatch-master-circuit`。
- 采用 `68 × 120 × 36 mm` 严格俯视压铸铝壳（`edge=cast`、`finish=powder`、5 mm 圆角、2.8 mm 顶面圆边、`bevel_mm=2.8`），底漆为天蓝色粉体涂层（`#4aa3dc → #398cc4`），复用统一左上主光与确定性橘皮/油墨磨损纹理。
- 单专色平涂路径丝印：全部文字、刻度、听筒、回声弧线、10 孔拨号盘、止挡片、侧插孔箭头与装饰线统一使用纯净白色（`#f7fbff`），文字全部离线转路径，不依赖运行字体。
- 硬件配置：2×2 凹槽旋钮（`knob_style=scalloped`，纯白帽面 + 深蓝灰握把 + 深海蓝指针），分别对应 `TIME`（`gain`）、`REPEATS`（`aux1`）、`MIX`（`mix`）、`REVERB`（`aux2`）；中段原创平涂极简电话听筒、扩散回声弧线与 10 孔拨号盘圆环，圆环中心镶嵌暗枪灰机加工金属灯座与冰白状态 LED（`#e6f7ff`）；对称镀镍侧插孔（`side_jacks`）与镀铬 3PDT 踩钉（`footswitch_size=0.200`）。视觉 `fidelity` 保持 `prototype`，待用户外观验收。

## 复现与校验

脚本使用 Windows 自带 `GOTHICB.TTF`、`arialbd.ttf`、`consolab.ttf` 离线生成矢量路径，字体本身不进入运行包：

```powershell
python pack-development/blue-phone/build_panel.py
python tools/pack_tool.py package "Pedal Pack/Blue Phone" --output "release/Packs/Blue-Phone-0.1.3"
```

- 对比与局部预览：[前后对比](../../build/previews/blue-phone/before-after.png) · [局部放大](../../build/previews/blue-phone/details.png) · [木质板宿主预览](../../build/previews/blue-phone/host-runtime/eqd-dispatch-master-circuit.png) · [本地运行包](../../release/Packs/Blue-Phone-0.1.3)。
- `native` 完整契约、`controls` 顺序与默认值保持不变，`DispatchMasterDSP.dll` SHA-256 逐字节一致：`643c5de976a8fa219dd996de375c773ac3963ec281dde18009802eb0ec010f4e`。
- 通过 `pack_tool.py validate`、32 项 Pack 工具单测、`PedalHostCheck --panel`（20/50/100/200% 控件命中与跨型号复用）、`--runtime` 隔离库运行恢复、`--library "Pedal Pack"` 全库宿主回归及 Library 与运行包 8 文件逐字节哈希比对。插件本体保持 `0.84`，`version.json` 未改动。
