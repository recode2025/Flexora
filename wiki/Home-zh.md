# Flexora 使用指南

[English](Home.md)

想看看拉得轻和拉得重有什么差别？用 Blender 4.5 或 5.2 打开 [Flexora 1.9.0 双棒样布](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend)，按空格播放。看破口上下的竖纹，有的线圈会停住，有的会继续脱开。木棒收回后，已经松脱的部分会留下。回放无需安装插件。

[![MIZI 第 28 帧，两根圆头榉木棒向两侧撑开袜面](../docs/media/mizi-spread.png)](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=28)

[播放完整动画](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0) · [下载完整 MP4](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4) · [单棒续撕特写](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0) · [用平面试指尖挑起](Arch-tear-zh.md) · [跟做 MIZI 案例](WhiteStocking-MIZI-zh.md) · [下载 1.10.0 插件](https://github.com/recode2025/Flexora/releases/tag/v1.10.0) · [1.5.0 示例与完整工具包](https://github.com/recode2025/Flexora/releases/tag/v1.5.0) · [项目源码](https://github.com/recode2025/Flexora)

**首次安装。** 在 [Windows 10 或 11 x64 上配置 NeDO](First-bake-zh.md)，先安装匹配的插件 ZIP，再点 **N → Flexora → 一键安装计算环境**。无需手动装 Python。只有完整 NeDO 烘焙才需要 计算能力 8.0 及以上的 NVIDIA 显卡和支持 CUDA 13.0 及以上的驱动。

## 你现在做到哪一步了？

| 想做的事 | 从这里开始 |
| --- | --- |
| 用两根木棒撑开破口，控制每条竖纹脱开多少针 | [双棒撕裂与指尖挑起](Arch-tear-zh.md)第 6 节，给左右抓点插帧，烘焙后查看反力和逐列脱圈数 |
| 指定破口形状，用手指从里面挑起布边 | [用平面做练习](Arch-tear-zh.md)第 1–5 节，放控制点、给指尖插帧，再绑到指骨 |
| 刚装好 Blender，想看布真的动起来 | [第一次烘焙](First-bake-zh.md)带你从安装到回放。先用自带手套和 36 × 48 的样布 |
| 已经有衣服和动作，想让手抓住一小片布 | [面板与按键](Panel-zh.md)讲固定、抓握、权重、关键帧和缓存 |
| 要做拉伸、破洞、抽丝、逐针脱圈、断股或两层衣物 | [按效果选模拟方式](Recipes-zh.md)列出网格要求、设置顺序和判断结果的方法 |
| 想重现仓库首页那段动画 | [WhiteStocking_MIZI 实作](WhiteStocking-MIZI-zh.md)讲解前 48 帧两根木棒向两侧撑开袜面、后 48 帧一根木棒挑起上缘的做法，保留贴腿的织纹和裂口间的细丝 |
| 找不到插件、布没有动、穿模或换电脑后缓存丢了 | [常见问题](Troubleshooting-zh.md)按屏幕上看到的现象逐项检查 |

## 先看成品

白丝袜演示可直接看[提起袜面](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=16)、[双棒撑开](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=28)、[双棒撤离后](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=48)、[单棒续撕](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=76)和[木棒退出后](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=96)五个阶段。要复现这段特写，请自备同版 MIZI 模型。要在自己的独立袜面上开洞，可以直接使用插件里的拱形破口工具。

没有 NVIDIA 显卡也可以看烘焙结果。下载[1.5.0 双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)，解压整个目录，保留 `NeDO_Cache`，用 Blender 打开里面的 `.blend`。在时间轴输入 `16`，朝渔网断头处放大，按一次 `→` 比较下一帧。

如果要做 NeDO 整片布料的受力、撕裂和碰撞模拟，请按[首次烘焙](First-bake-zh.md)配置求解环境。建议第一次只改一个参数，每次烘焙保留一个独立结果。这样切换前后两个物体，就能看出改动影响的是开裂时间、裂口走向，还是剩下的纱线。
