"""Cancelable front-end, source visibility controls, and reproducible pull tests."""
import time
import bpy
import numpy as np
from bpy.app.handlers import persistent

from .capture import uv_storage
from .jobs import BakeJob
from .playback import reveal_result, reveal_source
from .properties import MATERIAL_ITEMS
from .runtime.swatches import swatch

active_job = None
last_message = ""


def redraw(context, *, progress_only=False):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D" or (not progress_only and area.type == "PREFERENCES"):
                area.tag_redraw()


def _finish(context, job):
    global active_job
    try:
        if job.timer:
            context.window_manager.event_timer_remove(job.timer)
            job.timer = None
        job.close()
    finally:
        if active_job is job:
            active_job = None
        redraw(context)


@persistent
def stop_job(_):
    if active_job:
        active_job.cancelled = True
        _finish(bpy.context, active_job)


class NEDO_OT_bake(bpy.types.Operator):
    bl_idname = "nedo_cloth.bake"
    bl_label = "烘焙 Flexora 布料"
    bl_description = "读取起始帧的可见网格，在独立进程中求解，生成带 PC2 缓存的结果副本"
    coupled: bpy.props.BoolProperty(name="联合烘焙", default=False, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        if properties.coupled:
            return "将所选衣物放在同一时间步计算跨物体微纤维碰撞，分别生成缓存，使用最高碰撞轮数"
        return cls.bl_description

    @classmethod
    def poll(cls, context):
        from .runtime_ui import can_bake
        obj = context.active_object
        return bool(active_job is None and obj and obj.type == "MESH" and obj.mode == "OBJECT"
                    and not obj.get("nedo_source") and not obj.get("nedo_rungs") and can_bake(context))

    def execute(self, context):
        global active_job, last_message
        last_message = ""
        try:
            self.job = active_job = BakeJob(context, coupled=self.coupled)
            if not bpy.app.background:
                self.job.timer = context.window_manager.event_timer_add(.04, window=context.window)
                context.window_manager.modal_handler_add(self)
                redraw(context)
                return {"RUNNING_MODAL"}
            while not self.job.step(context):
                if self.job.process:
                    time.sleep(0.05)
        except Exception as error:
            return self._end(context, error)
        return self._end(context)

    def modal(self, context, event):
        if active_job is not self.job:
            return {"CANCELLED"}
        if self.job.cancelled or (event.type == "ESC" and event.value == "PRESS" and
                                  not getattr(event, "is_repeat", False)):
            return self._end(context, InterruptedError("已取消烘焙"))
        if event.type != "TIMER" or getattr(event, "timer", self.job.timer) != self.job.timer:
            return {"PASS_THROUGH"}
        try:
            if not self.job.step(context):
                redraw(context, progress_only=True)
                return {"RUNNING_MODAL"}
        except Exception as error:
            return self._end(context, error)
        return self._end(context)

    def cancel(self, context):
        if active_job is self.job:
            _finish(context, self.job)

    def _end(self, context, error=None):
        global last_message
        job = getattr(self, "job", None)
        if job:
            _finish(context, job)
        if error is not None:
            last_message = str(error)
            self.report({"WARNING"} if isinstance(error, InterruptedError) else {"ERROR"}, last_message)
            return {"CANCELLED"}
        obj, result = job.result
        if job.coupled:
            last_message = (f"{len(result['objects'])} 件 · {result['frames']} 帧 · "
                            f"跨物体接触 {result['cross_object_contacts']:,} 次")
        else:
            last_message = f"{result['frames']} 帧 · {result['cuts']} 处断裂"
        self.report({"INFO"}, f"{obj.name}　{last_message}")
        return {"FINISHED"}


class NEDO_OT_cancel(bpy.types.Operator):
    bl_idname = "nedo_cloth.cancel"
    bl_label = "取消烘焙"

    def execute(self, context):
        if active_job:
            active_job.cancelled = True
        return {"FINISHED"}


class NEDO_OT_source(bpy.types.Operator):
    bl_idname = "nedo_cloth.source"
    bl_label = "切回源网格"
    bl_description = "恢复源物体的可见性，隐藏本次结果并保留缓存"
    bl_options = {"UNDO"}

    def execute(self, context):
        result = context.active_object
        if result and result.get("nedo_rungs"):
            result = result.parent
        if not result or not result.get("nedo_source"):
            return {"CANCELLED"}
        try:
            reveal_source(context, result)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class NEDO_OT_result(bpy.types.Operator):
    bl_idname = "nedo_cloth.result"
    bl_label = "显示上次结果"
    bl_description = "切回已烘焙的物体和横丝，无需重新计算"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(active_job is None and context.active_object and context.mode == "OBJECT"
                    and context.active_object.nedo_cloth.last_take)

    def execute(self, context):
        try:
            reveal_result(context, context.active_object)
        except ValueError as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class NEDO_OT_example(bpy.types.Operator):
    bl_idname = "nedo_cloth.example"
    bl_label = "添加拉伸样布"
    bl_description = "在 3D 游标处新建测试样布，含 48 帧拉伸动作、固定组和易撕区"
    bl_options = {"REGISTER", "UNDO"}

    fabric: bpy.props.EnumProperty(name="样布", items=MATERIAL_ITEMS, default="STOCKING")
    columns: bpy.props.IntProperty(name="横向格数", default=24, min=6, max=256)
    rows: bpy.props.IntProperty(name="纵向格数", default=32, min=6, max=256)

    @classmethod
    def poll(cls, context):
        return active_job is None and context.mode == "OBJECT"

    def execute(self, context):
        _sample(context, self.fabric, self.columns, self.rows, handheld=False)
        self.report({"INFO"}, "样布已就绪，点击烘焙后播放时间轴")
        return {"FINISHED"}


class _HandSample:
    gloves: bpy.props.BoolProperty(name="显示演示手套", default=True,
                                   description="添加随控制器开合的手套，关闭时不启用样布的逐指碰撞")
    fingers: bpy.props.BoolProperty(name="逐指碰撞", default=True,
                                    description="为手套的每根手指生成随指节运动的碰撞代理")
    microfibers: bpy.props.BoolProperty(name="微纤维", default=False,
                                        description="为逐针丝袜或渔网袜样布启用多股纱线")
    fiber_collision: bpy.props.BoolProperty(name="全空间独立碰撞", default=False,
                                           description="计算各股之间的连续碰撞并缓存分股轨迹")

    @classmethod
    def poll(cls, context):
        return active_job is None and context.mode == "OBJECT"

    def draw(self, context):
        layout = self.layout
        if hasattr(self, "fabric"):
            layout.prop(self, "fabric")
        layout.prop(self, "columns")
        layout.prop(self, "rows")
        layout.prop(self, "gloves")
        row = layout.row()
        row.enabled = self.gloves
        row.prop(self, "fingers")
        if not hasattr(self, "fabric") or self.fabric == "FISHNET":
            layout.prop(self, "microfibers")
            if self.microfibers:
                layout.prop(self, "fiber_collision")

    def create(self, context, fabric, stitch=False):
        _sample(context, fabric, self.columns, self.rows, handheld=True, stitch=stitch)
        o = context.active_object.nedo_cloth
        o.finger_collision = self.gloves and self.fingers
        o.microfibers = self.microfibers and (stitch or fabric == "FISHNET")
        o.fiber_collision = o.microfibers and self.fiber_collision
        o.fiber_geometry = o.fiber_collision
        if self.gloves:
            from .grip_hands import build_hand
            scene = context.scene
            timing = o.grip_start, o.grip_close, o.grip_release, o.grip_end
            for side, ctrl in ((-1, o.grip_left), (1, o.grip_right)):
                build_hand(scene.collection, side, ctrl, timing, scene.unit_settings.scale_length)
            scene.frame_set(scene.frame_current)
        self.report({"INFO"}, "手撕样布已就绪，烘焙后播放 1–48 帧")
        return {"FINISHED"}


class NEDO_OT_hand_example(_HandSample, bpy.types.Operator):
    bl_idname = "nedo_cloth.hand_example"
    bl_label = "添加手撕样布"
    bl_description = "在游标处创建样布和双手控制器，设置烘焙 1–48 帧与重力 1.5，建议 24 fps"
    bl_options = {"REGISTER", "UNDO"}

    fabric: bpy.props.EnumProperty(name="样布", items=MATERIAL_ITEMS, default="STOCKING")
    columns: bpy.props.IntProperty(name="横向格数", default=48, min=12, max=256)
    rows: bpy.props.IntProperty(name="纵向格数", default=64, min=12, max=256)

    def execute(self, context):
        return self.create(context, self.fabric)


class NEDO_OT_stitch_example(_HandSample, bpy.types.Operator):
    bl_idname = "nedo_cloth.stitch_example"
    bl_label = "添加逐针编织手撕样布"
    bl_description = "生成上下沿固定的丝袜样布，逐针编织并用两手撕扯。烘焙 1–48 帧，重力 1.5，建议 24 fps"
    bl_options = {"REGISTER", "UNDO"}

    columns: bpy.props.IntProperty(name="横向格数", default=36, min=12, max=256)
    rows: bpy.props.IntProperty(name="纵向格数", default=48, min=12, max=256)

    def execute(self, context):
        return self.create(context, "STOCKING", stitch=True)


class NEDO_OT_grip_controllers(bpy.types.Operator):
    bl_idname = "nedo_cloth.grip_controllers"
    bl_label = "生成猛拉控制器"
    bl_description = "在指定抓握区生成带关键帧的空物体，沿两组中心连线拉开。保留已指定的控制器"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(active_job is None and obj and obj.type == "MESH" and obj.mode == "OBJECT"
                    and not obj.get("nedo_source") and not obj.get("nedo_rungs"))

    def execute(self, context):
        from .grip_tools import generate_controllers
        try:
            generate_controllers(context, context.active_object)
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, "已创建控制器，可调整其关键帧后烘焙")
        return {"FINISHED"}


def _sample(context, fabric, columns, rows, handheld, stitch=False):
    scene = context.scene
    unit = scene.unit_settings.scale_length
    p, e, q, uv, pins, weak, end = swatch(fabric, columns, rows)
    name = {"WOVEN": "衣料", "STOCKING": "丝袜", "FISHNET": "渔网袜"}[fabric]
    if handheld:
        name += " · 逐针手撕" if stitch else " · 手撕"
        pins = uv[:, 1] == 1.0
        if stitch:
            pins |= uv[:, 1] == 0.0
        if fabric == "FISHNET":
            from .runtime.grip_motion import net_weakness
            weak = net_weakness(p[:, 0], p[:, 2])
    mesh = bpy.data.meshes.new("NeDO · " + name)
    mesh.from_pydata((p / unit).tolist(), e.tolist(), q.tolist())
    mesh.update()
    if len(q):
        layer = mesh.uv_layers.new(name="UVMap")
        storage, field = uv_storage(layer)
        storage.foreach_set(field, uv[q].ravel())
        mesh.polygons.foreach_set("use_smooth", np.ones(len(q), bool))
    obj = bpy.data.objects.new(mesh.name, mesh)
    scene.collection.objects.link(obj)
    obj.location = scene.cursor.location
    mat = bpy.data.materials.new(name + " · NeDO")
    mat.diffuse_color = {"WOVEN": (.07, .24, .28, 1), "STOCKING": (.27, .12, .17, 1),
                         "FISHNET": (.045, .075, .13, 1)}[fabric]
    mesh.materials.append(mat)
    o = obj.nedo_cloth
    o.fabric = fabric
    fixed = obj.vertex_groups.new(name="固定")
    fixed.add(np.flatnonzero(pins).tolist(), 1.0, "REPLACE")
    o.pin_group = fixed.name
    weak_group = obj.vertex_groups.new(name="易撕区")
    for i in np.flatnonzero(weak):
        weak_group.add([int(i)], float(weak[i]), "REPLACE")
    o.weak_group = weak_group.name
    start = 1 if handheld else scene.frame_start
    if not handheld:
        obj.shape_key_add(name="Basis")
        key = obj.shape_key_add(name="双向拉伸", from_mix=False)
        key.data.foreach_set("co", (end / unit).ravel())
        for frame, value in ((start, 0.0), (start + 35, 1.0)):
            key.value = value
            key.keyframe_insert(data_path="value", frame=frame)
    scene.nedo_bake.scene_range = False
    scene.nedo_bake.start, scene.nedo_bake.end = start, start + 47
    scene.frame_set(start)
    for item in list(context.selected_objects):
        item.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    if handheld:
        from .grip_tools import setup_hand_sample
        scene.nedo_bake.gravity = 1.5
        if fabric == "FISHNET":
            o.limit = 5
            o.knot_shear = .025
        elif stitch:
            o.stitch = True
            o.radius_mm = .30
            o.tear_ratio = 1.49
            o.stitch_bend = .22
        elif fabric == "STOCKING":
            o.limit = 9
            o.ladders = .92
            o.ladder_span = 9.
        setup_hand_sample(scene, obj, p)


CLASSES = (NEDO_OT_bake, NEDO_OT_cancel, NEDO_OT_source, NEDO_OT_result,
           NEDO_OT_example, NEDO_OT_hand_example, NEDO_OT_stitch_example, NEDO_OT_grip_controllers)
