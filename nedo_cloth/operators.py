"""Cancelable front-end, source visibility controls, and reproducible pull tests."""
import time
import bpy
import numpy as np
from bpy.app.handlers import persistent

from .capture import uv_storage
from .i18n import tr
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
    bl_label = "Bake Flexora Cloth"
    bl_description = "Simulate the visible mesh at the start frame in a separate process and create a copy with a PC2 cache"
    coupled: bpy.props.BoolProperty(name="Joint Bake", default=False, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        if properties.coupled:
            return tr("Simulate fiber collisions between selected garments together using the highest iteration count. Save a cache per garment")
        return tr(cls.bl_description)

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
            return self._end(context, InterruptedError(tr("Bake cancelled")))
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
            last_message = tr(str(error))
            self.report({"WARNING"} if isinstance(error, InterruptedError) else {"ERROR"}, last_message)
            return {"CANCELLED"}
        obj, result = job.result
        if job.coupled:
            last_message = tr("{count} objects · {frames} frames · {contacts:,} cross-object contacts").format(
                count=len(result["objects"]), frames=result["frames"], contacts=result["cross_object_contacts"])
        else:
            last_message = tr("{frames} frames · {cuts} breaks").format(frames=result["frames"], cuts=result["cuts"])
        self.report({"INFO"}, tr("{name}  {message}").format(name=obj.name, message=last_message))
        return {"FINISHED"}


class NEDO_OT_cancel(bpy.types.Operator):
    bl_idname = "nedo_cloth.cancel"
    bl_label = "Cancel Bake"

    def execute(self, context):
        if active_job:
            active_job.cancelled = True
        return {"FINISHED"}


class NEDO_OT_source(bpy.types.Operator):
    bl_idname = "nedo_cloth.source"
    bl_label = "Show Source Mesh"
    bl_description = "Show the source mesh, hide this result and keep its cache"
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
            self.report({"ERROR"}, tr(str(e)))
            return {"CANCELLED"}
        return {"FINISHED"}


class NEDO_OT_result(bpy.types.Operator):
    bl_idname = "nedo_cloth.result"
    bl_label = "Show Last Result"
    bl_description = "Show the baked mesh and cross threads without recalculating"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(active_job is None and context.active_object and context.mode == "OBJECT"
                    and context.active_object.nedo_cloth.last_take)

    def execute(self, context):
        try:
            reveal_result(context, context.active_object)
        except ValueError as error:
            self.report({"WARNING"}, tr(str(error)))
            return {"CANCELLED"}
        return {"FINISHED"}


class NEDO_OT_example(bpy.types.Operator):
    bl_idname = "nedo_cloth.example"
    bl_label = "Add Stretch Sample"
    bl_description = "Create a swatch at the 3D cursor with pins, a weak zone and a 48-frame stretch animation"
    bl_options = {"REGISTER", "UNDO"}

    fabric: bpy.props.EnumProperty(name="Sample Fabric", items=MATERIAL_ITEMS, default="STOCKING")
    columns: bpy.props.IntProperty(name="Columns", default=24, min=6, max=256)
    rows: bpy.props.IntProperty(name="Rows", default=32, min=6, max=256)

    @classmethod
    def poll(cls, context):
        return active_job is None and context.mode == "OBJECT"

    def execute(self, context):
        _sample(context, self.fabric, self.columns, self.rows, handheld=False)
        self.report({"INFO"}, tr("Swatch ready. Bake it, then play the timeline"))
        return {"FINISHED"}


class _HandSample:
    gloves: bpy.props.BoolProperty(name="Show Sample Gloves", default=True,
                                   description="Animate gloves with the grips. Turning gloves off disables finger collisions for this sample")
    fingers: bpy.props.BoolProperty(name="Finger Collisions", default=True,
                                    description="Create collision proxies that follow each finger joint")
    microfibers: bpy.props.BoolProperty(name="Microfibers", default=False,
                                        description="Enable multi-ply yarn in knit and fishnet samples")
    fiber_collision: bpy.props.BoolProperty(name="Full 3D Ply Collisions", default=False,
                                           description="Check continuous contact between plies and cache their paths")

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
        self.report({"INFO"}, tr("Hand tear sample ready. Bake and play frames 1–48"))
        return {"FINISHED"}


class NEDO_OT_hand_example(_HandSample, bpy.types.Operator):
    bl_idname = "nedo_cloth.hand_example"
    bl_label = "Add Hand Tear Sample"
    bl_description = "Create a swatch and two hand controls at the cursor. Bake frames 1–48 with gravity 1.5, preferably at 24 fps"
    bl_options = {"REGISTER", "UNDO"}

    fabric: bpy.props.EnumProperty(name="Sample Fabric", items=MATERIAL_ITEMS, default="STOCKING")
    columns: bpy.props.IntProperty(name="Columns", default=48, min=12, max=256)
    rows: bpy.props.IntProperty(name="Rows", default=64, min=12, max=256)

    def execute(self, context):
        return self.create(context, self.fabric)


class NEDO_OT_stitch_example(_HandSample, bpy.types.Operator):
    bl_idname = "nedo_cloth.stitch_example"
    bl_label = "Add Knit Hand Tear Sample"
    bl_description = "Pin the top and bottom edges of a knit swatch and pull with two hands. Bake frames 1–48 with gravity 1.5, preferably at 24 fps"
    bl_options = {"REGISTER", "UNDO"}

    columns: bpy.props.IntProperty(name="Columns", default=36, min=12, max=256)
    rows: bpy.props.IntProperty(name="Rows", default=48, min=12, max=256)

    def execute(self, context):
        return self.create(context, "STOCKING", stitch=True)


class NEDO_OT_grip_controllers(bpy.types.Operator):
    bl_idname = "nedo_cloth.grip_controllers"
    bl_label = "Create Pull Controllers"
    bl_description = "Create keyed empties that pull the two grip regions apart along their shared axis. Keep existing controls"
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
            self.report({"ERROR"}, tr(str(error)))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Controllers created. Adjust their keyframes before baking"))
        return {"FINISHED"}


def _sample(context, fabric, columns, rows, handheld, stitch=False):
    scene = context.scene
    unit = scene.unit_settings.scale_length
    p, e, q, uv, pins, weak, end = swatch(fabric, columns, rows)
    name = tr({"WOVEN": "Woven", "STOCKING": "Hosiery", "FISHNET": "Fishnet"}[fabric])
    if handheld:
        name += tr(" · Knit Hand Tear") if stitch else tr(" · Hand Tear")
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
    fixed = obj.vertex_groups.new(name=tr("Pinned"))
    fixed.add(np.flatnonzero(pins).tolist(), 1.0, "REPLACE")
    o.pin_group = fixed.name
    weak_group = obj.vertex_groups.new(name=tr("Weak Region"))
    for i in np.flatnonzero(weak):
        weak_group.add([int(i)], float(weak[i]), "REPLACE")
    o.weak_group = weak_group.name
    start = 1 if handheld else scene.frame_start
    if not handheld:
        obj.shape_key_add(name="Basis")
        key = obj.shape_key_add(name=tr("Two-Way Stretch"), from_mix=False)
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
