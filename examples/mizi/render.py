# SPDX-License-Identifier: GPL-3.0-or-later
"""Light the baked MIZI study in a clean studio, then render selected frames."""

from pathlib import Path
from mathutils import Vector
import sys
import bpy

s = bpy.context.scene
args = sys.argv[sys.argv.index("--") + 1 :]
if not bpy.app.background or Path(bpy.data.filepath).name != "MIZI-Take.blend":
    raise RuntimeError("Use background Blender with a fresh MIZI-Take.blend.")
if len(args) < 4:
    raise ValueError("Expected: -- NEW_FOLDER SAMPLES PERCENT all|FRAME [FRAME ...]")
studio = Path(bpy.data.filepath).with_name("MIZI-Studio.blend")
if studio.exists():
    raise FileExistsError(studio)
frames = range(1, 49) if args[3:] == ["all"] else list(map(int, args[3:]))
if not all(1 <= n <= 48 for n in frames):
    raise ValueError("Frame numbers must be in 1–48.")
dest = Path(args[0]).resolve()
dest.mkdir(exist_ok=False, parents=True)
s.render.engine = "CYCLES"
pref = bpy.context.preferences.addons["cycles"].preferences
s.cycles.device = "CPU"
try:
    pref.compute_device_type = "OPTIX"
except TypeError:
    print("OptiX unavailable, using CPU for rendering.")
else:
    pref.get_devices()
    for d in pref.devices:
        d.use = d.type == "OPTIX"
        if d.use:
            s.cycles.device = "GPU"
s.cycles.samples = int(args[1])
s.cycles.max_bounces = 4
s.cycles.diffuse_bounces = 2
s.cycles.use_denoising = True
s.render.use_persistent_data = True
s.render.resolution_x = 1536
s.render.resolution_y = 816
s.render.resolution_percentage = int(args[2])
s.render.image_settings.file_format = "PNG"
s.view_settings.view_transform = "AgX"
s.view_settings.look = "AgX - Medium High Contrast"
s.world = bpy.data.worlds.new("Gallery")
s.world.color = (0.115, 0.14, 0.16)
focus = Vector((0.095, 0.186, 0.222))


def aim(obj, shift, look=focus):
    obj.location = look + Vector(shift)
    obj.rotation_euler = (-Vector(shift)).to_track_quat("-Z", "Y").to_euler()
    s.collection.objects.link(obj)
    return obj


def lamp(name, pos, size, power, rgb):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.size, light.color = power, size, rgb
    aim(bpy.data.objects.new(name, light), pos)


cam = bpy.data.cameras.new("Closeup")
s.camera = aim(bpy.data.objects.new("Camera", cam), (0.048, -0.49, 0.106))
cam.lens = 74
cam.clip_start = 0.002
lamp("Silk", (-0.22, -0.22, 0.29), 0.245, 3.2, (1.0, 0.91, 0.78))
lamp("Edge", (0.16, 0.155, 0.128), 0.13, 4.8, (0.62, 0.82, 1.0))
lamp("Fill", (0.27, -0.17, -0.025), 0.17, 1.75, (0.75, 0.88, 1.0))
lamp("Warm rim", (-0.24, 0.11, -0.065), 0.16, 1.6, (1.0, 0.55, 0.32))


def shader(m, col, rough=0.5):
    if bpy.app.version < (5, 0, 0):
        m.use_nodes = True
    ps = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    ps.inputs["Base Color"].default_value = (*col, 1.0)
    ps.inputs["Roughness"].default_value = rough
    return ps


def texture(m, ps, cloth):
    tree = m.node_tree
    v = tree.nodes.new("ShaderNodeTexCoord")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1220 if cloth else 390
    noise.inputs["Detail"].default_value = 2
    tree.links.new(v.outputs["UV" if cloth else "Generated"], noise.inputs["Vector"])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25 if cloth else 0.23
    bump.inputs["Distance"].default_value = 0.00013
    if cloth:
        warp = tree.nodes.new("ShaderNodeTexWave")
        warp.bands_direction = "X"
        warp.inputs["Scale"].default_value = 520
        warp.inputs["Distortion"].default_value = 0.4
        tree.links.new(v.outputs["UV"], warp.inputs["Vector"])
        weft = tree.nodes.new("ShaderNodeTexWave")
        weft.bands_direction = "Y"
        weft.inputs["Scale"].default_value = 345
        tree.links.new(v.outputs["UV"], weft.inputs["Vector"])
        combine = tree.nodes.new("ShaderNodeMath")
        combine.operation = "MULTIPLY"
        tree.links.new(warp.outputs["Fac"], combine.inputs[0])
        tree.links.new(weft.outputs["Fac"], combine.inputs[1])
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.93, 0.90, 0.84, 1)
        ramp.color_ramp.elements[1].color = (0.36, 0.37, 0.36, 1)
        tree.links.new(combine.outputs[0], ramp.inputs[0])
        tree.links.new(ramp.outputs[0], ps.inputs["Base Color"])
        tree.links.new(combine.outputs[0], bump.inputs["Height"])
        bump.inputs["Distance"].default_value = 0.00028
    else:
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs[0], ps.inputs["Normal"])


mat = bpy.data.materials["MIZI.White"]
bs = shader(mat, (0.78, 0.765, 0.72), 0.52)
bs.inputs["Sheen Weight"].default_value = 0.26
texture(mat, bs, True)
shader(bpy.data.materials["MIZI.Form"], (0.028, 0.19, 0.195), 0.31)
for m in bpy.data.materials:
    if m.name.startswith("NeDO"):
        bs = shader(m, tuple(a * 0.52 for a in m.diffuse_color[:3]), 0.55)
        texture(m, bs, False)
bpy.ops.mesh.primitive_plane_add(
    size=3.0, location=(0.09, 0.53, 0.225), rotation=(1.571, 0, 0)
)
plane = bpy.context.object
plane.name = "Backdrop"
ground = bpy.data.materials.new("Ink")
shader(ground, (0.012, 0.024, 0.054), 0.78)
plane.data.materials.append(ground)


# The two fixtures only illustrate the transforms of the two grip controls.
def finish(name, rgb, metal=0, rough=0.28):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    p = shader(m, rgb, rough)
    p.inputs["Metallic"].default_value = metal
    return m


def component(parent, material, pos, dims, bevel=0.55, tube=0):
    if tube:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=tube, radius=dims[0] * 0.001, depth=dims[1] * 0.001
        )
    else:
        bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.name = material.name
    if not tube:
        obj.dimensions = Vector(dims) * 0.001
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    else:
        obj.rotation_euler[0] = 1.5708
    obj.parent = parent
    obj.location = Vector(pos) * 0.001
    obj.data.materials.append(material)
    edge = obj.modifiers.new("Fillet", "BEVEL")
    edge.width = bevel * 0.001
    edge.segments = 4
    obj.modifiers.new("Normals", "WEIGHTED_NORMAL")


black = finish("Oxide", (0.024, 0.035, 0.053), 0.68, 0.29)
steel = finish("Rail", (0.37, 0.415, 0.47), 0.90, 0.265)
titanium = finish("Titanium", (0.108, 0.137, 0.163), 0.77, 0.32)
orange = finish("Enamel", (1.0, 0.19, 0.032), 0.29, 0.27)
rubber = finish("Rubber", (0.014, 0.016, 0.018), 0.04, 0.59)
for side, name in ((-1, "左手"), (1, "右手")):
    target = bpy.data.objects["NeDO · " + name]
    mount = bpy.data.objects.new("Mount", None)
    s.collection.objects.link(mount)
    mount.parent = target
    mount.rotation_euler.z = -0.27 * side
    unscale = mount.constraints.new("COPY_SCALE")
    unscale.target = target
    unscale.owner_space = unscale.target_space = "LOCAL"
    unscale.power = -1.0
    unscale.use_offset = True
    for n, y in [(1, -0.014), (7, -0.001), (12, 0.0), (27, 0.0), (33, -0.01)]:
        mount.location = (0, y, 0)
        mount.keyframe_insert(data_path="location", frame=n)
    component(mount, steel, (side * 114, -10, 0), (142, 13, 14), 1)
    component(mount, black, (side * 56, -10, 0), (30, 21, 31), 2)
    component(mount, orange, (side * 67, -10, 0), (2, 21.2, 31.25), 0.42)
    for h in (-1, 1):
        jaw = bpy.data.objects.new("Clamp", None)
        s.collection.objects.link(jaw)
        jaw.parent = mount
        for n, opening in [(1, 5.5), (7, 0), (27, 0), (31, 5.5)]:
            jaw.location.z = h * opening * 0.001
            jaw.keyframe_insert(data_path="location", frame=n)
        component(jaw, titanium, (side * 33, -8, h * 5.5), (43, 15, 8), 1.2)
        component(jaw, black, (side * 14, -7, h * 4.45), (24, 11, 6.6), 0.8)
        component(jaw, orange, (side * 3, -6, h * 4), (12, 10, 6.5), 1.15)
        component(jaw, rubber, (side * 3, -5, h * 0.85), (11, 10, 1.45), 0.3)
        for x in (19, 33):
            component(jaw, black, (side * x, -15.7, h * 5.5), (2.37, 1.0), 0.19, 40)
            component(jaw, steel, (side * x, -16.1, h * 5.5), (1.87, 1.0), 0.18, 40)
            component(jaw, black, (side * x, -16.6, h * 5.5), (0.98, 0.27), 0.04, 6)
        for i in range(5):
            component(
                jaw,
                black,
                (side * (23 + i * 1.42), -15.52, h * 5.5),
                (0.53, 0.25, 4.1),
                0.1,
            )
        component(mount, titanium, (side * 80, -10, h * 9), (18, 11, 3.5), 0.55)
        component(mount, black, (side * 60, -20.6, h * 10), (2.85, 1.0), 0.18, 48)
        component(mount, steel, (side * 60, -21, h * 10), (2.23, 1.0), 0.15, 48)
        component(mount, black, (side * 60, -21.5, h * 10), (1.2, 0.3), 0.05, 6)

bpy.context.preferences.filepaths.save_version = 0
s.frame_set(21)
for area in bpy.context.screen.areas:
    if area.type == "VIEW_3D":
        area.spaces.active.region_3d.view_perspective = "CAMERA"
        area.spaces.active.overlay.show_overlays = False
        area.spaces.active.shading.color_type = "MATERIAL"
bpy.ops.object.select_all(action="DESELECT")
cloth = bpy.data.objects["MIZI.White · NeDO"]
cloth.select_set(True)
bpy.context.view_layer.objects.active = cloth
s.render.filepath = "//frames/"
bpy.ops.wm.save_as_mainfile(filepath=str(studio), compress=True)
for n in frames:
    s.frame_set(n)
    s.render.filepath = str(dest / ("%03d.png" % n))
    bpy.ops.render.render(write_still=True)
