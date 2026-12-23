"""NeDO side panel."""
import bpy

from . import operators
from .jobs import interpreter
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
        box.prop(o, "finger_margin_mm")
        box.prop(o, "finger_friction", slider=True)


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
    bl_label = "NeDO  布料撕裂"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "NeDO"

    def draw(self, context):
        layout = self.layout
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
        if obj and obj.get("nedo_source"):
            box = layout.box()
            start, end = obj["nedo_frames"]
            box.label(text=f"缓存就绪   {start} – {end} 帧", icon="CHECKMARK")
            box.label(text=f"{obj['nedo_cuts']} 处断裂 · {obj['nedo_mean_ms']:.1f} ms/帧")
            if obj.get("nedo_loops"):
                box.label(text=f"{obj['nedo_loops']:,} 针 · {obj['nedo_released']} 处脱圈")
            if obj.get("nedo_digits"):
                box.label(text=f"手指接触   {obj['nedo_contacts']} / {obj['nedo_digits']}")
            box.label(text="播放时间轴查看，缓存随工程保留")
            box.operator("nedo_cloth.source", icon="LOOP_BACK")
            return

        if not interpreter(context):
            box = layout.box()
            box.label(text="未找到独立 NeDO 环境", icon="ERROR")
            box.label(text="请在插件偏好设置指定 Python")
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
        if net or stitch or (knit and o.tearing and o.ladders):
            box.prop(o, "radius_mm")
        if net:
            box.prop(o, "knot_shear")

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
        except ValueError as error:
            layout.label(text=str(error), icon="ERROR")
            return
        row = layout.row()
        row.scale_y = 1.45
        row.enabled = bool(interpreter(context))
        row.operator("nedo_cloth.bake", text="烘焙到新物体", icon="REC")
        if operators.last_message:
            layout.label(text=operators.last_message[:65], icon="INFO")


CLASSES = (NEDO_PT_cloth,)
