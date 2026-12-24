# Flexora

在 Blender 里给衣服做撕裂动画。固定袜口，画出手要抓的位置，拉开布料，再把结果烘焙成可以逐帧查看的网格。

[下载 1.6.0](https://github.com/recode2025/Flexora/releases/tag/v1.6.0) · [在线演示](https://recode2025.github.io/Flexora/?lang=zh) · [使用 Wiki](https://recode2025.github.io/Flexora/wiki/) · [English](README.md)

[![手指捏起 MIZI 白丝袜，向两侧拉开。松手后袜面重新贴腿，拱形破口左下角留下一条窄梯纹。](assets/MIZI.gif)](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh)

**WhiteStocking_MIZI** · [高清 MP4](https://recode2025.github.io/Flexora/media/mizi.mp4) · [最后一帧无损原图](docs/media/mizi-detail.png) · [跟着做这个镜头](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html)

[第 16 帧](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=16)，手指捏起一小片袜面，织纹还连着。[第 28 帧](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=28)，双手把裂口拉开。到[第 48 帧](https://recode2025.github.io/Flexora/?scene=mizi&lang=zh&frame=48)，袜面已经贴回小腿，破口上缘呈圆弧，几束细丝绷在下沿，左下角拖出一条窄梯纹。

![第 16、28、48 帧依次展示提起、撕开和松手后的织纹与拉丝。](docs/media/mizi-comparison.jpg)

**在 1.6 里试试。** 选「丝袜 · 抽丝」，关闭「逐针编织」，开启「允许撕裂」。将「残留横丝比例」设为 1，**主破口大小**设为 0.52，**每根横丝股数**设为 4，重新烘焙。这个镜头共生成 21 根横丝，中间连续断了 7 根，剩余的 14 根在回放时各自展开成 4 股。

MIZI 的丝袜和皮肤共用一片曲面。[案例脚本](examples/mizi/)保留原来的织纹，让指腹贴住提起的布片，再排出两道较粗的横档和周围的细丝。[同一次烘焙的松手对照](docs/media/mizi-recoil.jpg)中，将袜面展开，单独测量主破口，排除梯纹和旁侧的短纵纹。关闭案例的回弹调整时，最后六帧的平均面积只剩峰值的 0.2%，开启后保留 **86.0%**。[查看烘焙与材质核对记录](docs/validation/mizi.json)

## 在 NeDO 的基础上加了什么

Flexora 沿用 [NeDO 的推理权重](docs/DEVELOPMENT.md)。做动画时，可以直接在 Blender 里安排抓取动作、设定容易起裂的位置，并把不同版本的结果留在同一工程里。

- **从已有衣服开始。** 用顶点组指定固定边、抓点和易撕区，只在需要开裂的地方细分。面片结果会保留 UV、材质槽和支持的顶点色属性。
- **让布跟着动作走。** 单手或双手都能做夹紧、滑移和松手。近景可以开逐指碰撞，也能让碰撞体从[袖筒内部把布撑开](https://recode2025.github.io/Flexora/?scene=sleeves&lang=zh&frame=25)。
- **按镜头远近选做法。** 想留下横丝，用上面的面片抽丝。要拍一根纱怎样从旁边的线圈脱出来，就用[逐针编织或逐线渔网](https://recode2025.github.io/Flexora/?scene=knit&lang=zh&frame=16)。
- **两层衣物一起算。** 把[内层针织、外层渔网](https://recode2025.github.io/Flexora/?scene=layers&lang=zh&frame=16)停在第 16 帧，外层一根网线先断了一股。再按一次右箭头，剩下三股也断了。
- **保留原来的绑定。** 每次烘焙生成新物体，原网格、形态键和骨架都能继续编辑。交付时把工程和旁边的 `NeDO_Cache` 一起复制。

## 第一次用

**只想看成品**，先下载[带缓存的双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)。完整解压，打开 `Flexora_Layers.blend`，按空格播放。回放无需安装插件或 CUDA。

**要自己烘焙**，已验证的环境为 Windows、NVIDIA 显卡、支持 CUDA 13 的驱动，以及独立的 64 位 Python 3.12–3.14。

| Blender 版本 | 下载插件 | 编辑 → 偏好设置 → 插件 |
| --- | --- | --- |
| 4.2 起 | [nedo_cloth-1.6.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.6.0/nedo_cloth-1.6.0.zip) | 右上角菜单 → 从磁盘安装 |
| 3.6、4.0、4.1 | [nedo_cloth-1.6.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.6.0/nedo_cloth-1.6.0-legacy.zip) | 安装 |

1. 保持 ZIP 格式，选中对应的安装包，安装后勾选 **Flexora**。文件名沿用了旧工程的 `nedo_cloth` 标识。
2. 在插件列表里展开 **Flexora**。上表中更新后的两个 v1.6.0 安装包和[本地构建版本](docs/DEVELOPMENT.md)都会在后台检测计算环境和 CUDA。缺少环境时，允许 Blender 联网，点 **安装计算环境**。首次安装会下载 PyTorch 等依赖，Blender 自带的 Python 保持不变。若找不到独立 Python，在「安装用 Python」中指定它的 `python.exe`。
   - 若早先下载的 v1.6.0 没有环境管理按钮，请从上表重新下载并安装对应的 ZIP。也可以下载 [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.6.0/setup_runtime.py)，在脚本所在文件夹打开 PowerShell，运行 `python .\setup_runtime.py`。
3. 新建场景，删除默认立方体，帧率设为 24 fps，停在第 1 帧并保存。物体模式下把鼠标移进 3D 视图，按 **N → Flexora → 手撕丝袜 · 逐针编织**。
4. 点 **烘焙到新物体**。看到「缓存就绪」后保存，拖动时间轴查看 1–48 帧。想改参数，点 **切回源网格** 再烘焙一次。

已有环境时，「NeDO 引擎 Python」留空即可自动查找，也可手动选择已有环境的 `Scripts\python.exe`。要移除共享环境，点 **卸载计算环境**，核对路径再确认。删除共享环境会影响使用它的其他 Blender 版本。外部环境只解除关联，已烘焙的缓存会保留。

[安装图文与首次烘焙](https://recode2025.github.io/Flexora/wiki/First-bake.html) · [操作面板和按键](https://recode2025.github.io/Flexora/wiki/Panel.html) · [按效果选模拟方式](https://recode2025.github.io/Flexora/wiki/Recipes.html) · [MIZI 实作](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [常见问题](https://recode2025.github.io/Flexora/wiki/Troubleshooting.html)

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

- [构建与测试](docs/DEVELOPMENT.md) · [1.6 在 4.5 和 5.2 的安装和回放测试](docs/validation/compatibility-1.6.json) · [1.5 在 14 个 Blender 版本上的验证结果](docs/validation/compatibility.json) · [下载文件校验值](https://github.com/recode2025/Flexora/releases/download/v1.6.0/SHA256SUMS.txt)
- [NeDO 推理、训练与论文引用](docs/NeDO.md) · [Wiki 源文档](wiki/Home.md)
- [反馈问题](https://github.com/recode2025/Flexora/issues)时，请附上 Blender 和插件版本、显卡、织物模式，以及最早出现异常的帧号。

## 致谢与许可

Flexora 是基于 [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) 独立开发的 Blender 集成。原作者为 Jingyu Zhou、Chenyang Zhou、Junjie Cao、Miles Macklin 和 Anka He Chen。

[Blender 插件](nedo_cloth/) 采用 [GPL-3.0-or-later](nedo_cloth/LICENSE)。[NeDO 引擎](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) 保留 [Apache-2.0](LICENSE) 许可。集成改动、模型权重和 Newton 的来源见 [NOTICE](nedo_cloth/NOTICE.md)。
