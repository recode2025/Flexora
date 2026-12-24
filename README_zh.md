# Flexora

在 Blender 里模拟布料撕裂。用两个抓点撑开针织物，观察每条纵纹在哪一针停下。再从破口内侧挑起上缘，让线圈继续脱开。

[下载 1.9.0](https://github.com/recode2025/Flexora/releases/tag/v1.9.0) · [在线演示](https://recode2025.github.io/Flexora/?v=1.9.0&lang=zh) · [GitHub Wiki](https://github.com/recode2025/Flexora/wiki/Home-zh) · [图文指南](https://recode2025.github.io/Flexora/wiki/index-zh.html) · [English](README.md)

[![两根圆头木棒向两侧撑开白丝袜，随后一根木棒挑起上缘，破口逐针扩大。](assets/MIZI.gif)](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.9.0)

**试试双棒撕裂** · [下载练习工程](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) · [下载 MIZI 视频](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4) · [制作过程](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI-zh.html)

MIZI 白丝袜在[第 18 帧](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=zh&frame=18)裂开。从这里逐帧走到[第 28 帧](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=zh&frame=28)，留意破口上下的细竖纹。**1.9 版会分别计算每一列线圈的受力。** 一针脱开后，下一针接着承力，两根木棒受到的阻力也随之改变。木棒撤离后，脱开的线圈仍然敞着。展开播放器下方的「双棒反力与逐列脱圈数」可查看每帧数据。

[第二次拉扯](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.9.0)只用一根木棒，从破口内侧挑起上缘。对比[第 48 帧](docs/media/mizi-detail.png)和[第 96 帧](docs/media/mizi-after.png)，下方的梯纹还在原处，左上缘又裂开了约 **6.1 毫米**。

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
- **让布跟着动作走。** 单手或双手都能做夹紧、滑移和松手。近景可以开逐指碰撞，也能让碰撞体从[袖筒内部把布撑开](https://recode2025.github.io/Flexora/?v=1.9.0&scene=sleeves&lang=zh&frame=25)。
- **按镜头远近选做法。** 想留下横丝，用上面的面片抽丝。要拍一根纱怎样从旁边的线圈脱出来，就用[逐针编织或逐线渔网](https://recode2025.github.io/Flexora/?v=1.9.0&scene=knit&lang=zh&frame=16)。
- **两层衣物一起算。** 把[内层针织、外层渔网](https://recode2025.github.io/Flexora/?v=1.9.0&scene=layers&lang=zh&frame=16)停在第 16 帧，外层一根网线先断了一股。再按一次右箭头，剩下三股也断了。
- **保留原来的绑定。** 每次烘焙生成新物体，原网格、形态键和骨架都能继续编辑。交付时把工程和旁边的 `NeDO_Cache` 一起复制。

## 第一次用

插件跟随 Blender 的界面语言。在「编辑 → 偏好设置 → 界面 → 翻译」中选择「简体中文」并勾选「界面」，或选择 English 切换到英文。切换语言后可以直接继续烘焙。

**只想看成品**，先下载[带缓存的双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)。完整解压，打开 `Flexora_Layers.blend`，按空格播放。回放无需安装插件或 CUDA。

**要做 NeDO 物理烘焙**，已验证的环境为 Windows、NVIDIA 显卡、支持 CUDA 13 的驱动，以及独立的 64 位 Python 3.12–3.14。

| Blender 版本 | 下载插件 | 编辑 → 偏好设置 → 插件 |
| --- | --- | --- |
| 4.2 起 | [nedo_cloth-1.9.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.9.0/nedo_cloth-1.9.0.zip) | 右上角菜单 → 从磁盘安装 |
| 3.6、4.0、4.1 | [nedo_cloth-1.9.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.9.0/nedo_cloth-1.9.0-legacy.zip) | 安装 |

1. 保持 ZIP 格式，选中对应的安装包，安装后勾选 **Flexora**。文件名沿用了旧工程的 `nedo_cloth` 标识。
2. 只用拱形破口工具时，到这里就可以开始了。需要 NeDO 烘焙时，在插件列表里展开 **Flexora**。两个安装包都会在后台检测计算环境和 CUDA。缺少环境时，允许 Blender 联网，点 **安装计算环境**。首次安装会下载 PyTorch 等依赖，Blender 自带的 Python 保持不变。若找不到独立 Python，在「安装用 Python」中指定它的 `python.exe`。
   - 也可以下载 [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.9.0/setup_runtime.py)，在脚本所在文件夹打开 PowerShell，运行 `python .\setup_runtime.py`。
3. 新建场景，删除默认立方体，帧率设为 24 fps，停在第 1 帧并保存。物体模式下把鼠标移进 3D 视图，按 **N → Flexora → 手撕丝袜 · 逐针编织**。
4. 点 **烘焙到新物体**。看到「缓存就绪」后保存，拖动时间轴查看 1–48 帧。想改参数，点 **切回源网格** 再烘焙一次。

已有环境时，「NeDO 引擎 Python」留空即可自动查找，也可手动选择已有环境的 `Scripts\python.exe`。要移除共享环境，点 **卸载计算环境**，核对路径再确认。删除共享环境会影响使用它的其他 Blender 版本。外部环境只解除关联，已烘焙的缓存会保留。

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

- [构建与测试](docs/DEVELOPMENT.md) · [1.9.0 在 3.6、4.0、4.1、4.2、4.5 和 5.2 的安装与回放测试](docs/validation/compatibility-1.9.json) · [1.5 在 14 个 Blender 版本上的验证结果](docs/validation/compatibility.json) · [下载文件校验值](https://github.com/recode2025/Flexora/releases/download/v1.9.0/SHA256SUMS.txt)
- [NeDO 推理、训练与论文引用](docs/NeDO.md) · [Wiki 源文档](wiki/Home-zh.md)
- [反馈问题](https://github.com/recode2025/Flexora/issues)时，请附上 Blender 和插件版本、显卡、织物模式，以及最早出现异常的帧号。

## 致谢与许可

Flexora 是基于 [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) 独立开发的 Blender 集成。原作者为 Jingyu Zhou、Chenyang Zhou、Junjie Cao、Miles Macklin 和 Anka He Chen。

[Blender 插件](nedo_cloth/) 采用 [GPL-3.0-or-later](nedo_cloth/LICENSE)。[NeDO 引擎](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) 保留 [Apache-2.0](LICENSE) 许可。集成改动、模型权重和 Newton 的来源见 [NOTICE](nedo_cloth/NOTICE.md)。
