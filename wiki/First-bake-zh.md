# 第一次烘焙，跟着手套拉开一块针织样布

[English](First-bake.md) · [Wiki 首页](Home-zh.md) · [面板和按键](Panel-zh.md) · [常见问题](Troubleshooting-zh.md)

**界面语言**　Flexora 跟随 Blender。要对照本教程的中文按钮，在 Edit → Preferences → Interface → Translation 中选择简体中文并勾选 Interface。切回 English 即可使用英文按钮，切换时不用关闭工程或重新生成破口。

这次练习用 Flexora 1.9.0 自带的双手动作。做完后你能把时间轴拖到第 1 帧看完整线圈，向前播放看到断纱，再倒回来检查线圈从哪里开始松脱。

**只想试局部撕裂**　用 Blender 4.5 或 5.2 打开[双棒样布](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend)，按空格播放。观察两根木棒向外撑开时，破口附近的线圈怎样沿纵向脱开。另有[指尖样布](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend)，第 66 帧轻抬，第 80 帧继续撕。两份工程回放均无需插件。

**想看两层布一起撕开**，下载[带缓存的双层工程](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip)。解压整个文件夹，保留 `NeDO_Cache`，打开 `Flexora_Layers/Flexora_Layers.blend`，播放第 1–48 帧。回放可以跳过下面的安装步骤。这份成品有两层布，下面的入门练习只做一层。

## 1. 把插件装进 Blender

在 Blender 启动画面右上角查看版本号。只下载匹配的一个插件 ZIP，**保持 ZIP 格式**。

| Blender 版本 | 下载安装包 | 在 Blender 里的操作 |
| --- | --- | --- |
| 4.2 起 | [nedo_cloth-1.9.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.9.0/nedo_cloth-1.9.0.zip) | 编辑 → 偏好设置 → 插件 → 右上角下拉菜单 → 从磁盘安装 |
| 3.6、4.0、4.1 | [nedo_cloth-1.9.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.9.0/nedo_cloth-1.9.0-legacy.zip) | 编辑 → 偏好设置 → 插件 → 安装 |

在文件选择器中选中 ZIP，安装后搜索 **Flexora** 并勾选。回到 3D 视图，把鼠标移到模型所在的区域，按 `N` 打开侧栏，右侧应有 **Flexora** 标签。

安装包沿用了 `nedo_cloth` 文件名。拿到[1.5.0 完整工具包](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-1.5.0-Bundle.zip)时，先解压外层，里面的 ZIP 是 1.5.0 版。要重算双棒逐针撕裂，请安装上表的 1.9.0 版。GitHub 的 `Source code` 压缩包不适用于这个安装入口。

**在自己的布上开洞**　装好插件即可。物体模式下选中独立布面，按 **N → Flexora → 拱形破口与指尖挑起**。生成破口后，给两个空物体做向外拉开的动画。选中破口副本，指定「左棒抓点」和「右棒抓点」，点 **烘焙双棒逐针撕裂**。想单独挑起上缘，可给指尖目标位置和「勾住程度」插帧，点 **烘焙指尖续撕**。按[平面练习](Arch-tear-zh.md)可以重现轻拉和重拉的差别。两项局部烘焙均在 Blender 内运行，无需 CUDA。

## 2. 配置 NeDO 烘焙环境

以下步骤适用于 Windows。要继续本页的双手逐针编织练习，需要 NVIDIA 显卡、支持 CUDA 13 的驱动，以及独立的 64 位 Python 3.12、3.13 或 3.14。已经用旧版登记过可用的 NeDO 环境，可以直接试第 3 步。多个 Blender 版本可以共用它。

### 在 Flexora 偏好设置中安装

打开「编辑 → 偏好设置 → 插件」，展开 **Flexora**。插件会在后台检测已有环境与 CUDA。「NeDO 引擎 Python」留空即可使用已登记环境，也可以手动指定已有环境的 `Scripts\python.exe`。

缺少环境时，允许 Blender 联网，点 **安装计算环境**。插件会自动查找独立 Python，找不到时在「安装用 Python」中选择它的 `python.exe`。首次安装会下载 PyTorch 等依赖。看到「计算环境已就绪」后，继续第 3 步。检测失败时先看[环境检查](Troubleshooting-zh.md)。

### 早先下载的安装包没有环境管理按钮怎么办？

上表中的两个 v1.9.0 安装包都能在偏好设置中管理计算环境。若要继续使用早先下载的插件，也可以按下面的步骤登记环境。

1. 下载 [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.9.0/setup_runtime.py)。记住保存的文件夹。
2. 用文件资源管理器打开该文件夹，在地址栏输入 `powershell` 并回车。这样终端就开在脚本所在位置。
3. 运行下面的第一行。结果应包含上面列出的 Python 版本，末尾数字应为 `64`。确认后运行第二行。

```powershell
python -c "import sys, struct; print(sys.version.split()[0], struct.calcsize('P') * 8)"
python .\setup_runtime.py
```

第一次会联网下载 PyTorch 等依赖，等到出现 `Registered for NeDO Cloth` 和 `NeDO Python`，记下最后一行给出的 `python.exe` 路径。独立环境装在 `%LOCALAPPDATA%\NeDOCloth\runtime-v1`，Blender 自带的 Python 保持原样。

回 Blender，打开「编辑 → 偏好设置 → 插件」，展开 **Flexora**。让 **NeDO 引擎 Python** 留空以使用已登记环境。面板如果仍显示「未找到独立 NeDO 环境」，在这个字段指定上一段记下的 `python.exe`，再看路径是否正确。脚本运行报错时，先看[环境检查](Troubleshooting-zh.md)。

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

下一步可以[自己做抓点和关键帧](Panel-zh.md)，也可以看 [WhiteStocking_MIZI 工程的做法](WhiteStocking-MIZI-zh.md)。在[完整动画](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.9.0)中，两根圆头木棒先向两侧撑开袜面，再由一根木棒挑起破口上缘。[只看第 49–96 帧的单棒续撕](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.9.0)。
