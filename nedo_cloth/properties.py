"""Persistent scene controls and material presets. No solver dependencies."""
import math
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from .runtime.settings import FABRICS, QUALITY, Settings

MATERIAL_ITEMS = [
    ("WOVEN", "Woven Cloth", "Split along local tension and keep the faces on both sides of the tear"),
    ("STOCKING", "Hosiery · Laddering", "Run along the knitted columns and let the remaining cross threads snap as they tighten"),
    ("FISHNET", "Fishnet · Individual Strands", "Treat each mesh edge as yarn. A break leaves two free ends that can recoil"),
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

    runtime_advanced: BoolProperty(
        name="Advanced Runtime Settings", default=False, options={"SKIP_SAVE"})
    python_path: StringProperty(
        name="NeDO Runtime Python", subtype="FILE_PATH",
        description="Select python.exe or python from a separate environment. Leave blank to use the registered local runtime")
    installer_python: StringProperty(
        name="Installer Python", subtype="FILE_PATH",
        description="Optional standalone 64-bit Python 3.12–3.14. Leave blank for automatic setup on Windows x64")
    managed_only: BoolProperty(
        name="Managed Runtime Only", default=False,
        description="Disable to find external runtimes automatically. A manually selected Python always takes priority")

    def draw(self, context):
        from .runtime_ui import draw_preferences
        draw_preferences(self, context)


class NEDO_PG_cloth(bpy.types.PropertyGroup):
    arch_panel: BoolProperty(name="Arch Tear & Rim Pull", default=False)
    arch_width_mm: FloatProperty(name="Opening Width (mm)", min=2, max=500, default=36)
    arch_height: FloatProperty(name="Arch Height / Width", min=.15, max=.55, default=.351, precision=3)
    arch_offset: FloatProperty(name="Ladder Offset", min=-.33, max=.33, default=-.265, precision=3,
                               description="Offset as a fraction of the opening width. Negative moves left, positive moves right")
    arch_length: FloatProperty(name="Ladder Length / Width", min=.30, max=1.8, default=1.425, precision=3)
    arch_roll: FloatProperty(name="Rotate About Normal", default=0, subtype="ANGLE")
    arch_radius_mm: FloatProperty(name="Fingertip Influence (mm)", default=14, min=1, max=500)
    arch_reach_mm: FloatProperty(name="Release Height (mm)", default=28, min=1, max=500,
                                description="Let the fabric slide off smoothly when the fingertip rises too far")
    arch_finger: PointerProperty(name="Fingertip Contact", type=bpy.types.Object,
                                 description="Place the object origin at the contact point. Leave blank to create an empty")
    hook_engage: FloatProperty(name="Hook Engagement", default=1.0, min=0, max=1, subtype="FACTOR",
                                description="Keyframe entry and withdrawal. Use 0 for release or 1 to fully catch the rim")
    hook_radius_mm: FloatProperty(name="Fingertip Radius (mm)", default=7, min=0.5, max=60,
                                  description="Radius of the fingertip in contact with the stitches")
    hook_strength: FloatProperty(name="Break Load Multiplier", default=1.0, min=0.1, max=8.0,
                                 description="Lower values release stitches more easily. Higher values resist a stronger pull")
    hook_stiffness: FloatProperty(name="Fingertip Stiffness", default=1.0, min=0.1, max=5.0,
                                  description="Lower values let the yarn hold the fingertip back. Higher values keep it closer to its target")
    arch_pull_a: PointerProperty(name="Left Grip", type=bpy.types.Object,
                                 description="Align with the left end of the opening at the start frame and keyframe the outward pull")
    arch_pull_b: PointerProperty(name="Right Grip", type=bpy.types.Object,
                                 description="Align with the right end of the opening at the start frame and keyframe the outward pull")
    arch_spread_engage: FloatProperty(name="Grip Engagement", default=1.0, min=0, max=1, subtype="FACTOR",
                                       description="Keyframe the release. Use 1 for a firm grip with both rods or 0 to let go")
    arch_spread_strength: FloatProperty(name="Release Strength", default=1.0, min=0.1, max=5.0,
                                         description="Scale the release threshold of each column. Higher values resist slipping. Baking uses the current value")
    last_take: StringProperty(name="Last Result", options={"HIDDEN"})
    fabric: EnumProperty(name="Fabric", items=MATERIAL_ITEMS, default="WOVEN", update=_material)
    net_source: EnumProperty(name="Net Source", default="EDGES", items=[
        ("EDGES", "Original Mesh Edges", "Use one yarn segment per mesh edge, including meshes without faces"),
        ("DIAMOND", "Diamond Net from Faces", "Connect adjacent edge midpoints on each face. Best on regular quads. Inherits pin and weak groups")])
    stitch: BoolProperty(name="Individual Stitches", default=False,
                         description="Build loops from regular quads and simulate the yarn. Disable to use a cloth surface with cross threads")
    stitch_detail: IntProperty(name="Stitches per Edge", min=1, max=3, default=1,
                               description="Subdivide each quad along both axes. Values of 1, 2 and 3 give 1, 4 and 9 stitches per face")
    stitch_lock: FloatProperty(name="Loop Interlock", min=.05, max=2, default=.65,
                               description="How strongly adjacent loops lock together")
    stitch_bend: FloatProperty(name="Yarn Bend Resistance", min=0, max=1, default=.12,
                               description="Resistance to bending each loop")
    microfibers: BoolProperty(name="Microfibers", default=False,
                              description="Simulate individual plies in fishnet and knitted yarns with individual stitches")
    fiber_count: IntProperty(name="Plies per Yarn", min=2, max=8, default=4,
                             description="Number of fiber plies in each yarn")
    fiber_friction: FloatProperty(name="Interfiber Friction", min=0, max=2, default=.35,
                                   description="Friction as plies slide past each other")
    fiber_twist: FloatProperty(name="Twist (turns/m)", min=0, max=500, default=24.,
                               description="Turns per meter of yarn. Set to 0 for untwisted plies")
    fiber_collision: BoolProperty(name="Full 3D Ply Collisions", default=False,
                                  description="Continuously check contacts within and between yarns and at broken ends. Select multiple objects to bake collisions between them")
    fiber_iterations: IntProperty(name="Fiber Collision Passes", min=1, max=16, default=3,
                                  description="Contact searches per substep. Try 1–2 for previews or 4–6 for dense overlaps")
    fiber_breaks: BoolProperty(name="Independent Ply Breaks", default=True,
                               description="Each ply fails under its own stretch, friction and fatigue. The rest keep carrying load until the last ply breaks")
    fiber_variation: FloatProperty(name="Ply Strength Variation", min=0., max=.6, default=.16, subtype="FACTOR",
                                   description="Vary ply strength using the random seed. At 0 each ply can still break independently under load")
    fiber_geometry: BoolProperty(name="Separate Ply Geometry", default=False,
                                 description="Show individual plies for close-ups. Requires microfibers and adds geometry")
    pin_group: StringProperty(name="Pin Group", description="Vertices with a weight of at least 0.5 follow the animation")
    pin_driver: PointerProperty(name="Pin Target", type=bpy.types.Object, poll=_mesh,
                                description="Optional animated mesh with matching topology. Leave blank to use the garment animation")
    weak_group: StringProperty(name="Weak Region", description="Weights from 0 to 1 reduce breaking strain by up to 72% and define the local refinement region")
    collider: PointerProperty(name="Collider", type=bpy.types.Object, poll=_mesh,
                              description="Use a mesh with constant topology throughout the simulation. Armatures and shape keys are supported")
    finger_collision: BoolProperty(name="Finger Collisions", default=False,
                                   description="Use capsules following the finger joints to detect contact, even without a local grip")
    swept_contact: BoolProperty(name="High-Speed Sweeps", default=True,
                                description="Check relative motion between finger joints and entire yarn segments at high speeds. Point sweeps remain active when disabled")
    finger_collection: PointerProperty(name="Finger Collection", type=bpy.types.Collection,
                                       description="Collection of hand rigs or joint empties. Leave blank to use the gloves in the hand-tearing demo")
    finger_margin_mm: FloatProperty(name="Finger Clearance (mm)", min=0, max=10, default=.4, precision=3,
                                    description="Extra gap between finger proxies and the fabric, independent of body clearance")
    finger_friction: FloatProperty(name="Contact Friction", min=0, max=2, default=.45,
                                   description="Friction between the fingers and fabric. Adjust pad friction separately to control slipping in a grip")
    grip: BoolProperty(name="Hand Tearing · Local Grip", default=False,
                       description="Use one or two controllers to pull selected vertices and let the fabric recoil on release")
    grip_left_group: StringProperty(name="Left Hand Group", description="Vertices held by the left fingers. Weights control how firmly each vertex is held")
    grip_right_group: StringProperty(name="Right Hand Group", description="Vertices held by the right fingers. Exclude vertices held by the left hand or pin group")
    grip_left: PointerProperty(name="Left Hand Controller", type=bpy.types.Object, poll=_hand,
                               description="Follow the world transform of an object, such as an empty parented to a finger bone")
    grip_right: PointerProperty(name="Right Hand Controller", type=bpy.types.Object, poll=_hand,
                                description="Follow the world transform of an object, such as an empty parented to a finger bone")
    grip_strength: FloatProperty(name="Grip Strength", min=0, max=2, default=1.0,
                                  description="How firmly the hand grips the fabric. Set to 0 to apply no force")
    grip_friction: FloatProperty(name="Pad Friction", min=0, max=2, default=.8,
                                  description="Lower values allow more slip. At 0 the fabric slides freely")
    grip_start: IntProperty(name="Grip Start Frame", default=1, min=-1048574, max=1048574)
    grip_close: IntProperty(name="Grip Closed Frame", default=7, min=-1048574, max=1048574)
    grip_release: IntProperty(name="Release Start Frame", default=27, min=-1048574, max=1048574,
                                description="Set to 0 to keep gripping until the end of the bake")
    grip_end: IntProperty(name="Fully Released Frame", default=31, min=-1048574, max=1048574)
    tearing: BoolProperty(name="Allow Tearing", default=True)
    tear_ratio: FloatProperty(name="Break Stretch Ratio", min=1.01, max=10, default=1.42, precision=3,
                              description="A ratio of 1.42 means 42% extension beyond rest length. Grain direction, weak regions and fatigue also affect tearing")
    fatigue: FloatProperty(name="Fatigue Time (s)", min=0, max=60, default=.32, precision=3,
                           description="Accumulate damage near the breaking threshold. At 0 only the current stretch counts")
    anisotropy: FloatProperty(name="Anisotropy", min=0, max=1, default=.12,
                              description="Higher values favor tears along the selected grain and limit sideways propagation")
    grain: EnumProperty(name="Run Direction", default="V", items=[
        ("V", "UV · V Axis", "Follow V in the active UV map. Fall back to the local Z axis if no valid UVs are available"),
        ("U", "UV · U Axis", "Follow U in the active UV map. Fall back to the local Z axis if no valid UVs are available"),
        ("Z", "Object Z Axis", "Use the local Z axis at the start frame"), ("X", "Object X Axis", "Use the local X axis at the start frame"),
        ("Y", "Object Y Axis", "Use the local Y axis at the start frame")])
    propagation: FloatProperty(name="Crack Tip Propagation", min=0, max=.90, default=.30,
                               description="Reduce strength near crack tips. Propagation stops when the load is removed")
    scatter: FloatProperty(name="Strength Variation", min=0, max=.6, default=.055, precision=3)
    seed: IntProperty(name="Random Seed", min=0, default=17)
    limit: IntProperty(name="Breaks per Frame", min=1, max=4096, default=12,
                       description="Limit the number of new edge breaks per frame. Low values can delay fast tears")
    protect_pins: BoolProperty(name="Protect Pins", default=True,
                               description="Preserve triangles and yarn segments containing pins. Allows GPU buffer reuse with self-collision off")
    refine: IntProperty(name="Local Refinement", min=0, max=2, default=0,
                        description="Subdivide the weak region and transition triangles. Without a weak region, subdivide the entire garment")
    ladders: FloatProperty(name="Cross Thread Retention", min=0, max=1, default=0,
                           description="Probability of leaving a thread across each split. These threads can carry load, recoil and break")
    ladder_span: FloatProperty(name="Cross Thread Break Span", min=.1, max=40, default=6.0,
                               description="Average span at break, in units of the original edge length at the tear")
    run_opening: FloatProperty(name="Main Opening Size", min=0, max=1, default=0., subtype="FACTOR",
                              description="Raise to let more cross threads near the first break fail early under tension. Use 0 to keep the original span")
    rung_fibers: IntProperty(name="Plies per Cross Thread", min=1, max=6, default=1,
                             description="Display each cross thread as 1–6 plies during playback. They share one load and break together")
    radius_mm: FloatProperty(name="Yarn Radius (mm)", min=.01, max=10, default=.35, precision=3)
    knot_shear: FloatProperty(name="Knot Shear Resistance", min=0, max=1, soft_max=.10, default=0., precision=3,
                              description="Resistance to opening the knot angle, relative to stretch stiffness. At 0 the net narrows freely")
    density: FloatProperty(name="Areal Density (kg/m²)", min=.002, max=10, default=.20, precision=3)
    stretch: FloatProperty(name="Stretch Stiffness", min=.01, max=1000, default=16)
    area: FloatProperty(name="Area Stiffness", min=0, max=2000, default=32)
    bending: FloatProperty(name="Bending Stiffness", min=0, max=1, default=.0008, precision=6)
    friction: FloatProperty(name="Friction", min=0, max=2, default=.55)
    detailed: BoolProperty(name="Material and Fracture", default=False)


class NEDO_PG_scene(bpy.types.PropertyGroup):
    quality: EnumProperty(name="Quality", items=[
        ("PREVIEW", "Quick Preview", "At 24 fps use 4 substeps, 6 iterations and 1 fracture check per frame"),
        ("BALANCED", "Balanced", "At 24 fps use 7 substeps, 12 iterations and 2 fracture checks per frame"),
        ("FINE", "Fine Bake", "At 24 fps use 12 substeps, 24 iterations and 4 fracture checks per frame"),
        ("CUSTOM", "Custom", "Set substeps, iterations and fracture checks manually")], default="BALANCED")
    scene_range: BoolProperty(name="Use Scene Frame Range", default=True)
    start: IntProperty(name="Start Frame", default=1, min=-1048574, max=1048574)
    end: IntProperty(name="End Frame", default=48, min=-1048574, max=1048574)
    substeps: IntProperty(name="Substeps per Frame", default=7, min=1, max=120)
    iterations: IntProperty(name="Iterations per Substep", default=12, min=1, max=100)
    checks: IntProperty(name="Fracture Checks per Frame", default=2, min=1, max=120)
    gravity: FloatProperty(name="Gravity (m/s²)", default=9.81, min=0, max=100)
    damping: FloatProperty(name="Air Damping", default=1.4, min=0, max=50)
    self_collision: BoolProperty(name="Self-Collision · DAT", default=False,
                                 description="Use NeDO self-contact and step truncation for layers and close-ups. Rebuild the collision table after a tear")
    clearance_mm: FloatProperty(name="Collision Clearance (mm)", min=.05, max=100, default=2, precision=2)
    cache_directory: StringProperty(name="Cache Directory", subtype="DIR_PATH",
                                    description="Defaults to NeDO_Cache next to the project. Unsaved projects use the local data directory")
    hide_source: BoolProperty(name="Hide Source After Bake", default=True)
    graph: BoolProperty(name="Reuse CUDA Graph", default=True,
                        description="Reduce kernel launch overhead. Disable for drivers without CUDA Graph support. CUDA is still required")
    advanced: BoolProperty(name="Solver and Cache", default=False)


def grip_groups(obj, require_controllers=True):
    """Validate references without evaluating a mesh while drawing the panel."""
    from .i18n import tr

    o = obj.nedo_cloth
    if o.grip_close < o.grip_start:
        raise ValueError(tr("Grip Closed Frame must be at or after Grip Start Frame"))
    if o.grip_release and not o.grip_close <= o.grip_release <= o.grip_end:
        raise ValueError(tr("Release must start between the closed grip and full release frames"))
    groups = (o.grip_left_group, o.grip_right_group)
    if not any(groups):
        raise ValueError(tr("Assign a left or right hand group first"))
    if groups[0] == groups[1]:
        raise ValueError(tr("The left and right hands must use different vertex groups"))
    for label, name, controller in zip((tr("left hand"), tr("right hand")), groups, (o.grip_left, o.grip_right)):
        if name and name not in obj.vertex_groups:
            raise ValueError(tr("The {label} group {name} was not found").format(label=label, name=name))
        if name and name == o.pin_group:
            raise ValueError(tr("The {label} group cannot also be the pin group").format(label=label))
        if name and controller is None and require_controllers:
            raise ValueError(tr("Select or create a {label} controller").format(label=label))
        if controller and not name:
            raise ValueError(tr("Select the {label} group or clear the {label} controller").format(label=label))
        if controller == obj:
            raise ValueError(tr("The garment cannot be its own grip controller"))
    return groups


def read_settings(scene, obj):
    from .i18n import tr

    s, o = scene.nedo_bake, obj.nedo_cloth
    start, end = (scene.frame_start, scene.frame_end) if s.scene_range else (s.start, s.end)
    if end <= start:
        raise ValueError(tr("End Frame must be later than Start Frame"))
    if o.grip:
        grip_groups(obj)
        if o.grip_start >= end or (o.grip_release and o.grip_end <= start):
            raise ValueError(tr("The grip interval falls outside the bake range"))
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
