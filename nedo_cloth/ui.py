"""Flexora's cloth and yarn controls."""
import bpy

from . import PROJECT_URL, operators, runtime_ui
from .i18n import tr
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
            box.label(text="Use the sample gloves if left blank", icon="INFO")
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
            box.label(text="Showing each ply costs more to draw and render", icon="INFO")
        elif o.fiber_collision:
            box.label(text="Enable ply geometry to see broken ends" if o.tearing and o.fiber_breaks
                      else "Plies simulate separately and display as one yarn", icon="INFO")


def _stitches(box, obj, o):
    box.prop(o, "stitch")
    if not o.stitch:
        return
    box.label(text="Use a regular quad grid with no loose edges", icon="INFO")
    box.prop(o, "grain", text="Wale Direction")
    if o.grain in ("U", "V") and not obj.data.uv_layers.active:
        box.label(text="No UV map. Using local Z", icon="INFO")
    box.prop(o, "stitch_detail")
    estimate = len(obj.data.polygons) * o.stitch_detail ** 2
    box.label(text=tr("≈ {stitches:,} stitches · {nodes:,} nodes").format(stitches=estimate, nodes=estimate * 12))
    box.label(text="Based on the mesh before modifiers")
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
        box.label(text="Choose one or two grip groups", icon="INFO")
    box.prop(o, "grip_strength", slider=True)
    box.prop(o, "grip_friction", slider=True)
    row = box.row(align=True)
    row.prop(o, "grip_start", text="Grab")
    row.prop(o, "grip_close", text="Close Grip")
    row = box.row(align=True)
    row.prop(o, "grip_release", text="Release")
    if o.grip_release:
        row.prop(o, "grip_end", text="Let Go")
    else:
        row.label(text="Hold Grip")
    if missing:
        box.operator("nedo_cloth.grip_controllers", icon="EMPTY_AXIS")
    else:
        box.label(text="Set Release to 0 to keep holding", icon="INFO")


class NEDO_PT_cloth(bpy.types.Panel):
    bl_idname = "NEDO_PT_cloth"
    bl_label = "Flexora"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Flexora"

    def draw(self, context):
        layout = self.layout
        header = layout.row(align=True)
        header.label(text="NeDO Engine")
        header.operator("wm.url_open", text="Flexora GitHub", icon="URL").url = PROJECT_URL
        s = context.scene.nedo_bake
        job = operators.active_job
        if job:
            box = layout.box()
            box.label(text=tr(job.message), icon="TIME")
            if hasattr(box, "progress"):
                box.progress(factor=job.fraction, type="BAR")
            box.operator("nedo_cloth.cancel", text="Cancel Bake  Esc", icon="CANCEL")
            return
        obj = context.active_object
        if obj and obj.get("nedo_rungs"):
            obj = obj.parent
        if obj and obj.get("flexora_arch"):
            box = layout.box()
            box.label(text="Arch Tear · Live Lift", icon="MOD_CLOTH")
            finger = obj.get("flexora_finger")
            if finger:
                box.label(text=tr("Move contact  {name}").format(name=finger.name))
                box.prop(finger, "location", text="Position")
                box.label(text="Slide along the knit or lift away")
            controls = obj.nedo_cloth
            load = layout.box()
            load.label(text="Rim Pull · Two-Way Stitch Forces", icon="PHYSICS")
            load.label(text="Key the fingertip target position first")
            for key in ("hook_engage", "hook_radius_mm", "hook_strength", "hook_stiffness"):
                load.prop(controls, key)
            load.operator("nedo_cloth.bake_hook", text="Bake Rim Pull", icon="ACTION")
            actual = obj.get("flexora_hook_tip")
            if actual:
                load.label(text=tr("Parent finger to  {name}").format(name=actual.name))
                load.label(text=tr("{count} dropped · Peak {peak:.3f} N").format(
                    count=obj.get("flexora_hook_breaks", 0), peak=obj.get("flexora_hook_peak", 0)))
                load.label(text="Rebake after changing targets or settings")
                load.operator("nedo_cloth.clear_hook", text="Clear Rim Bake and Restore Preview", icon="LOOP_BACK")
            grow = layout.box()
            grow.label(text="Two Dowels · Two-Way Stitch Forces", icon="PHYSICS")
            grow.label(text="Start at both ends of the tear and key the grips")
            grow.prop(controls, "arch_pull_a")
            grow.prop(controls, "arch_pull_b")
            grow.prop(controls, "arch_spread_engage")
            grow.prop(controls, "arch_spread_strength")
            grow.operator("nedo_cloth.animate_run", icon="ACTION")
            left, right = obj.get("flexora_spread_left"), obj.get("flexora_spread_right")
            if left and right:
                grow.label(text=tr("Reaction  L {left:.3f} N   R {right:.3f} N").format(
                    left=left.get("force_N", 0), right=right.get("force_N", 0)))
                counts = [str(left.get(f"broken_{i}", 0)) for i in range(9)]
                grow.label(text=tr("{total} dropped · {main} in main run").format(
                    total=left.get("broken", 0), main=counts[0]))
                grow.label(text=tr("Upper, L to R  {counts}").format(counts="  /  ".join(counts[1:5])))
                grow.label(text=tr("Lower, L to R  {counts}").format(
                    counts="  /  ".join(counts[i] for i in (8, 5, 6, 7))))
                grow.label(text="Parent dowels to the left and right contacts")
                grow.label(text="Rebake after changing targets or strength")
            layout.operator("nedo_cloth.source", icon="LOOP_BACK")
            return
        if obj and obj.get("nedo_source"):
            box = layout.box()
            start, end = obj["nedo_frames"]
            box.label(text=tr("Cache Ready · Frames {start}–{end}").format(start=start, end=end), icon="CHECKMARK")
            box.label(text=tr("{cuts} breaks · {ms:.1f} ms/frame").format(
                cuts=obj["nedo_cuts"], ms=obj["nedo_mean_ms"]))
            if obj.get("nedo_loops"):
                box.label(text=tr("{stitches:,} stitches · {count} dropped").format(
                    stitches=obj["nedo_loops"], count=obj["nedo_released"]))
            if obj.get("nedo_fiber_count"):
                box.label(text=tr("{plies} plies · Max slip {slip:.4f} mm").format(
                    plies=obj["nedo_fiber_count"], slip=obj["nedo_slip_mm"]))
            if obj.get("nedo_fiber_particles"):
                box.label(text=tr("3D collisions · {count:,} particles").format(count=obj['nedo_fiber_particles']))
                if "nedo_plies_broken" in obj:
                    box.label(text=tr("{broken:,} broken plies · {partial:,} partial breaks").format(
                        broken=obj["nedo_plies_broken"], partial=obj["nedo_partial"]))
                    if obj.get("nedo_staggered"):
                        box.label(text=tr("Staggered breaks in {count:,} bundles").format(
                            count=obj["nedo_staggered"]))
                if obj.get("nedo_objects"):
                    box.label(text=tr("Joint bake × {count} · Total time for group").format(
                        count=obj["nedo_objects"]))
                    box.label(text=tr("Cross-object contacts  {count}").format(count=obj['nedo_between']))
                box.label(text=tr("Swept contacts  {count}").format(count=obj['nedo_fiber_swept']))
                if obj.get("nedo_fiber_budget"):
                    box.label(text="Contact iteration limit reached", icon="INFO")
                    box.label(text="Check overlaps and increase iterations if needed")
            if obj.get("nedo_digits"):
                box.label(text=tr("Finger contacts  {contacts} / {fingers}").format(
                    contacts=obj["nedo_contacts"], fingers=obj["nedo_digits"]))
            box.label(text="Play the timeline. The cache stays with the project")
            box.operator("nedo_cloth.source", text="Show All Source Meshes" if obj.get("nedo_group") else "Show Source Mesh",
                         icon="LOOP_BACK")
            return

        if obj and obj.type == "MESH" and context.mode == "OBJECT":
            arch = obj.nedo_cloth
            if _fold(layout, arch, "arch_panel"):
                box = layout.box()
                box.label(text="Place the 3D cursor at the tear center", icon="PIVOT_CURSOR")
                box.label(text="Copy the current pose without CUDA")
                for field in ("arch_width_mm", "arch_height", "arch_offset", "arch_length", "arch_roll",
                              "arch_finger", "arch_radius_mm", "arch_reach_mm"):
                    box.prop(arch, field)
                if not arch.arch_finger:
                    box.label(text="Leave blank to create a fingertip control")
                box.operator("nedo_cloth.arch_tear", icon="MOD_CLOTH")

        if not runtime_ui.can_bake(context):
            box = layout.box()
            if runtime_ui.status.process:
                box.label(text="Managing the runtime", icon="TIME")
            else:
                box.label(text="Runtime not ready", icon="ERROR")
            box.operator("preferences.addon_show", text="Open Add-on Preferences", icon="PREFERENCES").module = __package__
        for op, title in (("hand_example", "Hand Tear"), ("example", "Stretch")):
            demo = layout.row(align=True)
            demo.label(text=title)
            for item, label in (("WOVEN", "Woven"), ("STOCKING", "Hosiery"), ("FISHNET", "Fishnet")):
                demo.operator("nedo_cloth." + op, text=label).fabric = item
        layout.operator("nedo_cloth.stitch_example", text="Hand Tear · Knit Loops")
        if not obj or obj.type != "MESH" or obj.mode != "OBJECT":
            layout.label(text="Select a garment mesh in Object Mode", icon="INFO")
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
                box.label(text="Join edge midpoints across faces. Use quads", icon="INFO")
                box.label(text="Include full edges in the pin group")
            else:
                box.label(text="Each edge forms one yarn segment", icon="INFO")
                if len(obj.data.polygons):
                    box.label(text="Only edges are used. Faces are ignored")
        box.prop_search(o, "pin_group", obj, "vertex_groups")
        box.prop(o, "collider")
        box.prop(o, "tearing")
        if o.tearing:
            box.prop_search(o, "weak_group", obj, "vertex_groups")
            if not (net or stitch):
                box.prop(o, "grain")
                if o.grain in ("U", "V") and not obj.data.uv_layers.active:
                    box.label(text="No UV map. Using local Z", icon="INFO")
                box.prop(o, "refine")
                if o.refine and not o.weak_group:
                    box.label(text="No weak zone. Subdividing the whole mesh", icon="INFO")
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
            row.prop(s, "start", text="Start")
            row.prop(s, "end", text="End")
        if _fold(box, s, "advanced"):
            for key in ("clearance_mm", "gravity", "damping", "graph", "hide_source", "cache_directory"):
                box.prop(s, key)
        try:
            cfg = read_settings(context.scene, obj)
            layout.label(text=tr("{frames} frames · {steps} substeps × {iterations} iterations").format(
                frames=cfg.frames, steps=cfg.substeps, iterations=cfg.iterations))
            if cfg.fiber_collision:
                segments = _fiber_minimum(obj.data, cfg)
                layout.label(text=tr("Source mesh ≥ {count:,} ply segments").format(count=segments))
                if cfg.fiber_geometry:
                    mib = (32 + 12 * segments * cfg.frames) / (1024 * 1024)
                    layout.label(text=tr("Ply cache ≥ {size:.1f} MiB").format(size=mib))
        except ValueError as error:
            layout.label(text=tr(str(error)), icon="ERROR")
            return
        row = layout.row()
        row.scale_y = 1.45
        row.operator("nedo_cloth.bake", text="Bake to New Object", icon="REC").coupled = False
        if cfg.fiber_collision:
            count = sum(o.type == "MESH" for o in context.selected_objects)
            if count > 1:
                box = layout.box()
                box.label(text="Fiber Contacts Across Objects")
                try:
                    items = joint_objects(context)
                    rounds = max(c.fiber_iterations for _, c in items)
                    box.label(text=tr("{rounds} iterations · Separate garment caches").format(rounds=rounds))
                    row = box.row()
                    row.operator("nedo_cloth.bake", text=tr("Bake {count} Garments Together").format(count=count),
                                 icon="REC").coupled = True
                except ValueError as error:
                    box.label(text=tr(str(error)), icon="ERROR")
            else:
                layout.label(text="Select multiple garments for a joint bake", icon="INFO")
        if operators.last_message:
            layout.label(text=operators.last_message[:65], icon="INFO")


CLASSES = (NEDO_PT_cloth,)
