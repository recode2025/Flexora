# Flexora 维护与验证

用户安装和调参见[中文说明](../README_zh.md)。Flexora 1.2 沿用 Blender 插件名 NeDO Cloth 和模块名 `nedo_cloth`。计算进程运行在独立 Python 环境中，Blender 里的插件只需要自带的 Python、NumPy 和 Blender API。多个 Blender 共用一套推理环境。版本变化主要由接口适配、两种安装包和实机回归覆盖。

## 固定的上游

- 基于 [zhojyu/nedo 7fdfb8c](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933)，原始推理权重为 `checkpoints/2026-12-05.pt`。
- 权重的 SHA-256 为 `2be06733c735120e89ad008b1a79e216290a3026db9b83d5cb6389e06b3c498f`。构建和加载分别核查一次，按原版配置严格加载网络权重。
- 唯一修改的上游源文件为 `nedo/nn/fused.py`。让 Triton 内核接收动态填充步长，并用 `live_count` 排除未使用的预留行。上游的训练、权重和演示数据没有改动。更新引擎时对照该文件检查差异，重测活动行与原始迭代的一致性。
- 安装包同时保留插件 GPL-3.0-or-later、上游 Apache-2.0 与来源说明。可查阅 [NOTICE](../nedo_cloth/NOTICE.md)。局部抓握、逐指接触、逐针编织、撕裂模型、材质参数、线网预条件和 Blender 集成是本项目新增的功能。

## 开发环境与常规检查

下列命令在项目根目录的 PowerShell 中执行。使用独立 64 位 Python 3.12–3.14。`setup_runtime.py` 创建或复用专用环境，安装固定版本的依赖。使用 `--no-register` 时不会更新本机路径，测试安装包前通过环境变量指定解释器。

```powershell
python .\setup_runtime.py --no-register
$py = (Resolve-Path .\.venv\Scripts\python.exe).ProviderPath
$env:NEDO_PYTHON = $py
& $py -m pip install pytest ruff
& $py -m ruff check --target-version py310 nedo_cloth scripts tests setup_runtime.py
& $py -m pytest -q tests
$env:NEDO_TEST_GPU = "1"
& $py -m pytest -q tests
python .\scripts\build_addon.py
```

安装包的计算环境查找顺序为插件偏好设置、`NEDO_PYTHON`、源码旁的 `.venv`、用户目录的 `NeDOCloth/python-v1.txt`。显式指定的偏好路径无效时会提示修正。`.blend` 内的自定义属性不能指定解释器。独立进程用 `-I -B -u -X utf8` 启动。

## 手撕、逐针与逐指输入检查

在 Blender 后台直接加载源码，检查样片抓握组、父级变换、场景单位、单手与重叠输入、四边面采样、手套形态键和逐指代理。此步骤无需 CUDA。将 `$b` 替换为本机可执行文件。

```powershell
$b = "C:\Blender\blender.exe"
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_grip_ui.py
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_fingers.py
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_stitch_ui.py
```

`bpy.ops.nedo_cloth.hand_example(fabric="STOCKING")` 和 `bpy.ops.nedo_cloth.hand_example(fabric="FISHNET")` 创建可烘焙的源物体。`bpy.ops.nedo_cloth.grip_controllers()` 为当前衣物已指定组、未指定控制器的手创建关键帧。`grip_tools.py` 根据抓点中心和网格法线构造拉动方向，`runtime/grip_motion.py` 生成手势。手套网格和形态键由 `nedo_cloth/grip_hands.py` 提供，独立于求解器。调用 `bpy.ops.nedo_cloth.stitch_example()` 创建逐针丝袜样布。`hand_example` 和 `stitch_example` 默认启用逐指碰撞，传入 `fingers=False` 可关闭接触并保留演示手套，传入 `gloves=False` 可只创建样布与空物体控制器。

## 跨 Blender 版本验证

先构建 ZIP。默认测试本机安装的 Blender，也可以传入一个或多个可执行文件路径。Windows 下可用分号分隔的 `BLENDER_BINARIES` 补充本机自动检出的列表。

```powershell
python .\scripts\blender_matrix.py
python .\scripts\blender_matrix.py --gpu --samples --report .\dist\local-validation.json
python .\scripts\blender_matrix.py --precision --samples --report .\dist\precision-validation.json
python .\scripts\blender_matrix.py "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --gpu
```

Windows x64 也可按需下载已锁定 SHA-256 的[官方便携版](https://download.blender.org/release/)。仅指定 `--portable` 时只测试指定版本，重复传入可测试多个版本。`all` 覆盖 3.6.23 到 5.3.1 的 11 个官方版本，下载合计约 4.43 GB。ZIP 保存在 `.cache/blenders` 或 `--archive-dir` 指定的位置。每次读取重新核对校验值，逐个解压到临时目录，测试后释放。

```powershell
python .\scripts\blender_matrix.py --portable 3.6.23 --portable 5.3.1
python .\scripts\blender_matrix.py --portable all --gpu --samples --report .\dist\new-matrix.json
```

- 每次运行给每个 Blender 独立的偏好、插件、扩展、脚本和数据目录。3.6–4.1 走旧插件安装流程，4.2 起使用扩展验证与安装命令。断言导入的模块来自隔离目录，且没有在 Blender 里导入 Torch、Warp。
- 默认的无 GPU 测试使用受控形变验证裂缝、写盘、材质、UV、颜色、子帧恢复和反向跳帧。还检查动态拓扑拒绝、菱形网眼单位换算、真实骨骼带动的独立固定目标与碰撞体。`--gpu` 调用安装包中的实际求解进程，包含七个 48 帧用例。三种拉伸样布、两种未开逐指碰撞的手撕样布，以及两种启用逐指碰撞的手撕样布。仅最后两种会写入手指接触统计，其中丝袜还会逐针编织并写入线圈统计。手撕用例检查手套形态键、首次断裂是否发生在夹紧后和松手前，以及临时控制器采样文件是否清理。
- `--precision` 会启用实际 GPU 烘焙，只跑逐针丝袜和渔网两个逐指接触用例，结果标为 `precision_only=true`。用例中的 `grip`、`finger_collision`、`stitch` 分别表示局部抓握、逐指接触和逐针编织。
- `--samples` 需要 `dist/NeDO_Stitches`、`dist/NeDO_Grip`、`dist/NeDO_Fitted`、`dist/NeDO_Study` 和 `dist/NeDO_Sleeves` 五个示例目录，可由下文生成或从示例包完整解压。卸载插件注册后重开工程，按不同顺序跳帧，核对 PC2 坐标、几何节点和横丝显示。
- 测试结果为 JSON，包含 Blender 版本、构建哈希、内置 Python 和 NumPy 版本、每种材质的端到端耗时与安装包校验值。`errors` 非空时命令返回非零。当前 [GPU 验证记录](validation/compatibility.json) 还包含本机其他补丁版本和 5.2.2 NPR 构建。
- 用 `python .\scripts\blender_matrix.py --ui --samples` 可加测安装包的交互式取消和重烘焙。此选项额外启动一个工厂配置的专用 Blender 实例，Windows 上隐藏测试窗口。即使未传入 `--gpu`，这部分测试仍需要 CUDA 和可用的图形会话。`tests/blender_modal.py` 通过真实事件循环在求解中取消第一次烘焙，确认进程、帧及临时文件恢复，再重新烘焙并退出该测试实例。
- 验证记录中的 `cases` 为该版本的实测用例，`samples` 为已重开的示例工程。记录中带 `ui_cancel_and_rebake` 的构建还通过了同一 ZIP 的独立交互测试。Windows 下虚拟环境可能通过启动器运行实际解释器，父进程关闭管道后，独立进程直接结束并释放内存映射。此处轮询管道状态，避免同步读阻塞 DLL 初始化。

## 数据流与精度取舍

1. `capture.py` 在主线程逐帧采样依赖图。将 Blender 世界坐标转为米制 Y 向上。按网格环和面长度检查动画拓扑，避免四边面变形导致自动对角线变化时误判。静态固定目标和碰撞体仅保存一帧，动画经内存映射写盘。只在启用手撕时额外采样两个抓握通道。每个顶点的左右手权重写入 `mesh.npz` 的 `grip` 字段，控制器按帧写入 `hands.npy`，每帧两个 3×4 单精度仿射矩阵，未使用的一侧为单位矩阵。逐针模式另按未三角化的四边面记录 `quads` 和 `quad_uv`，逐指碰撞独立采样到 `fingers.npy`。
2. `runtime/mesh.py` 进行输入检查、菱形网眼构造和一致的红绿细分。每个子三角形保留来源及重心插值。UV 接缝两侧分别插值，空间顶点共享。求解使用起始帧的衣物形状作为静止参考。逐针分支转入 `runtime/stitches.py`，按共享顶点识别邻面，在每块连通面片上传播纵行方向。每面生成 `stitch_detail²` 针，每针 12 个动态点。同一横列沿网格连续，相邻横列按圈头与圈柱配对。固定组位移、局部抓握和易撕区从原四边面角点插值。
3. `runtime/engine.py` 使用上游 `ModelBuilder`、`LearnedOptimizer`、`Solver.step_many` 和接触查询。`fracture.py` 在每个断裂检测点计算疲劳和局部应变。膜面按三角形邻接关系拆开顶点扇区，网线分成带独立速度和质量的半段。`strain.py` 对较大网格用 Warp 并行计算，保留 NumPy 参考实现比对。无 DAT 的高密度面片另按抗弯与拉伸的相对刚度收紧优化步长上限，减少局部三角形的应变尖峰。可用 `tests/test_gpu.py -k dense_surface_fracture` 检查初裂位置。
4. `grasp.py` 从抓握开始时的已变形网格记录指间顶点相对控制器的位置。每子步按手部变换插值得到目标，在 NeDO 预测和约束投影中限制每次修正的幅度。控制器只传递抓握顶点的目标和权重。超出局部容差时更新滑移量，滑脱的点不再被拉回。松手后保留已有位置与速度。
5. `finger_capture.py` 解析手套、姿态骨或空物体。每帧每段指节胶囊保存 3×3 个单精度数，前两行为米制端点，第三行存半径、手指编号和零占位。手指编号应大于等于零且小于 2²⁴，各帧保持一致。可用同一编号将多段归为一指。
6. `runtime/fingers.py` 在 GPU 上每子步搜索相邻胶囊，为每个未固定粒子保留两个候选，在迭代中投影接触并限制切向滑动。用前后偏移量近似扫掠，存在高速漏检风险。手指碰撞不逐三角形检查手套表面。纱线模式的接触间距含线半径。报告的 `contact_ids` 记录至少一次触发接触的手指编号，不要求全部手指碰到。
7. `runtime/stitches.py` 中的 `Stitches` 按面密度和线长分配质量，用跨越两个物理线段的距离约束近似抗弯，用四条辅助约束模拟每处咬合。每针首次断裂后不再新增切点，相关抗弯与咬合失效。相邻咬合可在局部张开超过阈值时继续释放。咬合松脱不计入 `cuts`。这是离散的纬编纱线模型，未求解纱线连续穿行、接触面上的完整摩擦滑移或多股纤维。
8. `yarns.py` 在 NeDO 目标中加入纱线能量。网线和面片横丝只承受拉伸，逐针纱线还会抵抗压缩。线网先按时间步、线距、刚度和面密度选择并行预测迭代次数，随后由 NeDO 求解。启用网结抗剪时，度数不超过 6 的网结用相邻纱线端点间的辅助拉伸约束限制角度张开。断线会解除对应的支撑。这些辅助约束不加入网格质量、断裂统计、碰撞或渲染。面片横丝用离散弧长近似碰撞体上的受力和断裂，其采样密度与逐针参数分开控制。
9. `buffers.py` 在保护固定点、使用 CUDA Graph 且关闭 DAT 时原位刷新质量、弯曲、邻域与图输入。超过预留顶点数时重建并插值位置、速度与优化器历史。开启 DAT 或关闭保护时走完整重建路径。
10. `runtime/cache.py` 在磁盘中按帧暂存可变拓扑。回写时点数固定，新顶点在开裂前跟随父顶点。`playback.py` 用 Mesh Cache、局部 Weld 及几何节点实现临时合并、横丝寿命、线径与倒放，播放不依赖 Python 帧处理器。逐针模式仍使用 `cloth.pc2`，在 `topology.npz` 中另存 `crossings`（每处咬合的四对点）、`released`（松脱帧，未松脱为末帧加一，支持负帧）、`above` 和 `right`（相邻线圈索引）。

## 基准与示例复现

用同一套真实手套动作对照逐指开关。下列命令采集两种样布，依次跑 18 组 48 帧求解，保持抓握开启。省略 `--dense` 时只测 12 组。另一个命令对已保存的工程检查有效节点与指节胶囊的整帧穿透，忽略预生的断头节点。超过 0.1 毫米时 `--strict` 返回失败。

```powershell
& $py .\scripts\benchmark_stitches.py --blender $b --dense --output .\dist\new-stitches.json
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python .\scripts\check_contact.py -- .\dist\NeDO_Stitches\NeDO_Stitches.blend --strict --output .\dist\new-fingers.json
```

查看本次的[求解基准](validation/benchmarks_stitches.json)和[逐指检查](validation/finger_contact.json)。同一张显卡也用于渲染时请分开执行。两种逐针密度都要检查首次断纱时刻，防止在抓点刚接触时就提前破裂。启用高密度逐针时，按波速选用 NeDO 原生惯性预测，避免在收敛前的预测阶段放大重力引起的下垂。

```powershell
& $py .\scripts\benchmark_tears.py --full --repeat 3 --output .\dist\new-benchmarks.json
```

测量前避免同时渲染或执行其他 GPU 任务。每个组合取第 3–48 帧、每帧完成同步后的独立耗时，汇总 3 次运行的均值中位数。`check_device=cpu` 表示断裂应变检查在 CPU 上，求解保持在 GPU。`disabled` 关闭撕裂。`pytorch_peak_mib` 仅统计 PyTorch 分配器的在用峰值，未计驱动、保留缓存和其他库显存。见[1.0 版双向拉伸原始记录](validation/benchmarks.json)。手撕演示单次烘焙的抓握点数、初始顶点数、预热后平均耗时和第 95 百分位耗时直接从该示例的 `result.json` 读取，用于说明该工程的量级。

在启用 `NEDO_TEST_GPU` 后执行 `& $py -m pytest -q -s tests/test_gpu.py -k across_frame_rates`，可以查看相同两秒动作在 24、30 和 60 fps 下的初裂时刻。该测试测量首次断裂检测的物理时间，独立于 PC2 整帧采样。

示例推荐使用 3.6.23 生成，以便旧版读取。脚本要求新的输出工程路径，不会覆盖现成 `.blend`。`$b` 替换为实际的 Blender 程序。`--render` 附带一张预览图。视频导出另需 ffmpeg 和空闲输出路径。`--device OPTIX` 可替换为 `--device CPU`。

```powershell
$b = "C:\Blender\blender.exe"
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_stitches.py -- .\dist\NeDO_Stitches --render
& $b --background --factory-startup -noaudio .\dist\NeDO_Stitches\NeDO_Stitches.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\NeDO_Stitches.mp4 --device OPTIX --samples 16
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_grip.py -- .\dist\NeDO_Grip --render
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_grip_form.py -- .\dist\NeDO_Fitted --render
& $b --background --factory-startup -noaudio .\dist\NeDO_Fitted\NeDO_Fitted.blend --python-exit-code 1 --python .\tests\blender_contact.py -- .\dist\new-fitted.json
& $b --background --factory-startup -noaudio .\dist\NeDO_Fitted\NeDO_Fitted.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\NeDO_Fitted.mp4 --device OPTIX --samples 10
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_demo.py -- .\dist\NeDO_Study --render
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_sleeves.py -- .\dist\NeDO_Sleeves --render
& $b --background --factory-startup -noaudio .\dist\NeDO_Sleeves\NeDO_Sleeves.blend --python-exit-code 1 --python .\tests\blender_contact.py -- .\dist\new-contact.json
& $b --background --factory-startup -noaudio .\dist\NeDO_Grip\NeDO_Grip.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\NeDO_Grip.mp4 --device OPTIX --samples 32
& $b --background --factory-startup -noaudio .\dist\NeDO_Study\NeDO_Study.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\NeDO_Preview.mp4 --device OPTIX --samples 32
& $b --background --factory-startup -noaudio .\dist\NeDO_Sleeves\NeDO_Sleeves.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\NeDO_Sleeves.mp4 --device OPTIX --samples 32
```

随版本附带的 `NeDO_Stitches` 使用 1.2 的逐指接触和逐针编织。其余四个工程复用 1.0 与 1.1 的原始缓存。用最新版脚本重新生成可能得到不同结果，尤其是新版手撕按钮默认创建的手套带有逐指碰撞代理。

`tests/blender_contact.py` 按帧对实际模具三角形建立 BVH，检查顶点、面中心、网线四分点、存活横丝的端点与中点，线段扣除半径。输出[逐帧测量值](validation/contact.json)。离散测距通过仍需抽查运动与接触细节。

## 维护新版本

1. 在隔离环境直接传入新 Blender 程序路径执行安装测试。要锁定新的 Windows 便携版，可把官方发布的 SHA-256 和文件名追加到 `scripts/blender-windows.sha256`。新版本无需改写已有的测试入口。
2. 适配时优先探测接口是否存在。UV 属性存储、几何节点接口等集中处理。注意临时求值 ID 不能跨依赖图更新保留，尤其是材质引用。
3. 同步 `nedo_cloth/__init__.py` 和 `blender_manifest.toml` 里的版本。修改 Blender 与独立进程间的协议时同步更新 `PROTOCOL`，避免将旧输入悄悄用于新求解器。
4. 构建后先跑兼容检查，再运行实际 GPU 和接触回归。核对版本、环境、首裂帧、断裂数量、几何稳定性和耗时，复核后用新报告更新 `docs/validation` 和中文文档。
5. 执行 `python .\scripts\build_addon.py --samples` 生成安装包、示例归档、说明与校验值。分发验证报告时构建器会核查安装包哈希，防止把旧版报告配给新代码。可从本版 [示例包](https://github.com/recode2025/Flexora/releases/download/v1.2.0/Flexora-1.2.0-Samples.zip) 恢复示例目录，再将 [Release](https://github.com/recode2025/Flexora/releases/tag/v1.2.0) 的五个 MP4 放入 `dist/`。五个 MP4 和验证报告都就绪时，还会用 `docs/guide.html`、抓握时段、首裂帧和性能数据生成离线预览页与便携工具包。离线播放器按每秒 24 帧、片头静止 10 帧、每步 2 张画面定位。若更改导出参数，同步更新播放器中的 `fps`、`intro` 和 `samples`，并核对 `scripts/build_addon.py` 的影片与海报对应关系。

这些命令按需执行，不会常驻、修改用户日常 Blender 偏好或自行发布任何文件。未来 Blender 版本仍需实测。
