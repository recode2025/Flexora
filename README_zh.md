# Flexora

在 Blender 里模拟布料撕裂。用两个抓点撑开针织物，观察每条纵纹在哪一针停下。再从破口内侧挑起上缘，让线圈继续脱开。

[下载 1.10.0](https://github.com/recode2025/Flexora/releases/tag/v1.10.0) · [系统要求](#系统要求) · [一键安装](#windows-一键安装-nedo-计算环境) · [在线演示](https://recode2025.github.io/Flexora/?v=1.10.0&lang=zh) · [GitHub Wiki](https://github.com/recode2025/Flexora/wiki/Home-zh) · [图文指南](https://recode2025.github.io/Flexora/wiki/index-zh.html) · [English](README.md)

[![两根圆头木棒向两侧撑开白丝袜，随后一根木棒挑起上缘，破口逐针扩大。](assets/MIZI.gif)](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0)

**试试双棒撕裂** · [下载练习工程](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) · [下载 MIZI 视频](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4) · [制作过程](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI-zh.html)

MIZI 白丝袜在[第 18 帧](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=18)裂开。从这里逐帧走到[第 28 帧](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=zh&frame=28)，留意破口上下的细竖纹。**1.9 版会分别计算每一列线圈的受力。** 一针脱开后，下一针接着承力，两根木棒受到的阻力也随之改变。木棒撤离后，脱开的线圈仍然敞着。展开播放器下方的「双棒反力与逐列脱圈数」可查看每帧数据。

[第二次拉扯](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0)只用一根木棒，从破口内侧挑起上缘。对比[第 48 帧](docs/media/mizi-detail.png)和[第 96 帧](docs/media/mizi-after.png)，下方的梯纹还在原处，左上缘又裂开了约 **6.1 毫米**。

![从左到右为第 48 帧的原破口、第 76 帧木棒挑起上缘、第 96 帧木棒抽出后的破口。](docs/media/mizi-comparison.jpg)

**先看样布**　下载[双棒撕裂工程](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend)或[指尖续撕工程](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend)，用 Blender 4.5 或 5.2 打开，按空格播放。在双棒样布的第 44–52 帧，两个目标已经停住，累计脱针数仍从 **73 增至 83**。两份工程均使用独立样布，回放无需安装插件。MIZI 角色工程只保留在本地。

**换成自己的衣物**　安装插件，在独立布面上放好 3D 游标，按 **N → Flexora → 拱形破口与指尖挑起 → 生成拱形破口**。工具会在当前姿势的副本上开洞。给两个空物体做向外拉开的动画。选中破口副本，指定「左棒抓点」和「右棒抓点」，点 **烘焙双棒逐针撕裂**。在双棒练习工程里，把「双棒脱圈强度」从 1 调到 2，按相同动作再烘焙，最终脱针数从 **83 降到 42**。想单独挑起上缘，改用 **烘焙指尖续撕**。两项局部计算均无需 CUDA。[按键和分步教程](https://github.com/recode2025/Flexora/wiki/Arch-tear-zh)

**镜头怎么做的**　NeDO 代理布先给出抓点轨迹和初始裂口，局部模型再计算破口附近的反力和脱圈。保留代理布缓存、起裂时机和夹持时序，将局部抓点位移分别设为原动作的 10%、30%、65%、100%，双棒阶段累计脱开 **0、10、51、99 针**。受力参数供动画调节参考。MIZI 的丝袜和腿共用曲面，[案例脚本](examples/mizi/)保留原织纹，另用一片可变形的布和细纱表现抬起的部分。[同一次烘焙的回弹对照](docs/media/mizi-recoil.jpg) · [逐帧记录](docs/validation/mizi.json)

**MIZI 第 48 帧对照**　两次烘焙使用相同的起裂位置和木棒动作。木棒抽走后，观察破口左下方的梯纹。脱圈强度加倍，这条梯纹会变短。

| 双棒脱圈强度 1 · 共脱开 99 针 | 双棒脱圈强度 2 · 共脱开 59 针 |
| --- | --- |
| ![破口左下方较长的梯纹](docs/media/mizi-detail.png) | ![相同动作下保留了更多线圈，梯纹较短](docs/media/mizi-resistant.png) |

## 在 NeDO 的基础上加了什么

Flexora 沿用 [NeDO 的推理权重](docs/DEVELOPMENT.md)。做动画时，可以直接在 Blender 里安排抓取动作、设定容易起裂的位置，并把不同版本的结果留在同一工程里。

- **从已有衣服开始。** 用顶点组指定固定边、抓点和易撕区，只在需要开裂的地方细分。面片结果会保留 UV、材质槽和支持的顶点色属性。
- **让布跟着动作走。** 单手或双手都能做夹紧、滑移和松手。近景可以开逐指碰撞，也能让碰撞体从[袖筒内部把布撑开](https://recode2025.github.io/Flexora/?v=1.10.0&scene=sleeves&lang=zh&frame=25)。
- **按镜头远近选做法。** 想留下横丝，用上面的面片抽丝。要拍一根纱怎样从旁边的线圈脱出来，就用[逐针编织或逐线渔网](https://recode2025.github.io/Flexora/?v=1.10.0&scene=knit&lang=zh&frame=16)。
- **两层衣物一起算。** 把[内层针织、外层渔网](https://recode2025.github.io/Flexora/?v=1.10.0&scene=layers&lang=zh&frame=16)停在第 16 帧，外层一根网线先断了一股。再按一次右箭头，剩下三股也断了。
- **保留原来的绑定。** 每次烘焙生成新物体，原网格、形态键和骨架都能继续编辑。交付时把工程和旁边的 `NeDO_Cache` 一起复制。

## 系统要求

**只看动画或回放工程**　用 Blender 4.5 或 5.2 打开[双棒练习工程](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend)，按空格播放，无需安装插件和 CUDA。使用[双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)时要解压整个目录，保留工程旁的 `NeDO_Cache`。

**只做局部撕裂**　装好插件 ZIP 就能使用「生成拱形破口」「烘焙双棒逐针撕裂」「烘焙指尖续撕」。这些功能不依赖独立计算环境或 NVIDIA 显卡。

**做整件衣物的 NeDO 烘焙**　请先核对以下配置。

| 系统和显卡 | 完整 NeDO 烘焙 |
| --- | --- |
| Windows 10 或 11 x64，NVIDIA 显卡计算能力 **8.0 以上（含）**，驱动支持 **CUDA 13.0 以上（含）** | **支持一键安装**。例如 GeForce RTX 30、40、50 系列。实测系统为 Windows 11 x64。 |
| Linux x86_64，配备符合要求的 NVIDIA 显卡和驱动 | 实验性支持，尚未实测。需已有独立的 64 位 Python 3.12–3.14 或外部 NeDO 环境。自动安装 Python 仅支持 Windows x64。 |
| macOS、Windows ARM、其他平台、纯 CPU、仅有 AMD 或 Intel 显卡、GeForce GTX 或 RTX 20 系列 | **不支持完整 NeDO 烘焙**。局部工具和回放不依赖 CUDA，Windows 以外的平台尚未实测。 |

可查阅 [NVIDIA 显卡算力表](https://developer.nvidia.com/cuda/gpus)、[Triton 要求](https://github.com/triton-lang/triton#compatibility)及[驱动兼容说明](https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html#cuda-driver)。插件不会安装显卡驱动。首次安装需要联网访问 GitHub Releases、PyPI 和 PyTorch，建议系统盘预留 **15 GB** 供下载和解压，工程缓存另留空间。

## 安装插件

按 Blender 版本下载 ZIP，保持压缩包完整。到「编辑 → 偏好设置 → 插件」安装并勾选 **Flexora**。不支持 Blender 3.6 之前的版本。

| Blender 版本 | 下载插件 | 安装入口 |
| --- | --- | --- |
| 4.2 起 | [nedo_cloth-1.10.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.10.0/nedo_cloth-1.10.0.zip) | 右上角菜单 → 从磁盘安装 |
| 3.6、4.0、4.1 | [nedo_cloth-1.10.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.10.0/nedo_cloth-1.10.0-legacy.zip) | 安装 |

### Windows 一键安装 NeDO 计算环境

1. 鼠标放在 3D 视图，按 **N → Flexora**。已有「计算环境就绪」提示可跳过安装。若 Blender 禁止联网，在「偏好设置 → 系统」中允许在线访问。
2. 点一次 **[一键安装计算环境](docs/media/runtime-zh.png)**。插件会检查显卡和驱动，自动下载专用 Python 并校验 SHA-256，再安装 PyTorch 和 NeDO 依赖，最后用显卡加载模型。等到「计算环境就绪」即可。无需自己安装 Python、pip 或 CUDA Toolkit，也不用输入命令或改 PATH。
3. 验证效果时，新建并保存一个 24 fps 场景，删除默认立方体，回到第 1 帧。点「手撕丝袜 · 逐针编织 → 烘焙到新物体」，显示「缓存就绪」后播放第 1–48 帧。

多个 Blender 版本共用 `%LOCALAPPDATA%\NeDOCloth\runtime-v1`，Blender 自带的 Python 不受影响。安装后可离线烘焙。如果失败，点「查看日志」，参考[排错指南](https://recode2025.github.io/Flexora/wiki/Troubleshooting-zh.html)。在插件偏好设置里点「卸载计算环境」只删除插件管理的环境。外部环境只解除关联。两种操作都会保留已烘焙的缓存。

插件跟随 Blender 界面语言。要使用中文，在「编辑 → 偏好设置 → 界面 → 翻译」中选择简体中文并勾选「界面」。

[安装图文与首次烘焙](https://recode2025.github.io/Flexora/wiki/First-bake-zh.html) · [操作面板和按键](https://recode2025.github.io/Flexora/wiki/Panel-zh.html) · [按效果选模拟方式](https://recode2025.github.io/Flexora/wiki/Recipes-zh.html) · [MIZI 实作](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI-zh.html) · [常见问题](https://recode2025.github.io/Flexora/wiki/Troubleshooting-zh.html)

## 算一帧要多久？

以下是同一台 RTX 5070 Laptop 上的 GPU 求解耗时，单位为 **毫秒/帧**，越低越快。这六组对比的是 Flexora 版本和断裂方式。上面的 MIZI 面片案例另有独立的网格和参数。

| 织物 | 每束股数 | 1.4 整束断裂 | 1.5 整束断裂 | 1.5 逐股断裂 |
| --- | ---: | ---: | ---: | ---: |
| 渔网 | 4 | 25.62 | 19.93 | 19.53 |
| 渔网 | 8 | 39.35 | 27.70 | 27.93 |
| 针织，每边 1 针 | 4 | 52.40 | 37.72 | 36.82 |
| 针织，每边 1 针 | 8 | 66.01 | 55.01 | 53.00 |
| 针织，每边 2 针 | 4 | 158.31 | 138.00 | 143.53 |
| 针织，每边 2 针 | 8 | 267.62 | 242.79 | 245.77 |

同为整束断裂，1.5 在这六组里比 1.4 **少用约 9%–30% 的求解时间**。开启逐股断裂后，后续裂口和接触数量都会改变，有些场景更快，有些会稍慢。

每组跑 3 次，先算每次第 3–48 帧的均值，再取中位数。使用均衡档、逐指碰撞、高速扫掠、3 轮全空间碰撞，关闭近景分股几何。启动环境、采样动画、写缓存和渲染另计。[1.4 对照数据](docs/validation/benchmarks_14_control.json) · [1.5 实测数据](docs/validation/benchmarks_breaks.json)

## 开发与反馈

- [构建与测试](docs/DEVELOPMENT.md) · [一键安装、CUDA 烘焙与卸载实测](docs/validation/one-click-1.10.json) · [1.10.0 在 3.6、4.0、4.1、4.2、4.5 和 5.2 的安装与回放测试](docs/validation/compatibility-1.10.json) · [1.5 在 14 个 Blender 版本上的验证结果](docs/validation/compatibility.json) · [下载文件校验值](https://github.com/recode2025/Flexora/releases/download/v1.10.0/SHA256SUMS.txt)
- [NeDO 推理、训练与论文引用](docs/NeDO.md) · [Wiki 源文档](wiki/Home-zh.md)
- [反馈问题](https://github.com/recode2025/Flexora/issues)时，请附上 Blender 和插件版本、显卡、织物模式，以及最早出现异常的帧号。

## 致谢与许可

Flexora 是基于 [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) 独立开发的 Blender 集成。原作者为 Jingyu Zhou、Chenyang Zhou、Junjie Cao、Miles Macklin 和 Anka He Chen。

[Blender 插件](nedo_cloth/) 采用 [GPL-3.0-or-later](nedo_cloth/LICENSE)。[NeDO 引擎](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) 保留 [Apache-2.0](LICENSE) 许可。集成改动、模型权重和 Newton 的来源见 [NOTICE](nedo_cloth/NOTICE.md)。
