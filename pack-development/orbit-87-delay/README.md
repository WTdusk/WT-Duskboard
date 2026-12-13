# Orbit-87 Delay 0.1.2

2026-12-02 用户已验收原创外观。原 `Pedal Pack/Walrus Audio ARP-87 [DSP Model]` 已迁至 `Pedal Pack/Orbit-87 Delay`，厂商为 Pedal Lab Factory，效果分类为 Delay。

## 外观与兼容性

- `72 × 124 × 38 mm` 石墨灰粉体压铸壳，5 mm 圆角。银白与青蓝双专色丝印描绘「Orbital Ephemeris」，纯椭圆轨道绕过月牙行星，青蓝回声卫星依次缩小。保留 Ratio 节奏音符、Program D/A/L/S、两枚带金属灯圈的 LED 和两枚脚钉。
- 保留 ID `walrus-arp87-dsp` 和逐字节一致的 `native` 定义。八项控件依次为 Level、Dampen、Repeats、X、Ratio、Program、Tap、Tempo。Tempo 仅供宿主使用，范围 40–240 BPM，默认 120 BPM。
- DSP 未改动。`runtime/windows-x64/Arp87DSP.dll` SHA-256 为 `9d18e0a2a782b5844c7b3ceae0f7a93f1441df046e21c9a7c98104aef28be284`。插件版本保持 `0.84`。

## 构建与本地交付

以下命令适用于旧包仍在原路径的工作区。`build_panel.py` 生成两个矢量配方、候选包和评审图，验收后用 `--install` 提升候选包。安装与导出使用字节拷贝并验证，成功后清理临时回滚副本。

```powershell
python pack-development/orbit-87-delay/build_panel.py
python pack-development/orbit-87-delay/build_panel.py --install
```

## 验证结果

| 检查 | 退出码 | 结果 |
| --- | ---: | --- |
| 安装与导出 | 0 | Library 与独立运行包已就位，旧路径已迁移 |
| `pack_tool.py validate` | 0 | Library 与独立运行包各通过 7 项运行资源校验 |
| `python -m unittest discover -s tools -p test_pack_tool.py` | 0 | 32 项通过 |
| `PedalHostCheck --panel` | 0 | 20/50/100/200% 面板命中、重复绘制稳定及跨型号 ID 复用通过 |
| `PedalHostCheck --runtime` | 0 | 仅放入一份导出包，音频、视觉元数据和独立控件恢复通过 |
| `PedalHostCheck --library` | 0 | 53 个 Pack 通过，旧工程恢复、请求取消与多单块链回归通过 |
| SHA-256 与文件比对 | 0 | Library、导出、候选与隔离副本均包含 9 个逐字节一致的文件 |
| `icacls /reset /T /C` | 0 | Library、导出、制作和预览目录继承权限 |

面板元数据仍为 `fidelity: prototype`。本轮验收范围为原创外观。

- [前后对比](../../build/previews/orbit-87-delay/before-after.png) · [局部放大](../../build/previews/orbit-87-delay/details.png) · [安装后面板](../../build/previews/orbit-87-delay/panel-final/front-2x.png) · [木质板预览](../../build/previews/orbit-87-delay/library-check/walrus-arp87-dsp.png)
- [独立运行包](../../release/Packs/Orbit-87-Delay-0.1.2) · [9 文件 SHA-256](../../build/previews/orbit-87-delay/sha256.txt) · [开源发布清单](../../docs/开源发布清单.md)
