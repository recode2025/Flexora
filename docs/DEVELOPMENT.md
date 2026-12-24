# Flexora 维护与验证

[Flexora](https://github.com/recode2025/Flexora) 沿用 `nedo_cloth` 标识、操作符命名空间和已有计算环境，旧工程可以继续读取。用户安装和调参见[中文说明](../README_zh.md)。计算进程运行在独立 Python 环境中，Blender 里的插件只需要自带的 Python、NumPy 和 Blender API。多个 Blender 共用一套推理环境。版本变化主要由接口适配、两种安装包和实机回归覆盖。

## 固定的上游

- 基于 [zhojyu/nedo 7fdfb8c](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933)，原始推理权重为 `checkpoints/2026-12-05.pt`。
- 权重的 SHA-256 为 `2be06733c735120e89ad008b1a79e216290a3026db9b83d5cb6389e06b3c498f`。构建和加载分别核查一次，按原版配置严格加载网络权重。
- `nedo/nn/fused.py` 让 Triton 内核接收动态填充步长，用 `live_count` 排除预留区空行。Flexora 在实测的 SM 12.0 大网格上调整编码线程组和更新流水级数，其他架构保留常规配置。另在 `nedo/energy/kernels.py` 和 `nedo/energy/physical.py` 加入可选定点力累加路径。直接使用上游接口时沿用原来的浮点路径。未改训练、推理权重和演示数据。升级引擎时检查这三个文件，重测活动行、物理梯度误差和重复烘焙。
- 安装包同时保留插件 GPL-3.0-or-later、上游 Apache-2.0 与来源说明。可查阅 [NOTICE](../nedo_cloth/NOTICE.md)。局部抓握、逐指接触、高速扫掠、逐针编织、多股纱线滑移、撕裂模型、材质参数、线网预条件和 Blender 集成是本项目新增的功能。

## 1.10 一键安装与验证

普通用户在 Blender 中启用匹配的 ZIP，点 **N → Flexora → 一键安装计算环境**。插件偏好设置提供同一个入口。只回放、生成拱形破口、烘焙双棒撕裂或指尖续撕时，跳过 NeDO 环境安装。安装完整环境的硬件与平台条件见[首次烘焙指南](../wiki/First-bake-zh.md)。

- Windows 10/11 x64 使用独立进程检查默认 CUDA 设备。默认流程要求 NVIDIA 计算能力至少 8.0、驱动 API 至少 13.0，随后从 GitHub Releases 下载固定版本的独立 CPython 3.14.11。下载与解包前后的验证在 `private_python.py` 中实现。PyTorch 和其他运行库由内置的 `setup_runtime.py` 安装。建议系统盘预留 15 GB，另留工程缓存空间。
- 将安装按钮与插件注册分开。只有用户点击按钮且 Blender 允许联网时才启动下载。默认模式独立于系统 Python、环境变量 PATH 和 Blender 的包目录。已有外部解释器和手动安装用 Python 均在「计算环境高级设置」里选择。
- Linux x86_64 仅供已有独立 Python 3.12–3.14 或兼容外部环境的用户试用，未实机验证。其他平台可尝试回放和局部工具，不提供完整求解环境安装。

### 在隔离的 Blender 中复测

在开发机上构建 ZIP 后，用以下命令检查安装入口。测试程序单独设置 Blender 偏好和用户目录，并从子进程 PATH 排除系统 Python。首次运行使用不存在的工作目录。示例默认使用 Blender 5.2，其他路径可用 `--blender` 指定。

```powershell
$package = ".\dist\nedo_cloth-1.10.0.zip"
python .\tests\blender_one_click.py --package $package --work ".\.cache\runtime-dry"
```

完整验证会下载依赖、运行 CUDA 烘焙，再在同一测试目录中重新检测和卸载。下列三条命令使用同一个 ZIP 和同一份私有测试配置。

```powershell
$trial = ".\.cache\runtime-install"
python .\tests\blender_one_click.py --package $package --work $trial --install
python .\tests\blender_one_click.py --package $package --work $trial --check
python .\tests\blender_one_click.py --package $package --work $trial --uninstall
```

## 开发环境与常规检查

下列命令仅供开发者从源码运行测试，在项目根目录的 PowerShell 中执行。使用独立 64 位 Python 3.12–3.14。源码中的 `setup_runtime.py` 默认创建或复用项目 `.venv`，安装固定版本的依赖。使用 `--no-register` 时不会更新本机路径，测试安装包前通过环境变量指定解释器。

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

若移动了源码目录，可用 `python .\setup_runtime.py --env ".\.venv" --verify-only` 核验已有环境并更新登记路径。需要重建时再运行安装脚本。

从当前源码构建的两种插件 ZIP 都内置环境管理。展开 Flexora 偏好设置后，独立进程运行 `worker.py --probe` 检测依赖、CUDA 和模型。插件默认安装到 `%LOCALAPPDATA%\NeDOCloth\runtime-v1`，验证通过才登记路径。卸载测试应使用临时用户目录，确认外部虚拟环境和烘焙缓存仍然存在。

「NeDO 引擎 Python」指定的路径优先，无效时会提示修正。留空时默认依次查找 `NEDO_PYTHON`、源码旁的 `.venv` 和用户目录的 `NeDOCloth/python-v1.txt`。解除外部环境关联后，取消勾选「仅使用插件管理的环境」可恢复自动查找。`.blend` 内的自定义属性不能指定解释器。独立进程用 `-I -B -u -X utf8` 启动。

## 手撕、逐针与逐指输入检查

在 Blender 后台直接加载源码，检查样片抓握组、父级变换、场景单位、单手与重叠输入、四边面采样、手套形态键和逐指代理。此步骤无需 CUDA。将 `$b` 替换为本机可执行文件。

```powershell
$b = "C:\Blender\blender.exe"
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_grip_ui.py
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_fingers.py
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_stitch_ui.py
```

`bpy.ops.nedo_cloth.hand_example(fabric="STOCKING")` 和 `bpy.ops.nedo_cloth.hand_example(fabric="FISHNET")` 创建可烘焙的源物体。`bpy.ops.nedo_cloth.grip_controllers()` 为当前衣物已指定组、未指定控制器的手创建关键帧。`grip_tools.py` 根据抓点中心和网格法线构造拉动方向，`runtime/grip_motion.py` 生成手势。手套网格和形态键由 `nedo_cloth/grip_hands.py` 提供，独立于求解器。调用 `bpy.ops.nedo_cloth.stitch_example()` 创建逐针丝袜样布。`hand_example(fabric="FISHNET", microfibers=True)` 和 `stitch_example(microfibers=True)` 创建 4 股的手撕样布。加上 `fiber_collision=True` 启用逐股三维接触。需要保存各股轨迹时，再对源物体设置 `obj.nedo_cloth.fiber_geometry = True`。两种操作默认启用逐指碰撞，传入 `fingers=False` 可关闭接触并保留演示手套，传入 `gloves=False` 可只创建样布与空物体控制器。

## 1.9 界面翻译

Blender 的 RNA、菜单和操作符统一用英文。新增名称时，在 `property_zh.py`、`interface_zh.py` 或 `messages_zh.py` 中补齐中文。动态消息先用 `tr()` 选择模板，再填入路径和物体名称。已保存的工程可能包含任一语言的节点名称，重烘焙时需保留原引用。`tests/blender_languages.py` 会在同一个会话中切换语言、重烘焙和清空缓存。

## 1.9 双棒逐针撕裂与指尖续撕

[1.10.0 安装回放记录](validation/compatibility-1.10.json)覆盖 Blender 3.6、4.0、4.1、4.2、4.5 和 5.2。下列测试直接使用源码，独立于 NeDO 和 CUDA。最后两条命令各需一个新的输出路径，发布的练习工程用 Blender 4.5 生成。

```powershell
python -m pytest -q tests/test_arch.py tests/test_mizi_ladder.py tests/test_hook_physics.py tests/test_spread_physics.py
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/blender_arch_tool.py
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/blender_rim_lift.py
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/blender_languages.py
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/blender_run_motion.py
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/blender_hook_bake.py
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python examples/arch_demo.py -- dist/Flexora-Arch-Test.blend
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python examples/spread_demo.py -- dist/Flexora-Spread-Test.blend
```

`nedo_cloth/arch.py` 在展开平面中定义破口和纱线轮廓。`arch_tool.py` 把轮廓切入当前姿势的衣物副本。`rim_lift.py` 为布面和纱线装上实时挑起的几何节点。[MIZI](../examples/mizi/) 复用轮廓和接触节点，在共用皮肤与袜面的模型上另做投影。

### 双棒反力与逐列脱圈

`spread_physics.solve()` 读取左右抓点相对初始帧的位移 `(帧数, 2, 3)`，用米表示。沿破口弦向右为 X，沿纵纹向上为 Y，离开布面为 Z。以至少 480 Hz 插值目标，24 fps 下每帧 20 个子步。每个子步从各纵行末端递推剩余针脚的等效刚度，联立求解两处弹性抓点和受拉线圈的平衡。各列只有最前一针累计超过阈值的损伤。脱圈后，承力位置和两棒遇到的阻力随之更新。

`tips` 与 `force` 分别给出受力后的接触位移和作用在左右棒上的反力向量。对 `broken` 的最后一维求和，得到各帧九列的累计脱针数。第一列为主梯纹，后八列按 `arch.COLUMNS` 排列。列的位置和可用长度由切口形状约束，材料常数用于动画。测试应覆盖零拉距、轻重拉、单侧加力、夹持解除、强度变化和重烘焙。

`run_motion.py` 从 Blender 采样动画目标，将逐列变化写入布面和纱线副本的形态键，另存两侧接触点动画。[MIZI 特写](../examples/mizi/) 从已有 NeDO 布片缓存读取目标轨迹和起裂条件，在局部模型中求解双棒反力。这个步骤不改写 NeDO 的 PC2 缓存。

### 指尖反力与脱圈

`hook_physics.py` 在 17 × 33 的局部线圈上计算双腿张力、相邻沉降弧、针冠互锁和指腹摩擦。用弹簧表示手指让步，按接触载荷与互锁储能累计脱圈损伤。只有暴露在边缘的针才能失效。反力为模拟量，参数未经实物标定。这里的求解是局部过阻尼模型，不涉及整只手、指骨或整件衣服的动力学。

`hook_bake.py` 将世界空间的目标投影到局部布面，逐帧采样「勾住程度」，把布面和纱线位移存进独立的网格形态键。下方梯纹原有的形态键仍可编辑。重烘时复用「受力指尖」，保留其与手指的绑定。检查 3.6、4.2、4.5 和 5.2 时应覆盖改变勾住程度、单位换算、撤回、重烘、失败回滚和禁用插件重开。

[MIZI 特写](../examples/mizi/) 复用同一个局部求解器，圆头榉木棒绑定到受力后的接触点。角色的皮肤和袜面共用曲面，案例把脱针边界映射至带有原始织纹的独立布片，保留原来腿上的材质。保存工程后可以从 Blender 文本编辑器运行 `examples/mizi/retake.py`，用改动过的目标位置重新求解这一段。

## 1.6 丝袜横丝回归测试

从仓库根目录执行。将第一行的路径换成要测试的 Blender。

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
python scripts/build_addon.py
python -m pytest -q tests/test_run_opening.py tests/test_rung_detail.py
& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python tests/blender_rung_detail.py
```

默认参数为 `run_opening=0` 和 `rung_fibers=1`，回放读取原有的 `rungs.pc2`。主破口大小影响横丝在张力下的断裂长度。每根横丝设为 2–6 股后，烘焙会另写 `rung_fibers.pc2`，各股沿用对应横丝的出生帧和断裂帧。复制工程时请保留整个缓存目录。

[1.6 安装与回放记录](validation/compatibility-1.6.json)覆盖 Blender 4.5.12 和 5.2.0 的扩展包及 CPU 用例。另见 [MIZI 实际烘焙与渲染记录](validation/mizi.json)。下文的 14 个构建验证记录对应 1.5 版。

## 跨 Blender 版本验证

先构建 ZIP。默认测试本机安装的 Blender，也可以传入一个或多个可执行文件路径。Windows 下可用分号分隔的 `BLENDER_BINARIES` 补充本机自动检出的列表。

```powershell
python .\scripts\blender_matrix.py
python .\scripts\blender_matrix.py --gpu --joint --samples --report .\dist\local-validation.json
python .\scripts\blender_matrix.py --precision --joint --samples --report .\dist\precision-validation.json
python .\scripts\blender_matrix.py "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --gpu
```

Windows x64 也可按需下载已锁定 SHA-256 的[官方便携版](https://download.blender.org/release/)。仅指定 `--portable` 时只测试指定版本，重复传入可测试多个版本。`all` 覆盖 3.6.23 到 5.3.1 的 11 个官方版本，下载合计约 4.43 GB。ZIP 保存在 `.cache/blenders` 或 `--archive-dir` 指定的位置。每次读取重新核对校验值，逐个解压到临时目录，测试后释放。

```powershell
python .\scripts\blender_matrix.py --portable 3.6.23 --portable 5.3.1
python .\scripts\blender_matrix.py --portable all --gpu --joint --samples --report .\dist\new-matrix.json
```

- 每次运行给每个 Blender 独立的偏好、插件、扩展、脚本和数据目录。3.6–4.1 走旧插件安装流程，4.2 起使用扩展验证与安装命令。断言导入的模块来自隔离目录，且没有在 Blender 里导入 Torch、Warp。
- 默认的无 GPU 测试使用受控形变验证裂缝、写盘、材质、UV、颜色、子帧恢复和反向跳帧。还检查动态拓扑拒绝、菱形网眼单位换算、真实骨骼带动的独立固定目标与碰撞体。`--gpu` 调用安装包中的实际求解进程，包含七个 48 帧用例。三种拉伸样布、两种未开逐指碰撞的手撕样布，以及两种启用逐指碰撞的手撕样布。仅最后两种会启用纱线段扫掠、4 股微纤维和三维股间接触，写入 `fingers`、`fibers` 和 `fiber_collision` 统计。丝袜逐针编织并写入线圈统计，渔网输出分股几何。测试检查滑移量、两种 PC2 路径以及按需生成的分股缓存。手撕用例检查手套形态键、首次断裂是否发生在夹紧后和松手前，以及临时控制器采样文件是否清理。
- `--precision` 会启用实际 GPU 烘焙，只跑逐针丝袜和渔网两个逐指接触用例，结果标为 `precision_only=true`。用例中的 `grip`、`finger_collision`、`stitch` 分别表示局部抓握、逐指接触和逐针编织。
- `--joint` 运行双物体检查。在含中文和空格的路径中联合烘焙 3 股与 4 股织物，取消一次采样并检查清理，切换源网格和结果，改变活动物体后再次烘焙。核对两套中心线、两套分股的 PC2 哈希、跨层接触、断股计数和无插件回放。每次运行包含两次 24 帧联合烘焙。
- `--samples` 需要 `dist/NeDO_Stitches`、`dist/NeDO_Grip`、`dist/NeDO_Fitted`、`dist/NeDO_Study` 和 `dist/NeDO_Sleeves` 五个示例目录，可由下文生成或从示例包完整解压。若 `dist/Flexora_Fibers`、`dist/Flexora_Spatial` 和 `dist/Flexora_Layers` 内有同名工程，也会自动纳入。卸载插件注册后重开工程，按不同顺序跳帧，核对 PC2 坐标、几何节点和横丝显示。
- 测试结果为 JSON，包含 Blender 版本、构建哈希、内置 Python 和 NumPy 版本、每种材质的端到端耗时与安装包校验值。`errors` 非空时命令返回非零。当前 [GPU 验证记录](validation/compatibility.json) 还包含本机其他补丁版本和 5.2.2 NPR 构建。
- 用 `python .\scripts\blender_matrix.py --ui --samples` 可加测安装包的交互式取消和重烘焙。此选项额外启动一个工厂配置的专用 Blender 实例，Windows 上隐藏测试窗口。即使未传入 `--gpu`，这部分测试仍需要 CUDA 和可用的图形会话。`tests/blender_modal.py` 通过真实事件循环在求解中取消第一次烘焙，确认进程、帧及临时文件恢复，再重新烘焙并退出该测试实例。
- 在 3.6.23 和 5.3.1 用 `& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\tests\blender_joint_rollback.py` 额外测试三个物体。在最后一件的缓存副本里只保留 PC2 文件头，确认发布失败时已创建的物体、网格和节点组会回滚，原有可见性和选择保持不变。再用完整文件发布并切换整组。五股中间层关闭撕裂和分股输出，仍参与碰撞。
- 多批结果可用 `& $py .\scripts\blender_matrix.py --merge .\dist\full.json .\dist\precision.json --report .\docs\validation\compatibility.json` 合并。每个构建只选一份结果。合并时核对当前两套 ZIP 的哈希，比较同一测试中各版本记录的联合缓存和统计数，原始记录均保留。
- 验证记录中的 `cases` 为该版本的实测用例，`samples` 为已重开的示例工程。记录中带 `ui_cancel_and_rebake` 的构建还通过了同一 ZIP 的独立交互测试。Windows 下虚拟环境可能通过启动器运行实际解释器，父进程关闭管道后，独立进程直接结束并释放内存映射。此处轮询管道状态，避免同步读阻塞 DLL 初始化。

## 数据流与精度取舍

1. `capture.py` 在主线程逐帧采样依赖图。将 Blender 世界坐标转为米制 Y 向上。按网格环和面长度检查动画拓扑，避免四边面变形导致自动对角线变化时误判。静态固定目标和碰撞体仅保存一帧，动画经内存映射写盘。只在启用手撕时额外采样两个抓握通道。每个顶点的左右手权重写入 `mesh.npz` 的 `grip` 字段，控制器按帧写入 `hands.npy`，每帧两个 3×4 单精度仿射矩阵，未使用的一侧为单位矩阵。逐针模式另按未三角化的四边面记录 `quads` 和 `quad_uv`，逐指碰撞独立采样到 `fingers.npy`。
2. `runtime/mesh.py` 进行输入检查、菱形网眼构造和一致的红绿细分。每个子三角形保留来源及重心插值。UV 接缝两侧分别插值，空间顶点共享。求解使用起始帧的衣物形状作为静止参考。逐针分支转入 `runtime/stitches.py`，按共享顶点识别邻面，在每块连通面片上传播纵行方向。每面生成 `stitch_detail²` 针，每针 12 个动态点。同一横列沿网格连续，相邻横列按圈头与圈柱配对。固定组位移、局部抓握和易撕区从原四边面角点插值。
3. `runtime/engine.py` 使用上游 `ModelBuilder`、`LearnedOptimizer`、`Solver.step_many` 和接触查询。`fracture.py` 在每个断裂检测点计算疲劳和局部应变。膜面按三角形邻接关系拆开顶点扇区，网线分成带独立速度和质量的半段。`strain.py` 对较大网格用 Warp 并行计算，保留 NumPy 参考实现比对。无 DAT 的高密度面片另按抗弯与拉伸的相对刚度收紧优化步长上限，减少局部三角形的应变尖峰。相对刚度 `bending / (stretch × 中位边长²)` 大于 5 时进一步收紧，防止高密度机织布从易撕区外误裂。该限制不作用于逐针和渔网。可用 `tests/test_gpu.py -k dense_surface_fracture` 检查初裂位置。
4. `grasp.py` 从抓握开始时的已变形网格记录指间顶点相对控制器的位置。每子步按手部变换插值得到目标，在 NeDO 预测和约束投影中限制每次修正的幅度。控制器只传递抓握顶点的目标和权重。超出局部容差时更新滑移量，滑脱的点不再被拉回。松手后保留已有位置与速度。
5. `finger_capture.py` 解析手套、姿态骨或空物体。每帧每段指节胶囊保存 3×3 个单精度数，前两行为米制端点，第三行存半径、手指编号和零占位。手指编号应大于等于零且小于 2²⁴，各帧保持一致。可用同一编号将多段归为一指。
6. `runtime/fingers.py` 用指节胶囊近似手指。每子步先按 8 段一组的扫掠包围盒排除远处候选，再对线性插值的端点和半径用保守推进估算首次接触。逐指碰撞始终检测非固定点。逐针和渔网中的 `swept_contact=True` 还检测真实纱线段内部，间距计入线半径。每点或每段最多保留 2 个扫掠候选和 2 个重叠复核候选，在求解迭代中投影接触并限制切向滑动。有限次迭代、多指挤压和代理拟合仍可能造成漏检。面片模式不检查三角形内部。`fingers.swept_edges` 表示是否检查纱线段，`fingers.contact_ids` 记录至少一次触发接触的手指编号。
7. `runtime/stitches.py` 中的 `Stitches` 按面密度和线长分配质量，用跨越两个物理线段的距离约束近似抗弯，用四条辅助约束模拟每处咬合。每针首次断裂后不再新增切点，相关抗弯与咬合失效。相邻咬合可在局部张开超过阈值时继续释放。咬合松脱不计入 `cuts`。这是离散的纬编纱线模型。线圈交叉处仍使用配对约束，开启微纤维只增加束内滑移。
8. `yarns.py` 在 NeDO 目标中加入纱线能量。网线和面片横丝只承受拉伸，逐针纱线还会抵抗压缩。线网先按时间步、线距、刚度和面密度选择并行预测迭代次数，随后由 NeDO 求解。启用网结抗剪时，度数不超过 6 的网结用相邻纱线端点间的辅助拉伸约束限制角度张开。断线会解除对应的支撑。这些辅助约束不加入网格质量、断裂统计、碰撞或渲染。面片横丝用离散弧长近似碰撞体上的受力和断裂，其采样密度与逐针参数分开控制。
9. `runtime/fibers.py` 为每段真实纱线保留 2–8 股各自的轴向滑移状态，仅轴向模式下共用 NeDO 中心线的横向运动。弯曲和捻度驱动各股相对滑动。相邻股按估算压力应用库仑静摩擦与动摩擦，轴向模式每帧更新 `min(substeps, checks)` 次，全空间模式每个子步更新一次。残余剪切应变影响下一批求解使用的等效轴向刚度，峰值拉应变参与本次断裂判定。仅轴向模式保留整束断裂。全空间逐股模式忽略断股的跨截面张力。中心线断开后，滑移历史按两段长度分配。`result.json` 中的 `fibers` 记录股数、摩擦系数、捻度、分股输出开关、滑移段数、最大滑移毫米数、累计相对滑动米数及估算的摩擦功（焦耳）。
10. `buffers.py` 在保护固定点、使用 CUDA Graph 且关闭 DAT 时原位刷新质量、弯曲、邻域与图输入。超过预留顶点数时重建并插值位置、速度与优化器历史。开启 DAT 或关闭保护时走完整重建路径。
11. `runtime/cache.py` 在磁盘中按帧暂存可变拓扑。回写时点数固定，新顶点在开裂前跟随父顶点。`playback.py` 用 Mesh Cache、局部 Weld 及几何节点实现临时合并、横丝寿命、线径与倒放，播放不依赖 Python 帧处理器。逐针模式仍使用 `cloth.pc2`，在 `topology.npz` 中另存 `crossings`（每处咬合的四对点）、`released`（松脱帧，未松脱为末帧加一，支持负帧）、`above` 和 `right`（相邻线圈索引）。
12. 仅开微纤维与分股显示时，`runtime/fiber_cache.py` 根据中心线和滑移重建几何。全空间模式开启分股显示后，`runtime/cache.py` 写出每一股实际的求解位置，按出生帧将新增断头映射回原粒子。`topology.npz` 包含 `fiber_vertices`、`fiber_edges`、`fiber_tips`、`fiber_radius`，全空间缓存另有 `fiber_copies`、`fiber_owners` 等字段。整束模式按 `fiber_base` 个原始截面环计数。逐股模式的 `fiber_particle_base` 为原始粒子数，`fiber_births` 每行含帧、子步、束段编号和股编号。新增粒子按实际断股顺序紧密排列，断裂前逐帧复制对应的父粒子。即使关闭分股输出，逐股模式仍写入 `ply_events`，最后一列是本次新断股的位掩码。保留 `cloth.pc2`，回放改用 `fibers.pc2`。全空间模式保留求解的直线段，曲线插值可能改变最近距离。显示开关不影响求解。
13. `runtime/yarn_paths.py` 按纱线走向配对网结处的入边和出边，交叉通过的不同纱线使用各自的粒子。单根束段按捻度和长细比划分为 2–32 个区间，断口恰好落在中点环上。`runtime/spatial_fibers.py` 为每一股维护惯性、速度和拉伸约束。通过移动的加捻目标保持束内聚合，接触反作用回传给 NeDO。每个断面在首次断股时预留一个截面环，逐股重接端点，按断面位置分配质量并复制速度。空槽没有质量、邻边或碰撞。已断股的两臂分别回缩。线段编号不变，GPU 预留粒子按需使用。
14. `runtime/filament_contact.py` 在 GPU 上按截面区间构建 BVH，每轮按真实端点更新包围盒。对同一区间内的股对和不同区间的股对都作检查，只排除共用同一材料粒子的边。子步内沿四个端点的线性轨迹保守推进。接触对发生变化时继续检查轴线穿越，按逆质量分离并限制切向滑移。开启手指高速扫掠后，逐股对动画胶囊另做连续检测。身体碰撞和可选的 DAT 继续在 NeDO 层求解。
15. 碰撞轮数默认 3。连续检测初次冲击时保留来向，拉伸限制后重新查询受影响的邻域。GPU 上更新紧凑队列、检查收敛并退出。每帧末重建 BVH 并用静态间距复核移动的区间。局部残余接触数不超过 16,384 时可再延长一次，最多 192 轮。实时检查是否仍有穿入，达到目标立即退出。队列溢出时清空未提交的冲量。普通模式可在线性预算内扩容，CUDA Graph 直接遍历全部邻居，无固定邻居数量截断。极密集时工作量仍可能按平方增长。
16. `runtime/ply_damage.py` 分股比较真实弧长和滑移后的半段应变，每股独立累积疲劳。独立随机数流生成强度差异。按失效程度和束段编号稳定排序，每针最多选择一个断面，按触发的束段数扣除每帧预算。断面刚度乘以剩余股数比例。最后一股失效后才触发整束断裂和相应脱圈。只有部分断裂时也会继续更新端点、逆质量和碰撞。
17. 联合烘焙按源物体全名排序，在同一份逐帧依赖图里采样。`runtime/fiber_scene.py` 用各物体股数的最大公约数划分 BVH 叶节点，支持混合股数、线径和密度。子步内先预测所有物体，再用半径和、摩擦系数的几何平均和实际逆质量比求解，向各自的 NeDO 状态回传。身体碰撞和指节包仍按衣物分别配置。各物体保持独立拓扑和缓存，共用根目录和完成记录。回放构造成功后整组发布，失败则回滚。
18. `fiber_collision` 中 `same_segment` 和 `cross_segment` 按同束和跨束统计各子步第一次搜索到的接触。后者包括 `cross_object_contacts`，同一对可能出现多次。接触计数是整组统计，不能把各物体重复相加。断裂与粒子数按物体记录。`streamed_passes` 是直接遍历的轮数，`clearance_extensions` 是延长复核的次数，`clearance_budget_hits` 说明初始或帧末复核曾用完轮数，应检查输出。
19. 单次 NeDO 迭代对共享节点用固定顺序汇总或定点累加，物理力、手指和交叉股接触、反馈速度均避免不同原子浮点累加顺序放大误差。固定随机种子、同一输入、GPU 架构、驱动、浮点融合及依赖版本才适合做逐字节对照。跨设备、跨编译器或开关 CUDA Graph 需另外复查。原始文件路径、运行时间和日志不参与等同性判断。

## 基准与示例复现

1.5 的 [逐股基准](validation/benchmarks_breaks.json) 和 [1.4 同机对照](validation/benchmarks_14_control.json) 都使用相同的 48 帧双手动作。对照来自修改前的 1.4 源码，用 `--spatial --repeat 3` 生成。新版 `--breaks` 全程开启全空间碰撞，仅切换整束与逐股断裂。每个模式各跑三次。断裂数量会改变后续工作量，数据代表该动作的完整求解成本。`--breaks --stress` 额外导出三份 8 股缓存，含上下固定渔网、每边 2 针丝袜、仅固定上沿且阻尼为 1.4 的悬挂渔网。为临时缓存预留至少 3 GiB。见[压力测试](validation/breaks_stress.json)。

先构建两套 ZIP，确保 `$b` 指向 Blender 可执行文件，且 `$py` 和 `NEDO_PYTHON` 使用同一环境。独立进程依次交替使用两种安装包。下列重复试验每种材质做 6 次，每套安装包各 3 次，检查两份 PC2 的全部字节、拓扑内每个数组、裂口事件和接触计数。见[记录](validation/repeatability.json)。单独运行性能基准时应停止其他 GPU 计算和渲染。

```powershell
& $py .\scripts\verify_bakes.py --blender $b --package .\dist\nedo_cloth-1.5.0.zip --package .\dist\nedo_cloth-1.5.0-legacy.zip --repeat 6 --output .\docs\validation\repeatability.json
& $py .\scripts\benchmark_stitches.py --blender $b --breaks --repeat 3 --output .\docs\validation\benchmarks_breaks.json
& $py .\scripts\benchmark_stitches.py --blender $b --breaks --stress --output .\docs\validation\breaks_stress.json
```

1.5 双层示例由独立的针织内层和网眼外层组成。两件各 4 股、4 轮碰撞，初始层距 4 毫米。工程用 Blender 3.6.23 创建，以便旧版本打开。用 Blender 4.5.12 的 Cycles 渲染预览。将 `$legacy` 指向 3.6.23，示例目标目录应为空，已有生成物可先选另一个目标路径。逐帧审计按独立线段构建包围盒，对不同物体采用两层各自的半径和，以双精度复核最近距离。另从 PC2 读取分次断裂的实际端点，列出每股断头间距。见[联合接触检查](validation/joint_contact.json)和[指节检查](validation/joint_fingers.json)。`render_rupture.py` 校验缓存 SHA-256、材料编号与断头间距后，单独渲染同一束的两臂。画面用橙色标出第一批断股，依据框选范围转动和缩放视角，保持股间相对位置和线径。

```powershell
& $legacy --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_layers.py -- .\dist\Flexora_Layers --render
& $py .\scripts\check_spatial.py .\dist\Flexora_Layers --sweeps --strict --output .\docs\validation\joint_contact.json
& $legacy --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\render_rupture.py -- .\dist\Flexora_Layers --report .\docs\validation\joint_contact.json
& $legacy --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\check_contact.py -- .\dist\Flexora_Layers\Flexora_Layers.blend --edges --fibers --strict --output .\docs\validation\joint_fingers.json
& $b --background --factory-startup -noaudio .\dist\Flexora_Layers\Flexora_Layers.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\Flexora_Layers.mp4 --whole-frames --device OPTIX --samples 32
```

1.4 版用 `--spatial` 比较轴向与全空间两种模式，分别测试 4 股和 8 股。每边 1 针、每边 2 针和渔网共 12 种设置。使用均衡档、双手抓握、逐指碰撞和高速扫掠，关闭分股输出。全空间档每个子步搜索 3 轮。见[原始数据](validation/benchmarks_spatial.json)。`--stress` 单独导出 8 股渔网与每边 2 针的 8 股丝袜，临时目录需要约 2 GiB 空间。逐帧复核全部分股，若发生重叠则返回非零，保留[检查结果](validation/spatial_stress.json)。`tests/test_spatial_fibers.py` 检查 2–8 股与独立穷举的一致性、密集溢出处理、摩擦、近距离擦过、断头、缓存与应变反馈。

`--fibers` 采集逐针丝袜和渔网两种手套动作，按均衡档运行 12 组。每边 1 针、每边 2 针和渔网分别对照仅点扫掠、增加线段扫掠、再开启 4 股或 8 股微纤维。全程启用双手抓握与逐指碰撞，关闭分股几何。对比第 3–48 帧的同步求解耗时，排除 Blender 采样、加载、初次运行、写盘和渲染。查看 [1.3 版扫掠和微纤维基准](validation/benchmarks_fibers.json)。

不带 `--fibers` 或 `--spatial` 时，`--dense` 会对照质量档和逐指开关，共 18 组，省略 `--dense` 则为 12 组。`check_contact.py` 对保存的工程检查有效节点与指节胶囊的整帧穿透，忽略预生的断头节点。`--edges` 同时核查当帧实际存在的纱线段。任一节点或被检查的线段穿透超过 0.1 毫米时，`--strict` 返回失败。

```powershell
& $py .\scripts\benchmark_stitches.py --blender $b --spatial --repeat 3 --output .\dist\new-spatial.json
& $py .\scripts\benchmark_stitches.py --blender $b --stress --output .\dist\spatial_stress.json
& $py .\scripts\benchmark_stitches.py --blender $b --dense --fibers --repeat 3 --output .\dist\new-fibers.json
& $py .\scripts\benchmark_stitches.py --blender $b --dense --output .\dist\new-stitches.json
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python .\scripts\check_contact.py -- .\dist\NeDO_Stitches\NeDO_Stitches.blend --strict --output .\dist\new-fingers.json
```

查看 1.2 版的[求解基准](validation/benchmarks_stitches.json)和[逐指检查](validation/finger_contact.json)。同一张显卡也用于渲染时请分开执行。两种逐针密度都要检查首次断纱时刻，防止在抓点刚接触时就提前破裂。启用高密度逐针时，按波速选用 NeDO 原生惯性预测，避免在收敛前的预测阶段放大重力引起的下垂。

```powershell
& $py .\scripts\benchmark_tears.py --full --repeat 3 --output .\dist\new-benchmarks.json
```

测量前避免同时渲染或执行其他 GPU 任务。每个组合取第 3–48 帧、每帧完成同步后的独立耗时，汇总 3 次运行的均值中位数。`check_device=cpu` 表示断裂应变检查在 CPU 上，求解保持在 GPU。`disabled` 关闭撕裂。`pytorch_peak_mib` 仅统计 PyTorch 分配器的在用峰值，未计驱动、保留缓存和其他库显存。见[1.0 版双向拉伸原始记录](validation/benchmarks.json)。手撕演示单次烘焙的抓握点数、初始顶点数、预热后平均耗时和第 95 百分位耗时直接从该示例的 `result.json` 读取，用于说明该工程的量级。

在启用 `NEDO_TEST_GPU` 后执行 `& $py -m pytest -q -s tests/test_gpu.py -k across_frame_rates`，可以查看相同两秒动作在 24、30 和 60 fps 下的初裂时刻。该测试测量首次断裂检测的物理时间，独立于 PC2 整帧采样。

示例推荐使用 3.6.23 生成，以便旧版读取。脚本要求新的输出工程路径，不会覆盖现成 `.blend`。`$b` 替换为实际的 Blender 程序。`--render` 附带一张预览图。视频导出另需 ffmpeg 和空闲输出路径。`--device OPTIX` 可替换为 `--device CPU`。

```powershell
$b = "C:\Blender\blender.exe"
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_stitches.py -- .\dist\Flexora_Spatial --spatial --render
& $py .\scripts\check_spatial.py .\dist\Flexora_Spatial --sweeps --output .\dist\spatial_contact.json
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python .\scripts\check_contact.py -- .\dist\Flexora_Spatial\Flexora_Spatial.blend --edges --fibers --strict --output .\dist\spatial_fingers.json
& $b --background --factory-startup -noaudio .\dist\Flexora_Spatial\Flexora_Spatial.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\Flexora_Spatial.mp4 --device OPTIX --samples 20 --whole-frames
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_stitches.py -- .\dist\Flexora_Fibers --fibers --render
& $b --background --factory-startup --disable-autoexec --python-exit-code 1 --python .\scripts\check_contact.py -- .\dist\Flexora_Fibers\Flexora_Fibers.blend --edges --strict --output .\dist\new-fiber-contact.json
& $b --background --factory-startup -noaudio --python-exit-code 1 --python .\scripts\make_stitches.py -- .\dist\NeDO_Stitches --render
& $b --background --factory-startup -noaudio .\dist\Flexora_Fibers\Flexora_Fibers.blend --python-exit-code 1 --python .\scripts\render_preview.py -- .\dist\Flexora_Fibers.mp4 --device OPTIX --samples 12 --whole-frames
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

1.4 版 `Flexora_Spatial` 含两个分别烘焙的 4 股示例。`check_spatial.py` 用每条分股线段单独建立的 BVH 和双精度距离公式核对各帧，识别尚未断开的共用粒子。`--sweeps` 另用有向体积的三次方程和交点参数检查高速穿越，覆盖正交、平移、斜交、旋转、端点独立运动与近距离翻转。见[股间记录](validation/spatial_contact.json)。`check_contact.py --edges --fibers` 比较实际各股与指节的距离，计入股线半径，见[指节记录](validation/spatial_fingers.json)。缓存距离检查只覆盖烘焙整帧。上述测试无法保证任意运动、子帧插值及渲染表面都无穿插。

1.3 版 `Flexora_Fibers` 单独烘焙两份近景分股缓存。`--fibers --render` 生成第 21 帧的全景和第 1 帧两张局部特写。`check_contact.py --edges` 将 `fibers.pc2` 路径切换到同目录的 `cloth.pc2`，核对整帧中心线节点、线段与指节胶囊的距离，不含线径、股线表面、额外间距和子帧。参见[节点与线段检查记录](validation/fiber_contact.json)。

随版本附带的 `NeDO_Stitches` 使用 1.2 的逐指接触和逐针编织。其余四个工程复用 1.0 与 1.1 的原始缓存。五个示例都不包含 1.3 的扫掠和微纤维。用新版脚本重新生成时，逐指样布的扫掠会影响结果。替换配套资料时请同步更新 `scripts/build_addon.py` 中的录制版本及指南说明。

`tests/blender_contact.py` 按帧对实际模具三角形建立 BVH，检查顶点、面中心、网线四分点、存活横丝的端点与中点，线段扣除半径。输出[逐帧测量值](validation/contact.json)。离散测距通过仍需抽查运动与接触细节。

## 维护新版本

安装包内的中文说明由 [offline_zh.md](offline_zh.md) 生成。模板中的 `../dist/` 指向本地构建产物，`validation/` 指向验证记录。打包时两者都转换成解压目录里的相对路径。仓库首页和在线 Wiki 可独立更新。完整包里的 `SHA256SUMS.txt` 覆盖内部文件，外层同名文件只列出 GitHub Release 单独提供的 ZIP、视频和安装脚本。

1. 在隔离环境直接传入新 Blender 程序路径执行安装测试。要锁定新的 Windows 便携版，可把官方发布的 SHA-256 和文件名追加到 `scripts/blender-windows.sha256`。新版本无需改写已有的测试入口。
2. 适配时优先探测接口是否存在。UV 属性存储、几何节点接口等集中处理。注意临时求值 ID 不能跨依赖图更新保留，尤其是材质引用。
3. 同步 `nedo_cloth/__init__.py` 和 `blender_manifest.toml` 里的版本。修改 Blender 与独立进程间的协议时同步更新 `PROTOCOL`，避免将旧输入悄悄用于新求解器。
4. 构建后先跑兼容检查，再运行实际 GPU 和接触回归。核对版本、环境、首裂帧、断裂数量、几何稳定性和耗时，复核后用新报告更新 `docs/validation` 和中文文档。
5. 将已核对的报告放入 `docs/validation` 后，执行 `python .\scripts\build_addon.py --samples`。构建器检查安装包 SHA-256，核对全空间工程的分股缓存、验证报告和性能对照组。`Flexora-1.5.0-Bundle.zip` 包含两个安装包、环境脚本、中文版说明和 `Flexora.html`。五个 1.0–1.2 版示例归在 `Flexora-Samples-1.5.0.zip`。1.3 版轴向滑移和 1.4 版全空间碰撞分别归在 `Flexora-Fibers-1.5.0.zip`、`Flexora-Spatial-1.5.0.zip`。1.5 版双层工程与两套缓存归在 `Flexora-Layers-1.5.0.zip`。
6. 离线指南按录制版本展示缓存，完整分发包含八个视频，默认选中双层手撕。`--whole-frames` 将烘焙整帧重复两次以避免插值。离线播放器按每秒 24 帧、片头静止 10 帧、每步 2 张画面定位。更改导出参数时，同步检查播放器的 `fps`、`intro`、`samples` 和 `scripts/build_addon.py` 内的影片与海报对应关系。

这些命令按需执行，不会常驻、修改用户日常 Blender 偏好或自行发布任何文件。未来 Blender 版本仍需实测。

## 更新 Wiki 和案例

[英文首页](../wiki/Home.md)、[中文首页](../wiki/Home-zh.md)及六组教程保存在 `wiki/`。英文文件沿用原名，中文版加 `-zh`。标题后的第一行导航先链接同一篇的另一种语言，其余链接留在当前语言。两版的二级标题顺序要一致，方便读者从目录跳到某节后切换语言。演示链接写明 `lang=en` 或 `lang=zh`。

使用 Python 3.12 或更高版本，在文档环境安装 `python -m pip install Markdown==3.10.2`，从仓库根目录运行 `python scripts/build_wiki.py`。同时提交 Markdown 与生成的 `docs/wiki/*.html`。样式和语言切换在 `docs/wiki/wiki.css` 和 `docs/wiki/wiki.js`。本地运行 `python -m http.server 8000 --directory docs` 可预览演示站和 Wiki。

更新 GitHub Wiki 时，另外克隆 `https://github.com/recode2025/Flexora.wiki.git`，例如放到 `../Flexora.wiki`。运行 `python scripts/build_wiki.py --github-dir ../Flexora.wiki`，会同时生成 Pages 网页、转换 GitHub Wiki 的文章与配图链接，并更新双语侧栏。检查两个仓库的改动，分别提交和推送。

MIZI 案例的输入、对照组和渲染命令见 [examples/mizi](../examples/mizi/)。公开仓库仅保存复现脚本、统计、截图和渲染媒体。原始模型、贴腿渲染工程、遮罩图集和模拟缓存保留在本机。
