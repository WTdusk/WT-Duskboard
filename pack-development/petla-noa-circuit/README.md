# Petla Noa — 电路取证与建模准备

2026-11-23。目标是标准四旋钮 Noa，暂以公开照片里的 `Noa ver.2.0` PCB 为追线对象，不混用 Noa Pre、Err. 或 Glitch。**资料调查已完成；未取得足以建模的完整 Noa 原理图或网表，未建立运行 Pack。** 板上版本标识不等于所有在售机器采用同一修订。

## 已取得的证据

| 来源 | 能确认 | 不能确认 |
| --- | --- | --- |
| [Petla 标准 Noa](https://nns.base.shop/items/58930576) · [官方高清 PCB 近照](https://baseec-img-mng.akamaized.net/images/item/origin/5dbdacc3f115dbaec5df688bf7e3ec52.jpg?im=Resize%2Cwidth%3D1280%2Ctype%3Dnormal&imformat=generic&q=90) · [chuya-online 同角度图](https://www.chuya-online.com/img.php?image=207662_3.jpg&s=l) | 可读 `Noa ver.2.0` 与 `JRC 4558DD`，并能辨认部分元件面走线 | 两张是同一视角，不是双面资料；仍缺另一面、旋钮端子和小板遮挡处。不能凭外观给二极管指定用途或完整料号 |
| [Petla 产品规格](https://nns.base.shop/items/58930576) · [三木乐器控制说明](https://www.mikigakki.com/shop/g/gUME-4595644343010/) | Volume／Gain／Tone／Lowcut，Lowcut 标称 30–300 Hz，真旁路，9 V 中心负极，外壳宽 62 × 深 120 × 高 36 mm（不含突起）。三木说明 Lowcut 在 0 位平坦，顺时针增加低切 | 不知道是旋钮本身的相对平坦还是整机绝对平坦；Lowcut 接入点、阶数、行程与频率测量定义均未给出 |
| [2022-10-28 与设计者 nanase 的改版演示](https://www.youtube.com/watch?v=9el2BNwBMJM) | 03:42 起专门介绍改版 Lowcut，是锁定对照版本的线索 | 演奏演示不作已知电平的传递函数或削波阈值测量 |
| [Sound House：Noa 电路家族线索](https://www.soundhouse.co.jp/contents/column/index?post=4014) · [Aion FX Cerulean V2，第 6 页](https://aionfx.com/app/files/docs/cerulean_documentation.pdf) | 零售商文章提到 Bluesbreaker 衍生关系；Aion 作者的电路图可用于比对原家族候选反馈支路 | Cerulean 是 Aion 的 Bluesbreaker 衍生板，含额外开关，**不是 Petla Noa 原理图**。不把其原始元件值、削波位置及档位借用为 Noa 的定值 |
| [Nisshinbo：NJM4558 器件资料](https://www.nisshinbo-microdevices.co.jp/en/products/operational-amplifier/spec/?product=njm4558) · [Petla 官方归档](https://nns.base.shop/) | 双运放器件资料可辅助追脚；Petla 明确说明 Noa Pre 的电路与标准 Noa 不同 | 运放型号不决定两个通道怎样连接，也不能用 Pre/Err 替代标准版 |

检索覆盖英文 / 日文 / 中文型号及原理图、拆解、PCB、追线关键词，并核查 DIY 社区与公开采集索引；截至本日未找到标准版的可核验完整图、网表或匹配修订的对齐干湿测量。工作区也未找到对应 Noa 本地参考采集。这记录的是检索结果，不断言资料不存在。

二次检索补充：[岛村乐器 2022-11-26 报道](https://www.shimamura.co.jp/update/shops/kichijoji/guitar-bass/11449/)明确区分初代与改版，并记录改版承袭 Marshall Blues Breaker 但做法不同；设计者 nanase 的署名段落提供 Gain/Tone 归零、Lowcut 最大的测试设置，不提供原理图。[B 站索引](https://www.bilibili.com/video/BV1rT421r7en/)找到 pre_R 在 2024-12-28 发布的「Petla Noa复刻」演奏线索，未核实复刻是实机追线还是音色近似。[Mercari 定制帖](https://jp.mercari.com/item/m93691469366)的制作者回复称没有搜到公开图，是独立检索线索，不能证明图从未公开。官方产品页提供询问入口，尚未联系任何个人或厂商。

## 下一步：拿到实物证据后再定网表

若无现成图，先提供同一台机器的铭牌，以及 PCB 元件面、焊点面、旋钮端子与转接小板的清晰正拍。优先找出输入到运放的连接、运放输出和反馈支路、疑似削波器件两端、Lowcut 三个端子的去向，以及 Tone 和 Volume 的连接；照片看不清的网络再断电测通断。标记元件值、二极管方向、各电位器端到端阻值与机械中点阻值。照片能启动追线，不保证单独解决遮挡或并联读值。完整图或测通的网表应写明目标 PCB 修订。

特别要区分 Lowcut 在削波前、削波后，还是在反馈里；即使小信号低频滚降看起来相近，低频推入削波时的谐波也可能不同。判定优先依靠接线，干湿波形用于验证。建议记录固定输入、输出增益和旋钮位置：低电平扫频测 Lowcut 两端/中点及 Tone 两端/中点；固定 Tone、Volume，用两档 Lowcut × 两档 Gain 重放至少一组低频与一组中频、多电平正弦；单独补 Volume 行程。保留未参与调参的琴 DI 和一组旋钮位置做留出验证。若只拿到干湿音频，可校准行为近似，不能据此认定唯一电路拓扑。

## Pedal Lab 落地边界（待实施）

- 候选绑定：Gain → `gain`，Tone → `tone`，Lowcut → `aux1`，Volume → `aux2`；旋钮方向、行程与初始化点待对照目标机。现有 Native ABI v1 足以容纳这四个连续控件，不需要改主插件。
- 先用确认后的网表做离线直流、AC、瞬态验证，再离散化线性网络和削波环路；比较多个采样率、低频大信号、谐波、扫参、块边界、静音及旁路后，才封装独立 Windows x64 DSP Model。
- 面板只放实际硬件，复用 `edge=cast` 与路径丝印。独立 Pack 校验和隔离宿主验证后才能进入 Library；制作资料不进入运行包。当前 `version.json`、插件 0.78 和现有 Library 均未修改。
