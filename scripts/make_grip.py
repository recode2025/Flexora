"""Build the two-hand tear showcase in Blender using actual plug-in bakes."""
# ruff: noqa: E402
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_demo import material, textile, build_object, sheet, label, nedo_cloth


def crop(arm, origin, sign):
    """Trim a sleeve at the dividing line of the split screen, in camera space."""
    mod = arm.modifiers.new("Split screen", "NODES")
    tree = mod.node_group = bpy.data.node_groups.new("Sleeve crop", "GeometryNodeTree")
    for direction in ("INPUT", "OUTPUT"):
        if hasattr(tree, "interface"):
            tree.interface.new_socket(name="Geometry", in_out=direction, socket_type="NodeSocketGeometry")
        else:
            (tree.inputs if direction == "INPUT" else tree.outputs).new("NodeSocketGeometry", "Geometry")

    def node(kind, x, y=0):
        n = tree.nodes.new(kind)
        n.location = (x, y)
        return n
    link = tree.links.new
    geo, out = node("NodeGroupInput", -20, 200), node("NodeGroupOutput", 405, 200)
    relative = node("GeometryNodeObjectInfo", -1080, -40)
    relative.transform_space = "RELATIVE"
    relative.inputs["Object"].default_value = origin
    axis = node("ShaderNodeVectorRotate", -805, -165)
    axis.rotation_type = "EULER_XYZ"
    axis.inputs["Vector"].default_value = (sign, 0, 0)
    link(relative.outputs["Rotation"], axis.inputs["Rotation"])
    sub = node("ShaderNodeVectorMath", -805, 90)
    sub.operation = "SUBTRACT"
    link(node("GeometryNodeInputPosition", -1080, 150).outputs[0], sub.inputs[0])
    link(relative.outputs["Location"], sub.inputs[1])
    dot = node("ShaderNodeVectorMath", -530, -40)
    dot.operation = "DOT_PRODUCT"
    link(sub.outputs[0], dot.inputs[0])
    link(axis.outputs[0], dot.inputs[1])
    compare = node("ShaderNodeMath", -260)
    compare.operation = "LESS_THAN"
    compare.inputs[1].default_value = 0.
    link(dot.outputs["Value"], compare.inputs[0])
    trim = node("GeometryNodeDeleteGeometry", 190, 140)
    trim.domain = "POINT"
    link(geo.outputs[0], trim.inputs["Geometry"])
    link(compare.outputs[0], trim.inputs["Selection"])
    link(trim.outputs[0], out.inputs[0])


def sheer():
    mat = textile("Mulberry • Fine knit", (.235, .026, .069), True)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (360, 300)
    mix.inputs[0].default_value = .23
    clear = nodes.new("ShaderNodeBsdfTransparent")
    clear.location = (150, -280)
    surface = nodes.get("Material Output")
    surface.location = (600, 300)
    links.new(nodes.get("Principled BSDF").outputs[0], mix.inputs[1])
    links.new(clear.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], surface.inputs[0])
    return mat


def rig(scene):
    stage = bpy.data.collections.new("Test bench")
    scene.collection.children.link(stage)
    origin = build_object("Split plane", None, stage)
    origin.empty_display_size = .01
    ivory = material("Eggshell", (.76, .734, .699))
    ink = material("Ink", (.012, .026, .034))
    sub = material("Subheading", (.063, .092, .116))
    steel = material("Aluminium", (.135, .153, .164), .33, .50)
    sheet(stage, "Backdrop", ivory, 0, .125, .0, 3.4, 1.8)
    divider = material("Partition", (.88, .90, .92))
    emission = divider.node_tree.nodes.new("ShaderNodeEmission")
    emission.inputs[1].default_value = 2.55
    divider.node_tree.links.new(emission.outputs[0], divider.node_tree.nodes.get("Material Output").inputs[0])
    stripe = sheet(stage, "Divider", divider, 0, -.435, 0, .016, .7)
    stripe.visible_shadow = False
    for s, name, title, color in (
            (-1, "Hosiery", "01   /   LADDER RUN", (.235, .026, .069)),
            (1, "Fishnet", "02   /   YARN BREAK", (.01, .103, .115))):
        x = s * .277
        accent = material(title, color, .52)
        label(stage, ink, name, x-.231, .239, .0415)
        label(stage, sub, title, x+.231, .2445, .014, 1.15, "RIGHT")
        sheet(stage, "Rule", accent, x, .051, .2205, .462, .0014)
        for hem in (-1, 1):
            grip = sheet(stage, "Rail", steel, x, -.006, hem*.199, .312, .012)
            grip.modifiers.new("Depth", "SOLIDIFY").thickness = .010
            bevel = grip.modifiers.new("Rolled rim", "BEVEL")
            bevel.width, bevel.segments = .002, 3
            sheet(stage, "Selvedge", accent, x, -.0085, hem*.194, .302, .0012)
            for side in (-1, 1):
                sheet(stage, "Rivet", ivory, x+side*.150, -.009, hem*.2, .003, .003)
        label(stage, sub, "NeDO    /    HAND TEAR", x-.231, -.261, .014, 1.1)
        label(stage, sub, "24 FPS    /    48 FRAMES", x+.231, -.261, .014, 1.1, "RIGHT")
    world = scene.world = bpy.data.worlds.new("Diffuse studio")
    world.use_nodes = True
    sky = world.node_tree.nodes.get("Background")
    sky.inputs["Color"].default_value = (.68, .75, .85, 1)
    sky.inputs["Strength"].default_value = .55
    for name, loc, power, size, tint in (
            ("Softbox", (-.4, -.87, 1.05), 48, .95, (1., .92, .84)),
            ("Fill", (.7, -.7, .27), 24, .82, (.8, .91, 1.)),
            ("Rim", (0., .05, -.65), 6, .64, (1., .79, .69))):
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.shape, light.size, light.color = power, "DISK", size, tint
        obj = build_object(name, light, stage)
        obj.location = loc
        obj.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.cameras.new("Hand tear comparison")
    cam.type, cam.ortho_scale = "ORTHO", 1.108
    scene.camera = build_object("Camera", cam, stage)
    scene.camera.location = (0, -2.4, .005)
    scene.camera.rotation_euler = (math.pi/2, 0, 0)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.55
    scene.render.resolution_x, scene.render.resolution_y = 1600, 850
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "//Grip_"
    return origin


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    c = bpy.context
    scene = c.scene
    scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 48
    scene.nedo_bake.damping = 4.
    c.preferences.filepaths.save_version = 0
    folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    project = folder / "NeDO_Grip.blend"
    if project.exists() or (folder / "NeDO_Cache").exists():
        raise FileExistsError("Use a fresh sample directory")
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    plane = rig(scene)
    for sign, fabric in ((-1, "STOCKING"), (1, "FISHNET")):
        scene.cursor.location = (sign * .277, 0, 0)
        assert bpy.ops.nedo_cloth.hand_example(fabric=fabric, fingers=False) == {"FINISHED"}
        source = c.active_object
        o = source.nedo_cloth
        # Grip both hems to show a garment under longitudinal restraint.
        hem = [v.index for v in source.data.vertices if v.co.z < -.19999]
        source.vertex_groups[o.pin_group].add(hem, 1., "REPLACE")
        for h in (o.grip_left, o.grip_right):
            crop(h.children[0], plane, sign)
        if fabric == "STOCKING":
            source.data.materials[0] = sheer()
            o.radius_mm = .35
            o.refine = 1
            o.ladder_span = 12.
            o.limit = 12
        else:
            source.data.materials[0] = material("Deep petrol", (.008, .071, .082), .48)
            o.radius_mm = .66
        assert bpy.ops.nedo_cloth.bake() == {"FINISHED"}
        result = c.active_object
        assert result["nedo_cuts"] > 0 and result.modifiers[0].filepath.startswith("//")
        print("GRIP", fabric, result["nedo_cuts"], result["nedo_mean_ms"], flush=True)
        clip = Path(bpy.path.abspath(result.modifiers[0].filepath))
        (clip.parent / "worker.log").unlink(missing_ok=True)
    for name, f in (("Pinch", 7), ("Pull", 13), ("Let go", 27), ("Free", 31)):
        scene.timeline_markers.new(name, frame=f)
    scene.cursor.location = (0, 0, 0)
    scene.frame_set(21)
    for area in c.screen.areas:
        if area.type == "VIEW_3D":
            v = area.spaces.active
            v.region_3d.view_perspective = "CAMERA"
            v.region_3d.view_camera_zoom = 9
            v.overlay.show_overlays = False
            v.shading.type = "SOLID"
            v.shading.color_type = "MATERIAL"
            v.shading.show_cavity = True
    bpy.ops.wm.save_as_mainfile(filepath=str(project), compress=True)
    if "--render" in sys.argv:
        scene.render.filepath = str(folder / "NeDO_Grip.png")
        bpy.ops.render.render(write_still=True)
    nedo_cloth.unregister()


if __name__ == "__main__":
    main()
