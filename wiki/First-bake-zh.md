# 第一次烘焙，跟着手套拉开一块针织样布

[English](First-bake.md) · [Wiki 首页](Home-zh.md) · [面板和按键](Panel-zh.md) · [常见问题](Troubleshooting-zh.md)

**界面语言**　Flexora 跟随 Blender。要对照本教程的中文按钮，在 Edit → Preferences → Interface → Translation 中选择简体中文并勾选 Interface。切回 English 即可使用英文按钮，切换时不用关闭工程或重新生成破口。

这次练习用 Flexora 1.10.0 自带的双手动作。做完后你能把时间轴拖到第 1 帧看完整线圈，向前播放看到断纱，再倒回来检查线圈从哪里开始松脱。

**只想试局部撕裂**　用 Blender 4.5 或 5.2 打开[双棒样布](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend)，按空格播放。观察两根木棒向外撑开时，破口附近的线圈怎样沿纵向脱开。另有[指尖样布](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend)，第 66 帧轻抬，第 80 帧继续撕。两份工程回放均无需插件。

**想看两层布一起撕开**，下载[带缓存的双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)。解压整个文件夹，保留 `NeDO_Cache`，打开 `Flexora_Layers/Flexora_Layers.blend`，播放第 1–48 帧。回放可以跳过下面的安装步骤。这份成品有两层布，下面的入门练习只做一层。

## 1. 把插件装进 Blender

在 Blender 启动画面右上角查看版本号。只下载匹配的一个插件 ZIP，**保持 ZIP 格式**。

| Blender 版本 | 下载安装包 | 在 Blender 里的操作 |
| --- | --- | --- |
| 4.2 起 | [nedo_cloth-1.10.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.10.0/nedo_cloth-1.10.0.zip) | 编辑 → 偏好设置 → 插件 → 右上角下拉菜单 → 从磁盘安装 |
| 3.6、4.0、4.1 | [nedo_cloth-1.10.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.10.0/nedo_cloth-1.10.0-legacy.zip) | 编辑 → 偏好设置 → 插件 → 安装 |

在文件选择器中选中 ZIP，安装后搜索 **Flexora** 并勾选。回到 3D 视图，把鼠标移到模型所在的区域，按 `N` 打开侧栏，右侧应有 **Flexora** 标签。

插件保留了 `nedo_cloth` 文件名。GitHub 的 `Source code` 压缩包用于开发，旧版 [1.5.0 完整工具包](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-1.5.0-Bundle.zip) 里的安装包也没有新版的一键安装功能。请用上表中的 1.10.0 安装包。

**在自己的布上开洞**　装好插件即可。物体模式下选中独立布面，按 **N → Flexora → 拱形破口与指尖挑起**。生成破口后，给两个空物体做向外拉开的动画。选中破口副本，指定「左棒抓点」和「右棒抓点」，点 **烘焙双棒逐针撕裂**。想单独挑起上缘，可给指尖目标位置和「勾住程度」插帧，点 **烘焙指尖续撕**。按[平面练习](Arch-tear-zh.md)可以重现轻拉和重拉的差别。两项局部烘焙均在 Blender 内运行，无需 CUDA。

## 2. 在 Windows 上一键安装 NeDO

本页后面的双手撕样布练习会用 NeDO 计算整片针织物。**如果只想回放或用双棒、指尖撕开局部布面，可以跳过这一步。** 已经看到「计算环境就绪」时可以直接到第 3 节。多个 Blender 版本可共用同一套环境。

### 先核对电脑配置

| 电脑配置 | 整片布料的 NeDO 烘焙 |
| --- | --- |
| Windows 10 或 11 x64、计算能力 8.0 及以上的 NVIDIA 显卡，以及支持 CUDA 13.0 及以上的驱动 | 支持一键安装。常见机型包括 GeForce RTX 30、40 和 50 系列。 |
| Linux x86_64 和兼容的 NVIDIA 显卡 | 仅供高级用户试用，需已有独立 64 位 Python 3.12–3.14 或兼容的外部 NeDO 环境。自动下载 Python 只支持 Windows。Linux 尚未实机验证。 |
| macOS、其他平台、GeForce RTX 20 系列、GTX，或只有 AMD、Intel 显卡或 CPU | 不支持完整 NeDO 烘焙。这个求解器需要 NVIDIA CUDA。 |

先在 [NVIDIA 显卡清单](https://developer.nvidia.com/cuda/gpus)查型号，对照 [Triton 的硬件要求](https://github.com/triton-lang/triton#compatibility)，再检查 [CUDA 驱动要求](https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html#cuda-driver)。计算能力取决于显卡本身，更新驱动无法提高它。

首次安装需要能从 GitHub Releases、PyPI 和 PyTorch 下载文件。建议系统盘预留 **15 GB** 存放依赖和临时文件，工程缓存另算。目前实机测试使用 Windows。其他系统可在兼容的 Blender 版本上尝试回放与局部工具。

### 点一次安装按钮

![首次烘焙前，Flexora 侧栏顶部显示一键安装计算环境](../docs/media/runtime-zh.png)

1. 在 3D 视图按 **N → Flexora**，点 **一键安装计算环境**。也可以展开 **编辑 → 偏好设置 → 插件 → Flexora**，在这里点同一个按钮。若 Blender 禁止联网，请先到「偏好设置 → 系统」勾选「允许联网」。
2. 保持 Blender 打开，等待插件安装并验证环境。默认下载并校验独立的 CPython 3.14.11，再安装 PyTorch 等依赖。电脑上没有 Python 也可以直接使用。无需手动安装 Python、pip 或 CUDA Toolkit，无需打开终端或填写路径。显卡驱动需要事先就绪。
3. 看到 **计算环境就绪** 后继续下一节。默认环境在 `%LOCALAPPDATA%\NeDOCloth\runtime-v1`，验证成功后自动登记。Blender 自带的 Python 保持原样。遇到问题可点 **查看日志**，按[排错指南](Troubleshooting-zh.md)检查。

## 3. 创建样布

1. 新建一个常规场景。选中默认立方体，按 `X` 确认删除，避免它挡住位于原点的样布。保留相机和灯。
2. 在「输出属性」里将帧率设为 **24 fps**，时间轴开始帧设 **1**、结束帧设 **48**。按 `Ctrl+S` 将工程保存到一个新文件夹，例如 `KnitTest/KnitTest.blend`。稍后缓存会写在旁边。
3. 让时间轴停在第 1 帧。确认 3D 视图左上角为「物体模式」。按 `N` → **Flexora** → **手撕丝袜 · 逐针编织**。这一步会在 3D 游标处放置一块布、两个带关键帧的控制器和一双手套。
4. 默认格数是 **36 × 48**，上下沿都固定。创建后立刻按 `F9` 可以改格数，第一次保留默认，先不开微纤维。按小键盘 `1` 看前视图，再按小键盘 `.` 聚焦所选物体。没有小键盘可用「视图 → 视点 → 前视图」和「视图 → 框显所选」。
5. 看一下侧栏。样布名称下方应为「丝袜 · 抽丝」，「逐针编织」已勾选，每边 1 针，估算 **1,728 针**。现在看到的源网格仍是一整块面，烘焙后才能看到分开的纱线。

![逐针样布刚创建时是完整布面。侧栏勾选逐针编织，显示约 1,728 针](../docs/media/first-swatch.png)

如果看见的只有「在物体模式选择衣物网格」，先检查是否点到了控制器。在大纲视图重新选择名称含「逐针手撕」的网格。

## 4. 烘焙和回放

1. 暂停时间轴，选中样布，在面板底部将「质量」设为 **均衡**。确认按钮上方显示 **48 帧 · 7 子步 × 12 次迭代**。样布创建时已把插件范围设为第 1–48 帧、重力设为 1.5。
2. 点 **烘焙到新物体**。侧栏会依次显示采样、启动 NeDO 和求解进度。首次计算要编译内核。等待期间保持当前场景打开，需要停止就按 `Esc` 或点「取消烘焙」。
3. 看到 **缓存就绪 1–48 帧** 后按 `Ctrl+S`。此时新结果已选中，源网格默认隐藏。视图中转动鼠标滚轮放大，能看到线圈的走向。
4. 点击时间轴的播放按钮或按空格。暂停后用 `←`、`→` 逐帧查看。若视图太慢，直接在当前帧输入框依次输入下表中的数字。

| 帧 | 观察位置 |
| --- | --- |
| 1 | 上下沿都固定，中间的线圈完整 |
| 7 | 两个抓点夹紧，指尖附近的布开始聚拢 |
| 13–24 | 看两手之间的线圈怎样拉长、断纱、脱圈。哪一帧先断由本次求解决定 |
| 27、31 | 第 27 帧开始松手，第 31 帧完全放开，布仍会回弹 |

![烘焙后第 18 帧。手套拉开中间的针织网格，侧栏显示缓存就绪](../docs/media/first-bake.png)

上图是这次练习的第 18 帧。为了看清线圈，视图背景调成了浅灰色。右侧「缓存就绪」下方的 7 处断裂和 28 处脱圈统计了整段烘焙。别在这一帧里数 7 个洞，先找左手指尖右边那几根已经松开的线。

## 5. 只改一个条件，做第二次烘焙

选中结果，记下侧栏的断裂数和脱圈数。点 **切回源网格**，取消勾选 **允许撕裂**，其余设置保持不变，再点 **烘焙到新物体**。检查两次结果的第 18 帧。第二次仍能被手拉伸，断裂计数应为 0。这样就能分清控制器给出的动作和求解器产生的断口。

每次烘焙都会创建新物体和新缓存。**显示上次结果** 只切换显示，修改参数后需要重新烘焙才能看到变化。保存并重开工程，再拖动时间轴，确认缓存路径可用。

下一步可以[自己做抓点和关键帧](Panel-zh.md)，也可以看 [WhiteStocking_MIZI 工程的做法](WhiteStocking-MIZI-zh.md)。在[完整动画](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0)中，两根圆头木棒先向两侧撑开袜面，再由一根木棒挑起破口上缘。[只看第 49–96 帧的单棒续撕](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0)。
