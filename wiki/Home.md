# Flexora 使用指南

第一次用 **Flexora 1.6.0**，可以先在 Blender 里拉开一块样布。想让袜面横向破开，再从左下角抽出一条窄梯纹？白丝袜案例先用「主破口大小」调节横丝的断裂范围，再用案例脚本排出下沿的细丝和两道粗横档。

[![MIZI 白丝袜抽丝特写，裂口两侧保留原织纹](../docs/media/mizi.jpg)](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=28)

[跟做 MIZI 案例](WhiteStocking-MIZI.md) · [逐帧看效果](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=28) · [下载 1.6.0 插件](https://github.com/recode2025/Flexora/releases/tag/v1.6.0) · [1.5.0 示例与完整工具包](https://github.com/recode2025/Flexora/releases/tag/v1.5.0) · [项目源码](https://github.com/recode2025/Flexora)

## 你现在做到哪一步了？

| 想做的事 | 从这里开始 |
| --- | --- |
| 刚装好 Blender，想看布真的动起来 | [第一次烘焙](First-bake.md)带你从安装到回放。先用自带手套和 36 × 48 的样布 |
| 已经有衣服和动作，想让手抓住一小片布 | [面板与按键](Panel.md)讲固定、抓握、权重、关键帧和缓存 |
| 要做拉伸、破洞、抽丝、逐针脱圈、断股或两层衣物 | [按效果选模拟方式](Recipes.md)列出网格要求、设置顺序和判断结果的方法 |
| 想重现仓库首页那段动画 | [WhiteStocking_MIZI 实作](WhiteStocking-MIZI.md)从捏起袜面、拉开裂口到松手，逐帧讲解怎样保留贴腿的织纹和裂口间的细丝 |
| 找不到插件、布没有动、穿模或换电脑后缓存丢了 | [常见问题](Troubleshooting.md)按屏幕上看到的现象逐项检查 |

## 先看成品

白丝袜演示可直接看[捏起](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=16)、[撕开](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=28)和[松手后](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=48)三个阶段。项目只公开渲染、脚本和测量记录。要复现这段特写，请自备同版 MIZI 模型。

没有 NVIDIA 显卡也可以看烘焙结果。下载[1.5.0 双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)，解压整个目录，保留 `NeDO_Cache`，用 Blender 打开里面的 `.blend`。在时间轴输入 `16`，朝渔网断头处放大，按一次 `→` 比较下一帧。

如果要自己改动作或换模型，请按[首次烘焙](First-bake.md)配置求解环境。建议第一次只改一个参数，每次烘焙保留一个独立结果。这样切换前后两个物体，就能看出改动影响的是开裂时间、裂口走向，还是剩下的纱线。
