"""Persistent scene controls and material presets. No solver dependencies."""
import math
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from .runtime.settings import FABRICS, QUALITY, Settings

MATERIAL_ITEMS = [
    ("WOVEN", "普通衣料", "沿局部张力开裂，保留裂缝两侧的面"),
    ("STOCKING", "丝袜 · 抽丝", "沿针织纵行扩展，残余横丝拉紧后再断开"),
    ("FISHNET", "渔网袜 · 逐线", "每条原始网格边都是纱线，断开后生成两个可回弹的线头"),
]


def _material(self, context):
    for key, value in FABRICS[self.fabric].items():
        if key == "radius":
            self.radius_mm = value * 1000
        else:
            setattr(self, key, value)


def _mesh(self, obj):
    return obj is not None and obj.type == "MESH" and obj != self.id_data


def _hand(self, obj):
    return obj is not None and obj != self.id_data


class NEDO_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    python_path: StringProperty(
        name="NeDO 引擎 Python", subtype="FILE_PATH",
        description="独立环境的 python.exe 或 python。留空时使用已登记的本机环境")
    installer_python: StringProperty(
        name="安装用 Python", subtype="FILE_PATH",
        description="独立的 64 位 Python 3.12–3.14，留空时自动查找。只用于创建环境")
    managed_only: BoolProperty(
        name="仅使用插件管理的环境", default=False,
        description="关闭后恢复自动查找外部环境，手动选择的 Python 始终优先")

    def draw(self, context):
        from .runtime_ui import draw_preferences
        draw_preferences(self, context)


class NEDO_PG_cloth(bpy.types.PropertyGroup):
    arch_panel: BoolProperty(name="拱形破口与指尖挑起", default=False)
    arch_width_mm: FloatProperty(name="破口宽 (毫米)", min=2, max=500, default=36)
    arch_height: FloatProperty(name="拱高 / 宽", min=.15, max=.55, default=.351, precision=3)
    arch_offset: FloatProperty(name="梯纹左右偏移", min=-.33, max=.33, default=-.265, precision=3,
                               description="相对宽度，负值向左，正值向右")
    arch_length: FloatProperty(name="梯纹长 / 宽", min=.30, max=1.8, default=1.425, precision=3)
    arch_roll: FloatProperty(name="绕法线旋转", default=0, subtype="ANGLE")
    arch_radius_mm: FloatProperty(name="指腹影响半径 (毫米)", default=14, min=1, max=500)
    arch_reach_mm: FloatProperty(name="松脱高度 (毫米)", default=28, min=1, max=500,
                                description="指尖抬得太远时让布边平顺滑脱")
    arch_finger: PointerProperty(name="指尖接触点", type=bpy.types.Object,
                                 description="原点对准指腹接触处。留空时自动创建空物体")
    hook_engage: FloatProperty(name="勾住程度", default=1.0, min=0, max=1, subtype="FACTOR",
                                description="给进入、退出动作插帧。0 时松开，1 时指腹完全勾住布边")
    hook_radius_mm: FloatProperty(name="指腹半径 (毫米)", default=7, min=0.5, max=60,
                                  description="参与局部线圈接触的指腹尺寸")
    hook_strength: FloatProperty(name="断裂载荷倍率", default=1.0, min=0.1, max=8.0,
                                 description="调低时线圈更容易脱开，调高时可以承受更大的拉力")
    hook_stiffness: FloatProperty(name="指尖刚度倍率", default=1.0, min=0.1, max=5.0,
                                  description="越低越容易被纱线拉住，越高越接近目标位置")
    arch_pull_a: PointerProperty(name="左手抓点", type=bpy.types.Object)
    arch_pull_b: PointerProperty(name="右手抓点", type=bpy.types.Object)
    last_take: StringProperty(name="上次结果", options={"HIDDEN"})
    fabric: EnumProperty(name="织物", items=MATERIAL_ITEMS, default="WOVEN", update=_material)
    net_source: EnumProperty(name="网眼来源", default="EDGES", items=[
        ("EDGES", "原始网格边", "一条网格边对应一段真实纱线，包括无面的线网"),
        ("DIAMOND", "面转菱形网眼", "连接每个面相邻边的中点。适合规则四边面，继承固定组和易撕区")])
    stitch: BoolProperty(name="逐针编织", default=False,
                         description="由规则四边面生成针织线圈，按纱线求解。关闭时使用布面和残留横丝")
    stitch_detail: IntProperty(name="每边针数", min=1, max=3, default=1,
                               description="每个四边面沿两轴分别细分，1、2、3 对应每面 1、4、9 针")
    stitch_lock: FloatProperty(name="线圈咬合", min=.05, max=2, default=.65,
                               description="相邻线圈的咬合强度")
    stitch_bend: FloatProperty(name="纱线抗弯", min=0, max=1, default=.12,
                               description="弯折线圈时的阻力")
    microfibers: BoolProperty(name="微纤维", default=False,
                              description="对逐针丝袜和渔网袜中的纱线启用多股纤维模拟")
    fiber_count: IntProperty(name="每束股数", min=2, max=8, default=4,
                             description="一束纱线中的纤维股数")
    fiber_friction: FloatProperty(name="纤维间摩擦", min=0, max=2, default=.35,
                                   description="纤维之间相对滑动时的摩擦")
    fiber_twist: FloatProperty(name="捻度 (捻/米)", min=0, max=500, default=24.,
                               description="纱线每米的加捻圈数，设为 0 时不加捻")
    fiber_collision: BoolProperty(name="全空间独立碰撞", default=False,
                                  description="连续检测同束、跨束与断头接触。多选后可联合烘焙物体间碰撞")
    fiber_iterations: IntProperty(name="纤维碰撞轮数", min=1, max=16, default=3,
                                  description="每子步重新搜索接触的轮数。预览可用 1–2 轮，密集交叠建议 4–6 轮")
    fiber_breaks: BoolProperty(name="逐股独立断裂", default=True,
                               description="按各股实际伸长、摩擦和疲劳分别断裂，余股继续受力，最后一股断开后释放整束")
    fiber_variation: FloatProperty(name="股间强度差异", min=0., max=.6, default=.16, subtype="FACTOR",
                                   description="按随机种子分配各股强度浮动范围。设为 0 时仍按各股受力分别断裂")
    fiber_geometry: BoolProperty(name="近景分股几何", default=False,
                                 description="单独显示各股纤维。仅在微纤维模式下生效，近景使用时会增加几何量")
    pin_group: StringProperty(name="固定组", description="权重至少为 0.5 的顶点跟随动画")
    pin_driver: PointerProperty(name="固定目标", type=bpy.types.Object, poll=_mesh,
                                description="可选。同拓扑动画网格，留空则读取衣物自身的动画")
    weak_group: StringProperty(name="易撕区", description="权重从 0 到 1，最大可将断裂应变降低 72%，同时限定局部细分区域")
    collider: PointerProperty(name="碰撞体", type=bpy.types.Object, poll=_mesh,
                              description="可带骨骼和形态键的网格物体，模拟期间需保持拓扑一致")
    finger_collision: BoolProperty(name="逐指碰撞", default=False,
                                   description="用随指节运动的胶囊体计算接触，可独立于局部抓握启用")
    swept_contact: BoolProperty(name="高速扫掠", default=True,
                                description="额外检查指节与整段纱线的相对运动，减少高速穿插。关闭后仍保留逐点扫掠")
    finger_collection: PointerProperty(name="手指集合", type=bpy.types.Collection,
                                       description="含手指骨架或指节空物体的集合。留空时读取手撕样布自带的手套")
    finger_margin_mm: FloatProperty(name="指面间距 (毫米)", min=0, max=10, default=.4, precision=3,
                                    description="手指碰撞代理与织物之间的额外间距，与身体碰撞间距独立")
    finger_friction: FloatProperty(name="接触摩擦", min=0, max=2, default=.45,
                                   description="手指与织物接触时的摩擦，单独调整局部抓握的指腹摩擦可控制滑脱")
    grip: BoolProperty(name="手撕 · 局部抓握", default=False,
                       description="按控制器动作拉扯局部顶点，支持单手、双手和松手回弹")
    grip_left_group: StringProperty(name="左手组", description="左指抓住的顶点，权重决定夹持程度")
    grip_right_group: StringProperty(name="右手组", description="右指抓住的顶点，不能与左手或固定组的有效顶点重叠")
    grip_left: PointerProperty(name="左手控制器", type=bpy.types.Object, poll=_hand,
                               description="跟随物体的世界变换。可选绑定到手指骨骼的空物体")
    grip_right: PointerProperty(name="右手控制器", type=bpy.types.Object, poll=_hand,
                                description="跟随物体的世界变换。可选绑定到手指骨骼的空物体")
    grip_strength: FloatProperty(name="夹持力", min=0, max=2, default=1.0,
                                  description="抓握时的夹持强度，0 表示不施力")
    grip_friction: FloatProperty(name="指腹摩擦", min=0, max=2, default=.8,
                                  description="数值越小越容易滑脱，0 表示完全滑脱")
    grip_start: IntProperty(name="开始抓握帧", default=1, min=-1048574, max=1048574)
    grip_close: IntProperty(name="夹紧帧", default=7, min=-1048574, max=1048574)
    grip_release: IntProperty(name="开始松手帧", default=27, min=-1048574, max=1048574,
                                description="设为 0 则保持抓握到烘焙结束")
    grip_end: IntProperty(name="完全松开帧", default=31, min=-1048574, max=1048574)
    tearing: BoolProperty(name="允许撕裂", default=True)
    tear_ratio: FloatProperty(name="断裂拉伸比", min=1.01, max=10, default=1.42, precision=3,
                              description="1.42 表示相对静长拉长 42%，另受方向、易撕区和疲劳影响")
    fatigue: FloatProperty(name="疲劳时间 (秒)", min=0, max=60, default=.32, precision=3,
                           description="接近断裂强度时累计损伤。0 仅按即时拉伸判断")
    anisotropy: FloatProperty(name="方向性", min=0, max=1, default=.12,
                              description="增大后更倾向沿选定织纹开裂，降低横向扩散")
    grain: EnumProperty(name="抽丝方向", default="V", items=[
        ("V", "UV · V 方向", "沿活动 UV 的 V 轴，无有效 UV 时回退到物体 Z 轴"),
        ("U", "UV · U 方向", "沿活动 UV 的 U 轴，无有效 UV 时回退到物体 Z 轴"),
        ("Z", "物体 Z 轴", "按起始帧局部 Z 轴"), ("X", "物体 X 轴", "按起始帧局部 X 轴"),
        ("Y", "物体 Y 轴", "按起始帧局部 Y 轴")])
    propagation: FloatProperty(name="裂尖扩展", min=0, max=.90, default=.30,
                               description="裂尖附近的强度折减，卸载后不再自动扩展")
    scatter: FloatProperty(name="强度差异", min=0, max=.6, default=.055, precision=3)
    seed: IntProperty(name="随机种子", min=0, default=17)
    limit: IntProperty(name="每帧断裂上限", min=1, max=4096, default=12,
                       description="限制每帧新断开的边数。过低可能使快速撕裂延后")
    protect_pins: BoolProperty(name="保护固定点", default=True,
                               description="保护含固定点的三角形或纱线段，并允许无自碰撞时复用 GPU 缓冲")
    refine: IntProperty(name="局部细分", min=0, max=2, default=0,
                        description="只细分易撕区及其过渡三角形。未指定易撕区时细分整件衣物")
    ladders: FloatProperty(name="残留横丝比例", min=0, max=1, default=0,
                           description="分离点之间保留细丝的概率，细丝会受力、回弹和断裂")
    ladder_span: FloatProperty(name="横丝断裂跨度", min=.1, max=40, default=6.0,
                               description="横丝完全拉断时的平均长度，以裂缝处的原始边长为单位")
    run_opening: FloatProperty(name="主破口大小", min=0, max=1, default=0., subtype="FACTOR",
                              description="增大后，起裂点附近更大范围的横丝在拉伸时优先断开。0 保留原断裂跨度")
    rung_fibers: IntProperty(name="每根横丝股数", min=1, max=6, default=1,
                             description="烘焙回放时将每根残留横丝展开为 1–6 股细丝。各股共用横丝的受力与断裂时间")
    radius_mm: FloatProperty(name="线半径 (毫米)", min=.01, max=10, default=.35, precision=3)
    knot_shear: FloatProperty(name="网结抗剪", min=0, max=1, soft_max=.10, default=0., precision=3,
                              description="网结角度张开的阻力，相对拉伸刚度。0 允许网眼自由收窄")
    density: FloatProperty(name="面密度 (kg/m²)", min=.002, max=10, default=.20, precision=3)
    stretch: FloatProperty(name="拉伸刚度", min=.01, max=1000, default=16)
    area: FloatProperty(name="面积刚度", min=0, max=2000, default=32)
    bending: FloatProperty(name="弯曲刚度", min=0, max=1, default=.0008, precision=6)
    friction: FloatProperty(name="摩擦", min=0, max=2, default=.55)
    detailed: BoolProperty(name="材质与断裂参数", default=False)


class NEDO_PG_scene(bpy.types.PropertyGroup):
    quality: EnumProperty(name="质量", items=[
        ("PREVIEW", "快速预览", "24 fps 时每帧 4 子步、6 次迭代、1 次断裂检测"),
        ("BALANCED", "均衡", "24 fps 时每帧 7 子步、12 次迭代、2 次断裂检测"),
        ("FINE", "精细烘焙", "24 fps 时每帧 12 子步、24 次迭代、4 次断裂检测"),
        ("CUSTOM", "自定义", "直接设置子步、迭代和检测次数")], default="BALANCED")
    scene_range: BoolProperty(name="使用场景帧范围", default=True)
    start: IntProperty(name="起始帧", default=1, min=-1048574, max=1048574)
    end: IntProperty(name="结束帧", default=48, min=-1048574, max=1048574)
    substeps: IntProperty(name="每帧子步", default=7, min=1, max=120)
    iterations: IntProperty(name="每子步迭代", default=12, min=1, max=100)
    checks: IntProperty(name="每帧断裂检测", default=2, min=1, max=120)
    gravity: FloatProperty(name="向下重力 (m/s²)", default=9.81, min=0, max=100)
    damping: FloatProperty(name="空气阻尼", default=1.4, min=0, max=50)
    self_collision: BoolProperty(name="自碰撞 · DAT", default=False,
                                 description="启用官方自接触与步长截断，适合叠层和近景，断裂时需重建碰撞表")
    clearance_mm: FloatProperty(name="碰撞间距 (毫米)", min=.05, max=100, default=2, precision=2)
    cache_directory: StringProperty(name="缓存目录", subtype="DIR_PATH",
                                    description="默认保存在工程旁的 NeDO_Cache，未保存工程使用本机数据目录")
    hide_source: BoolProperty(name="完成时隐藏源物体", default=True)
    graph: BoolProperty(name="复用 CUDA Graph", default=True,
                        description="减少内核启动开销。驱动不支持时可关闭，仍需 CUDA")
    advanced: BoolProperty(name="求解与缓存设置", default=False)


def grip_groups(obj, require_controllers=True):
    """Validate references without evaluating a mesh while drawing the panel."""
    o = obj.nedo_cloth
    if o.grip_close < o.grip_start:
        raise ValueError("夹紧帧不能早于开始抓握帧")
    if o.grip_release and not o.grip_close <= o.grip_release <= o.grip_end:
        raise ValueError("松手帧应在夹紧帧和完全松开帧之间")
    groups = (o.grip_left_group, o.grip_right_group)
    if not any(groups):
        raise ValueError("请先指定左手组或右手组")
    if groups[0] == groups[1]:
        raise ValueError("左右手不能使用相同的抓握组")
    for label, name, controller in zip(("左手", "右手"), groups, (o.grip_left, o.grip_right)):
        if name and name not in obj.vertex_groups:
            raise ValueError(f"未找到{label}组 {name}")
        if name and name == o.pin_group:
            raise ValueError(f"{label}组不能使用固定组")
        if name and controller is None and require_controllers:
            raise ValueError(f"请指定或生成{label}控制器")
        if controller and not name:
            raise ValueError(f"请指定{label}组或清除{label}控制器")
        if controller == obj:
            raise ValueError("抓握控制器不能是衣物本身")
    return groups


def read_settings(scene, obj):
    s, o = scene.nedo_bake, obj.nedo_cloth
    start, end = (scene.frame_start, scene.frame_end) if s.scene_range else (s.start, s.end)
    if end <= start:
        raise ValueError("结束帧必须晚于起始帧")
    if o.grip:
        grip_groups(obj)
        if o.grip_start >= end or (o.grip_release and o.grip_end <= start):
            raise ValueError("抓握时段与烘焙范围没有交集")
    fps = scene.render.fps / scene.render.fps_base
    if s.quality == "CUSTOM":
        substeps, iterations, checks = s.substeps, s.iterations, s.checks
    else:
        n, iterations, checks = QUALITY[s.quality]
        substeps = min(120, max(1, math.ceil(n * 24.0 / fps - 1e-6)))
    props = {k: getattr(o, k) for k in (
        "fabric", "net_source", "knot_shear", "density", "stretch", "area", "bending", "friction", "tearing",
        "tear_ratio", "fatigue", "anisotropy", "propagation", "scatter", "ladders",
        "seed", "limit", "protect_pins", "grain", "refine", "ladder_span", "grip", "finger_collision",
        "swept_contact")}
    if o.finger_collision:
        props.update(finger_margin=o.finger_margin_mm * .001, finger_friction=o.finger_friction)
    if o.fabric == "STOCKING" and o.stitch:
        props.update(stitch=True, stitch_detail=o.stitch_detail, stitch_lock=o.stitch_lock,
                     stitch_bend=o.stitch_bend, ladders=0., refine=0)
    elif o.fabric == "STOCKING" and o.tearing and o.ladders:
        props.update(run_opening=o.run_opening, rung_fibers=o.rung_fibers)
    if o.microfibers and (o.fabric == "FISHNET" or props.get("stitch")):
        props.update(microfibers=True, fiber_count=o.fiber_count, fiber_friction=o.fiber_friction,
                     fiber_twist=o.fiber_twist, fiber_geometry=o.fiber_geometry,
                     fiber_collision=o.fiber_collision, fiber_iterations=o.fiber_iterations)
        if o.fiber_collision and o.tearing:
            props.update(fiber_breaks=o.fiber_breaks, fiber_variation=o.fiber_variation)
    if o.grip:
        for name in ("grip_strength", "grip_friction", "grip_start", "grip_close", "grip_release", "grip_end"):
            props[name] = getattr(o, name)
    if not o.tearing or o.fabric == "FISHNET":
        props["refine"] = 0
    return Settings(**props, radius=o.radius_mm * .001, start=start, frames=end-start+1,
                    unit=scene.unit_settings.scale_length, fps=fps,
                    substeps=substeps, checks=min(substeps, checks), iterations=iterations,
                    self_collision=s.self_collision, clearance=s.clearance_mm * .001,
                    gravity=s.gravity, damping=s.damping, graph=s.graph)


CLASSES = (NEDO_Preferences, NEDO_PG_cloth, NEDO_PG_scene)
