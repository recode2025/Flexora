"""Flexora's cloth and yarn controls."""
import bpy

from . import PROJECT_URL, operators, runtime_ui
from .jobs import joint_objects
from .properties import read_settings


def _fold(layout, data, key):
    layout.prop(data, key, icon="TRIA_DOWN" if getattr(data, key) else "TRIA_RIGHT", emboss=False)
    return getattr(data, key)


def _fingers(layout, o):
    box = layout.box()
    box.prop(o, "finger_collision")
    if o.finger_collision:
        box.prop(o, "finger_collection")
        if not o.finger_collection:
            box.label(text="留空时读取样布手套", icon="INFO")
        if o.fabric == "FISHNET" or (o.fabric == "STOCKING" and o.stitch):
            box.prop(o, "swept_contact")
        box.prop(o, "finger_margin_mm")
        box.prop(o, "finger_friction", slider=True)


def _fiber_minimum(mesh, cfg):
    """Constant time, before modifiers. Two intervals per strand and
    physical link, excluding course joins and adaptive subdivisions.
    """
    if cfg.stitch:
        links = 11 * len(mesh.polygons) * cfg.stitch_detail ** 2
    else:
        links = len(mesh.loops) if cfg.diamond else len(mesh.edges)
    return 2 * cfg.fiber_count * links


def _fibers(layout, o):
    box = layout.box()
    box.prop(o, "microfibers")
    if o.microfibers:
        box.prop(o, "fiber_count")
        box.prop(o, "fiber_friction", slider=True)
        box.prop(o, "fiber_twist")
        box.prop(o, "fiber_collision")
        if o.fiber_collision:
            box.prop(o, "fiber_iterations")
            if o.tearing:
                box.prop(o, "fiber_breaks")
                if o.fiber_breaks:
                    box.prop(o, "fiber_variation", slider=True)
        box.prop(o, "fiber_geometry")
        if o.fiber_geometry:
            box.label(text="分股会增加显示与渲染开销", icon="INFO")
        elif o.fiber_collision:
            box.label(text="显示单股断头需开启分股几何" if o.tearing and o.fiber_breaks
                      else "各股独立计算，仅显示整束", icon="INFO")


def _stitches(box, obj, o):
    box.prop(o, "stitch")
    if not o.stitch:
        return
    box.label(text="需要规则四边面，无松散边", icon="INFO")
    box.prop(o, "grain", text="纵行方向")
    if o.grain in ("U", "V") and not obj.data.uv_layers.active:
        box.label(text="没有 UV，沿物体 Z 轴", icon="INFO")
    box.prop(o, "stitch_detail")
    estimate = len(obj.data.polygons) * o.stitch_detail ** 2
    box.label(text=f"约 {estimate:,} 针 · {estimate*12:,} 个节点")
    box.label(text="按修改器前的网格估算")
    box.prop(o, "stitch_lock")
    box.prop(o, "stitch_bend")


def _grip(layout, obj, o):
    box = layout.box()
    box.prop(o, "grip")
    if not o.grip:
        return
    for key in ("grip_left", "grip_right"):
        col = box.column(align=True)
        col.prop_search(o, key + "_group", obj, "vertex_groups")
        col.prop(o, key)
    missing = (o.grip_left_group and not o.grip_left) or (o.grip_right_group and not o.grip_right)
    if not (o.grip_left_group or o.grip_right_group):
        box.label(text="指定一组或两组抓握顶点", icon="INFO")
    box.prop(o, "grip_strength", slider=True)
    box.prop(o, "grip_friction", slider=True)
    row = box.row(align=True)
    row.prop(o, "grip_start", text="抓握")
    row.prop(o, "grip_close", text="夹紧")
    row = box.row(align=True)
    row.prop(o, "grip_release", text="松手")
    if o.grip_release:
        row.prop(o, "grip_end", text="放开")
    else:
        row.label(text="持续夹紧")
    if missing:
        box.operator("nedo_cloth.grip_controllers", icon="EMPTY_AXIS")
    else:
        box.label(text="松手帧设为 0 可持续抓握", icon="INFO")


class NEDO_PT_cloth(bpy.types.Panel):
    bl_idname = "NEDO_PT_cloth"
    bl_label = "Flexora"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Flexora"

    def draw(self, context):
        layout = self.layout
        header = layout.row(align=True)
        header.label(text="NeDO 引擎")
        header.operator("wm.url_open", text="Flexora GitHub", icon="URL").url = PROJECT_URL
        s = context.scene.nedo_bake
        job = operators.active_job
        if job:
            box = layout.box()
            box.label(text=job.message, icon="TIME")
            if hasattr(box, "progress"):
                box.progress(factor=job.fraction, type="BAR")
            box.operator("nedo_cloth.cancel", text="取消烘焙  Esc", icon="CANCEL")
            return
        obj = context.active_object
        if obj and obj.get("nedo_rungs"):
            obj = obj.parent
        if obj and obj.get("flexora_arch"):
            box = layout.box()
            box.label(text="拱形破口 · 实时挑起", icon="MOD_CLOTH")
            finger = obj.get("flexora_finger")
            if finger:
                box.label(text="移动接触点  " + finger.name)
                box.prop(finger, "location", text="位置")
                box.label(text="沿袜面滑动或向外抬起")
            controls = obj.nedo_cloth
            load = layout.box()
            load.label(text="指尖续撕 · 逐针双向受力", icon="PHYSICS")
            load.label(text="先给指尖目标的位置插入关键帧")
            for key in ("hook_engage", "hook_radius_mm", "hook_strength", "hook_stiffness"):
                load.prop(controls, key)
            load.operator("nedo_cloth.bake_hook", text="烘焙指尖续撕", icon="ACTION")
            actual = obj.get("flexora_hook_tip")
            if actual:
                load.label(text="手指模型跟随  " + actual.name)
                load.label(text=f"脱开 {obj.get('flexora_hook_breaks', 0)} 针 · 峰值 {obj.get('flexora_hook_peak', 0):.3f} N")
                load.label(text="目标或参数改变后需重新烘焙")
                load.operator("nedo_cloth.clear_hook", text="清除续撕并恢复实时预览", icon="LOOP_BACK")
            grow = layout.box()
            grow.label(text="用双手拉开下方梯纹")
            grow.prop(controls, "arch_pull_a")
            grow.prop(controls, "arch_pull_b")
            grow.label(text="手距增加一个破口宽时完全展开")
            grow.operator("nedo_cloth.animate_run", icon="ACTION")
            layout.operator("nedo_cloth.source", icon="LOOP_BACK")
            return
        if obj and obj.get("nedo_source"):
            box = layout.box()
            start, end = obj["nedo_frames"]
            box.label(text=f"缓存就绪   {start} – {end} 帧", icon="CHECKMARK")
            box.label(text=f"{obj['nedo_cuts']} 处断裂 · {obj['nedo_mean_ms']:.1f} ms/帧")
            if obj.get("nedo_loops"):
                box.label(text=f"{obj['nedo_loops']:,} 针 · {obj['nedo_released']} 处脱圈")
            if obj.get("nedo_fiber_count"):
                box.label(text=f"{obj['nedo_fiber_count']} 股 · 最大滑移 {obj['nedo_slip_mm']:.4f} mm")
            if obj.get("nedo_fiber_particles"):
                box.label(text=f"全空间碰撞 · {obj['nedo_fiber_particles']:,} 粒子")
                if "nedo_plies_broken" in obj:
                    box.label(text=f"断股 {obj['nedo_plies_broken']:,} 根 · 部分断开 {obj['nedo_partial']:,} 束")
                    if obj.get("nedo_staggered"):
                        box.label(text=f"分次断股 {obj['nedo_staggered']:,} 束")
                if obj.get("nedo_objects"):
                    box.label(text=f"联合烘焙 {obj['nedo_objects']} 件 · 耗时为整组")
                    box.label(text=f"跨物体接触 {obj['nedo_between']} 次")
                box.label(text=f"连续碰撞命中 {obj['nedo_fiber_swept']} 次")
                if obj.get("nedo_fiber_budget"):
                    box.label(text="密集接触达到轮数上限", icon="INFO")
                    box.label(text="检查交叠处，必要时增加碰撞轮数")
            if obj.get("nedo_digits"):
                box.label(text=f"手指接触   {obj['nedo_contacts']} / {obj['nedo_digits']}")
            box.label(text="播放时间轴查看，缓存随工程保留")
            box.operator("nedo_cloth.source", text="切回整组源网格" if obj.get("nedo_group") else "切回源网格",
                         icon="LOOP_BACK")
            return

        if obj and obj.type == "MESH" and context.mode == "OBJECT":
            arch = obj.nedo_cloth
            if _fold(layout, arch, "arch_panel"):
                box = layout.box()
                box.label(text="将 3D 游标放在破口中心", icon="PIVOT_CURSOR")
                box.label(text="复制当前姿势，无需 CUDA")
                for field in ("arch_width_mm", "arch_height", "arch_offset", "arch_length", "arch_roll",
                              "arch_finger", "arch_radius_mm", "arch_reach_mm"):
                    box.prop(arch, field)
                if not arch.arch_finger:
                    box.label(text="留空会生成可移动的指尖控制点")
                box.operator("nedo_cloth.arch_tear", icon="MOD_CLOTH")

        if not runtime_ui.can_bake(context):
            box = layout.box()
            if runtime_ui.status.process:
                box.label(text="正在管理计算环境", icon="TIME")
            else:
                box.label(text="计算环境未就绪", icon="ERROR")
            box.operator("preferences.addon_show", text="打开插件设置", icon="PREFERENCES").module = __package__
        for op, title in (("hand_example", "手撕"), ("example", "拉伸")):
            demo = layout.row(align=True)
            demo.label(text=title)
            for item, label in (("WOVEN", "衣料"), ("STOCKING", "丝袜"), ("FISHNET", "渔网袜")):
                demo.operator("nedo_cloth." + op, text=label).fabric = item
        layout.operator("nedo_cloth.stitch_example", text="手撕丝袜 · 逐针编织")
        if not obj or obj.type != "MESH" or obj.mode != "OBJECT":
            layout.label(text="在物体模式选择衣物网格", icon="INFO")
            return

        o = obj.nedo_cloth
        if o.last_take:
            layout.operator("nedo_cloth.result", icon="LOOP_FORWARDS")
        net = o.fabric == "FISHNET"
        knit = o.fabric == "STOCKING"
        stitch = knit and o.stitch
        box = layout.box()
        box.label(text=obj.name, icon="MESH_DATA")
        box.prop(o, "fabric", text="")
        if knit:
            _stitches(box, obj, o)
        if net:
            box.prop(o, "net_source", text="")
            if o.net_source == "DIAMOND":
                box.label(text="沿面连接边中点，推荐四边面", icon="INFO")
                box.label(text="固定组需包含完整的边")
            else:
                box.label(text="每条网格边是一段线", icon="INFO")
                if len(obj.data.polygons):
                    box.label(text="仅取实际边，忽略网面")
        box.prop_search(o, "pin_group", obj, "vertex_groups")
        box.prop(o, "collider")
        box.prop(o, "tearing")
        if o.tearing:
            box.prop_search(o, "weak_group", obj, "vertex_groups")
            if not (net or stitch):
                box.prop(o, "grain")
                if o.grain in ("U", "V") and not obj.data.uv_layers.active:
                    box.label(text="没有 UV，沿物体 Z 轴", icon="INFO")
                box.prop(o, "refine")
                if o.refine and not o.weak_group:
                    box.label(text="未指定易撕区，将细分整件", icon="INFO")
            box.prop(o, "tear_ratio")
            if knit and not stitch:
                box.prop(o, "ladders", slider=True)
                if o.ladders:
                    box.prop(o, "ladder_span")
                    box.prop(o, "run_opening", slider=True)
                    box.prop(o, "rung_fibers")
        if net or stitch or (knit and o.tearing and o.ladders):
            box.prop(o, "radius_mm")
        if net:
            box.prop(o, "knot_shear")
        if net or stitch:
            _fibers(layout, o)

        _grip(layout, obj, o)
        _fingers(layout, o)
        if _fold(layout, o, "detailed"):
            box = layout.box()
            box.prop(o, "pin_driver")
            if o.tearing:
                for key in ("fatigue", "propagation", "scatter", "seed", "limit", "protect_pins"):
                    box.prop(o, key)
                if not (net or stitch):
                    box.prop(o, "anisotropy", slider=True)
                box.separator()
            for key in ("density", "stretch", "area", "bending", "friction"):
                if not (net or stitch) or key not in ("area", "bending"):
                    box.prop(o, key)

        box = layout.box()
        box.prop(s, "quality")
        if s.quality == "CUSTOM":
            for key in ("substeps", "iterations", "checks"):
                box.prop(s, key)
        box.prop(s, "self_collision")
        box.prop(s, "scene_range")
        if not s.scene_range:
            row = box.row(align=True)
            row.prop(s, "start", text="起")
            row.prop(s, "end", text="止")
        if _fold(box, s, "advanced"):
            for key in ("clearance_mm", "gravity", "damping", "graph", "hide_source", "cache_directory"):
                box.prop(s, key)
        try:
            cfg = read_settings(context.scene, obj)
            layout.label(text=f"{cfg.frames} 帧 · {cfg.substeps} 子步 × {cfg.iterations} 次迭代")
            if cfg.fiber_collision:
                segments = _fiber_minimum(obj.data, cfg)
                layout.label(text=f"原网格至少 {segments:,} 条分股线段")
                if cfg.fiber_geometry:
                    mib = (32 + 12 * segments * cfg.frames) / (1024 * 1024)
                    layout.label(text=f"分股缓存估算下限 {mib:.1f} MiB")
        except ValueError as error:
            layout.label(text=str(error), icon="ERROR")
            return
        row = layout.row()
        row.scale_y = 1.45
        row.operator("nedo_cloth.bake", text="烘焙到新物体", icon="REC").coupled = False
        if cfg.fiber_collision:
            count = sum(o.type == "MESH" for o in context.selected_objects)
            if count > 1:
                box = layout.box()
                box.label(text="跨物体微纤维碰撞")
                try:
                    items = joint_objects(context)
                    rounds = max(c.fiber_iterations for _, c in items)
                    box.label(text=f"{rounds} 轮碰撞 · 分别保存每件衣物")
                    row = box.row()
                    row.operator("nedo_cloth.bake", text=f"联合烘焙所选 {count} 件衣物",
                                 icon="REC").coupled = True
                except ValueError as error:
                    box.label(text=str(error), icon="ERROR")
            else:
                layout.label(text="多选衣物可联合烘焙跨物体碰撞", icon="INFO")
        if operators.last_message:
            layout.label(text=operators.last_message[:65], icon="INFO")


CLASSES = (NEDO_PT_cloth,)
