# Walrus Audio 与 EarthQuaker Devices 单块建模候选

整理日期 2026-11-21。共 12 款，其中 11 款有电路参考，Slö 需按真机行为建立模型。候选须由用户指派后再开发。第三方复刻和逆向图用于确定电路结构，元件值、旋钮行程和听感以目标版本真机校准为准。

| 品牌 | 型号 | 类型 | 本地资料 | 建模与校准要点 | 原始来源 |
|---|---|---|---|---|---|
| Walrus Audio | Julia | 合唱／颤音 | [打开](sources/julia-caesar.pdf) | Caesar 第 4 页。BBD、时钟、LFO、干湿混合；核对目标硬件版本。 | [查看](https://docs.pedalpcb.com/project/PedalPCB-Caesar.pdf) |
| Walrus Audio | 385 Overdrive | 过载 | [打开](sources/385-projectile.pdf) | Projectile 第 3 页。初代四旋钮，核对 JFET 偏置和旋钮行程。 | [查看](https://docs.pedalpcb.com/project/Projectile-PedalPCB.pdf) |
| Walrus Audio | Mayflower | 过载 | 待补下载 | 实物追线讨论。核对最终修订图与附件、削波和音色网络。 | [查看](https://www.freestompboxes.org/viewtopic.php?t=20594) |
| Walrus Audio | Deep Six | 压缩 | [原理图 JPG](sources/deep-six-schematic.jpg) | 早期重绘。升压供电未画入，偏置有争议，核对真机版本。 | [查看](https://effectslayouts.blogspot.com/2015/05/walrus-audio-deep-six-compressor.html) |
| EarthQuaker Devices | Arrows | 前级推子 | [打开](sources/arrows-amentum.pdf) | Amentum 复刻。与 PCBWay 项目交叉核对，校准频响和 Level。 | [查看](https://docs.pedalpcb.com/project/Amentum.pdf) |
| EarthQuaker Devices | Plumes | 过载 | [打开](sources/plumes-greengage.pdf) | Greengage 第 2 页。三档削波及 Tone 网络。 | [查看](https://docs.pedalpcb.com/project/Greengage.pdf) |
| EarthQuaker Devices | Westwood | 过载 | [打开](sources/westwood-sherwood.pdf) | Sherwood 第 3 页。核对 Bass／Treble、增益和削波。 | [查看](https://docs.pedalpcb.com/project/SherwoodV2-PedalPCB.pdf) |
| EarthQuaker Devices | Acapulco Gold | 失真 | [原理图 PNG](sources/acapulco-gold-schematic.png) | 第三方重绘和元件表。两级 LM386，核对输入电平和级间饱和。 | [查看](https://crazychickenguitarpedals.com/guitar-pedal-blog/guitar-pedal-builds/earthquaker-devices-acapulco-gold-on-stripboard/) |
| EarthQuaker Devices | Hoof | 法兹 | [打开](sources/hoof-ungula.pdf) | Ungula 第 2 页。核对硅／锗晶体管、LED 和 Shift；元件表另列 Cleft 改版。 | [查看](https://docs.pedalpcb.com/project/Ungula.pdf) |
| EarthQuaker Devices | Tentacle | 模拟升八度 | [打开](sources/tentacle-squidward.pdf) | Squidward 第 3 页。核对晶体管级与二极管整流。 | [查看](https://docs.pedalpcb.com/project/Squidward.pdf) |
| EarthQuaker Devices | Sunn O))) Life Pedal | 升八度／失真／推子 | [打开](sources/life-pedal-parentheses.pdf) | Parentheses 第 3 页。开发前确认目标版本及八度二极管方向。 | [查看](https://docs.pedalpcb.com/project/Parentheses.pdf) |
| Walrus Audio | Slö | 数字混响 | [打开](sources/slo-walrus.html) | 官方说明记录 Dark、Rise、Dream。未找到可核实的原理图或算法；需实测尾音、调制和 Sustain 行为。 | [查看](https://www.walrusaudio.com/blogs/news/fathom-and-slo-reverb) |

## 补充资料

- BOSS BD-2 的 [Roland 维修手册](sources/boss-bd2-service-manual.pdf) 第 3 页提供原厂原理图，第 4 页提供输出波形测试，第 5 页勘误修正 Q9、Q12。[原件镜像](https://civade.com/AudioPro/Boss/Boss_BD-2_Blues_Driver_Service_Manual.pdf)
- EQD Hizumitas 的 [复刻原理图 PDF](sources/hizumitas-guitarpcb.pdf) 第 1 页包含电路图及 PCB 布局，GuitarPCB 注明 PCB 设计来自 PCBWay。另存 [Elk Device PDF](sources/hizumitas-elk-device.pdf)，第 5 页为 Hizumitas 配置的元件表，第 7 页为共用电路图。EQD 官网与说明书未找到原厂原理图。[GuitarPCB 原文](https://guitarpcb.com/wp-content/uploads/2025/08/EQD-Hizumitas-Build-Document.pdf) · [PCBWay 项目](https://www.pcbway.com/project/shareproject/EQD_Hizumitas_23080716.html) · [PCB Guitar Mania 原文](https://pcbguitarmania.com/wp-content/uploads/2021/12/Elk-Device-Building-Docs.pdf) · [EQD 官网](https://www.earthquakerdevices.com/hizumitas)
- Arrows 的第二份图已单独保存为 [原理图 PNG](sources/arrows-pcbway-schematic.png)，另有 [PCBWay 项目页快照](sources/arrows-pcbway.html)。[原始项目](https://www.pcbway.com/project/shareproject/EQD_Arrows_f31747fd.html)
- Deep Six 的 [作者页面快照](sources/deep-six.html) 保留了供电和偏置讨论。Acapulco Gold 的 [文章快照](sources/acapulco-gold.html) 保留了元件表。
- Mayflower 找到了两份资料入口。逆向原帖和第三方重绘 PDF 的下载均收到 HTTP 403，当前保留链接。[FreeStompBoxes 逆向原帖](https://www.freestompboxes.org/viewtopic.php?p=210198) · [第三方重绘原理图 PDF](https://effector-guitar.com/wp-content/uploads/2016/06/GSM_walus_mayflower.pdf)
- HTML 为网页快照，离线时外部样式、图片和视频可能缺失。电路图图片单独保存。资料校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。
