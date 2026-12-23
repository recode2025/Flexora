"""Build a portable, three-material NeDO study from real add-on bakes.

Use Blender 3.6 for the oldest readable file. See README_zh.md for commands.
"""
# ruff: noqa: E402 -- Blender CLI does not add the source tree to sys.path.
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import nedo_cloth

# Material, center, grid, travel per clamp (m), tint, and captions.
SWATCHES = [
    ("WOVEN", -.514, 36, 48, .023, (.018, .195, .192), "Woven", "01    /    BIAS TEAR"),
    ("STOCKING", -.025, 24, 32, .041, (.42, .052, .043), "Hosiery", "02    /    LADDER RUN"),
    ("FISHNET", .495, 32, 44, .066, (.016, .037, .097), "Fishnet", "03    /    STRAND BREAK"),
]


def material(name, rgb, roughness=.62, metal=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1.)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metal
    return mat


def textile(name, rgb, knit):
    """A UV-scale warp and weft normal, independent of the simulated seam."""
    mat = material(name, rgb, .57 if knit else .73)
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    for input_name in ("Sheen Weight", "Sheen"):
        if input_name in bsdf.inputs:
            bsdf.inputs[input_name].default_value = .19 if knit else .11
    tex = tree.nodes.new("ShaderNodeTexCoord")
    tex.location = (-1080, 280)
    separate = tree.nodes.new("ShaderNodeSeparateXYZ")
    separate.location = (-915, 280)
    tree.links.new(tex.outputs["UV"], separate.inputs[0])
    mix = tree.nodes.new("ShaderNodeMath")
    mix.operation = "MULTIPLY" if not knit else "ADD"
    mix.location = (-370, 250)
    for i, scale in enumerate((152, 203) if knit else (118, 159)):
        product = tree.nodes.new("ShaderNodeMath")
        product.operation = "MULTIPLY"
        product.location = (-740, 300 - i * 200)
        product.inputs[1].default_value = math.tau * scale
        tree.links.new(separate.outputs[i], product.inputs[0])
        wave = tree.nodes.new("ShaderNodeMath")
        wave.operation = "SINE"
        wave.location = (-560, 300 - i * 200)
        tree.links.new(product.outputs[0], wave.inputs[0])
        tree.links.new(wave.outputs[0], mix.inputs[i])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.location = (-175, 185)
    bump.inputs["Strength"].default_value = .28
    bump.inputs["Distance"].default_value = .00016
    tree.links.new(mix.outputs[0], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    # Modulate the fibre dye, keeping the highlights from the rough surface.
    tone = tree.nodes.new("ShaderNodeMapRange")
    tone.location = (-260, -110)
    tone.inputs["From Min"].default_value = -2 if knit else -1
    tone.inputs["From Max"].default_value = 2 if knit else 1
    tree.links.new(mix.outputs[0], tone.inputs["Value"])
    dye = tree.nodes.new("ShaderNodeMixRGB")
    dye.location = (-36, -110)
    dye.inputs[1].default_value = (*(v * .5 for v in rgb), 1)
    dye.inputs[2].default_value = (*(v * 1.5 for v in rgb), 1)
    tree.links.new(tone.outputs[0], dye.inputs[0])
    tree.links.new(dye.outputs[0], bsdf.inputs["Base Color"])
    return mat


def build_object(name, data, collection, mat=None):
    o = bpy.data.objects.new(name, data)
    collection.objects.link(o)
    if mat:
        data.materials.append(mat)
    return o


def sheet(group, name, mat, x, y, z, w, h):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x + a*w/2, y, z + b*h/2) for a, b in
                      [(-1, -1), (1, -1), (1, 1), (-1, 1)]], [], [(0, 1, 2, 3)])
    return build_object(name, mesh, group, mat)


def label(group, mat, body, x, z, size, tracking=1., align="LEFT"):
    data = bpy.data.curves.new(body, type="FONT")
    data.body, data.size = body, size
    data.align_x = align
    data.space_character = tracking
    obj = build_object(body, data, group, mat)
    obj.location = (x, .0515, z)
    obj.rotation_euler[0] = math.pi / 2
    return obj


def jaws(group, finish, edge, x, side, distance):
    # Separate display-only grip strips follow exactly the prescribed edge
    # travel of the sample. They do not participate in the simulation.
    for name, mat, depth, width, side_shift in (
            ("Grip", finish, -.0038, .0135, .0045),
            ("Lip", edge, -.0044, .0012, -.0014)):
        vertices, faces = [], []
        for j in range(33):
            r = 2*j/32 - 1
            for sign in (-1, 1):
                vertices.append((x + side * (.15 + side_shift + sign * width/2),
                                 depth + .002 * math.sin((r + 1)*math.pi), r*.201))
            if j:
                n = j * 2
                faces.append((n-2, n-1, n+1, n))
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices, [], faces)
        o = build_object(name, mesh, group, mat)
        o.shape_key_add(name="Basis")
        key = o.shape_key_add(name="Pull", from_mix=False)
        for i, p in enumerate(key.data):
            r = 2*(i//2)/32 - 1
            p.co.x += side * distance * (1 - .16 * r**2)
        for f, a in [(1, 0.), (36, 1.)]:
            key.value = a
            key.keyframe_insert(data_path="value", frame=f)
        if name == "Grip":
            mod = o.modifiers.new("Depth", "SOLIDIFY")
            mod.thickness = .007
            mod = o.modifiers.new("Soft corners", "BEVEL")
            mod.width = .0013
            mod.segments = 3


def studio(scene):
    stage = bpy.data.collections.new("Studio")
    scene.collection.children.link(stage)
    paper = material("Porcelain", (.73, .74, .705))
    ink = material("Graphite", (.012, .022, .03))
    sub = material("Stone", (.085, .115, .123))
    rule = material("Etched rule", (.35, .39, .37))
    finish = material("Brushed steel", (.12, .15, .17), .36, .68)
    edge = material("Grip highlight", (.55, .6, .58), .42, .62)
    sheet(stage, "Backdrop", paper, 0, .052, .0, 4, 2.4)
    label(stage, ink, "NeDO", -.747, .295, .062, .97)
    label(stage, sub, "CLOTH   /   FRACTURE STUDY", -.548, .303, .021, 1.14)
    label(stage, sub, "24 FPS     /     48 FRAMES", .747, .303, .019, 1.14, "RIGHT")
    sheet(stage, "Header", rule, 0, .051, .258, 1.49, .0013)
    for fabric, x, nx, ny, dist, tint, title, description in SWATCHES:
        for side in (-1, 1):
            jaws(stage, finish, edge, x, side, dist)
        label(stage, ink, title, x, -.278, .048, 1, "CENTER")
        label(stage, sub, description, x, -.321, .018, 1.2, "CENTER")
        for sign in (-1, 1):
            sheet(stage, "Zero", rule, x + sign*.15, .051, .22, .0015, .008)
        sheet(stage, "Scale", rule, x, .051, .221, .30, .001)
        sheet(stage, "Center", sub, x, .050, .22, .0035, .009)
    world = scene.world = bpy.data.worlds.new("Soft studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.62, .69, .78, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .42
    for name, loc, power, size, color in (
            ("Key", (-.65, -1.05, 1.2), 65, 1.08, (1., .92, .82)),
            ("Fill", (.86, -.94, .28), 34, 1.25, (.84, .92, 1.0)),
            ("Strip", (-.1, -.32, -.85), 9, .82, (1., .9, .82))):
        light = bpy.data.lights.new(name, "AREA")
        light.energy = power
        light.shape = "DISK"
        light.size = size
        light.color = color
        o = build_object(name, light, stage)
        o.location = loc
        o.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.cameras.new("Tension study")
    cam.type = "ORTHO"
    cam.ortho_scale = 1.61
    obj = build_object("Camera", cam, stage)
    obj.location = (0, -2.3, 0)
    obj.rotation_euler = (math.pi/2, 0, 0)
    scene.camera = obj
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.37
    scene.render.resolution_x = 1680
    scene.render.resolution_y = 840
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "//NeDO_"
    scene.render.use_file_extension = True


def demo():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    c = bpy.context
    scene = c.scene
    scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 48
    scene.nedo_bake.gravity = .65
    scene.nedo_bake.damping = 3.
    scene.nedo_bake.quality = "BALANCED"
    c.preferences.filepaths.save_version = 0
    folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    filename = folder / "NeDO_Study.blend"
    if filename.exists():
        raise FileExistsError(f"Choose a new demo directory: {filename}")
    bpy.ops.wm.save_as_mainfile(filepath=str(filename))
    studio(scene)
    results = []
    for fabric, x, nx, ny, dist, rgb, title, _ in SWATCHES:
        scene.cursor.location = (x, 0, 0)
        assert bpy.ops.nedo_cloth.example(fabric=fabric, columns=nx, rows=ny) == {"FINISHED"}
        source = c.active_object
        material_slot = (textile(title, rgb, fabric == "STOCKING")
                         if fabric != "FISHNET" else material(title, rgb, .45))
        source.data.materials[0] = material_slot
        if fabric == "STOCKING":
            source.nedo_cloth.refine = 1
            source.nedo_cloth.ladders = .92
            source.nedo_cloth.ladder_span = 10.
            source.nedo_cloth.radius_mm = .5
        if fabric == "FISHNET":
            source.nedo_cloth.radius_mm = .9
        keys = source.data.shape_keys.key_blocks
        n = len(source.data.vertices) * 3
        start, end = np.empty(n, np.float32), np.empty(n, np.float32)
        keys[0].data.foreach_get("co", start)
        keys[1].data.foreach_get("co", end)
        delta = end - start
        keys[1].data.foreach_set("co", start + delta * (dist / np.abs(delta).max()))
        keys[1].id_data.update_tag()
        assert bpy.ops.nedo_cloth.bake() == {"FINISHED"}
        result = c.active_object
        results.append(result)
        print("DEMO", result.name, result["nedo_cuts"], result["nedo_mean_ms"], flush=True)
        assert result["nedo_cuts"] > 0
        assert result.modifiers[0].filepath.startswith("//")
        cache = Path(bpy.path.abspath(result.modifiers[0].filepath))
        (cache.parent / "worker.log").unlink(missing_ok=True)
    scene.cursor.location = (0, 0, 0)
    scene.frame_set(35)
    results[-1].select_set(False)
    c.view_layer.objects.active = results[1]
    results[1].select_set(True)
    for area in c.screen.areas:
        if area.type == "VIEW_3D":
            v = area.spaces.active
            v.region_3d.view_perspective = "CAMERA"
            v.region_3d.view_camera_zoom = 9
            v.overlay.show_overlays = False
            v.shading.type = "SOLID"
            v.shading.color_type = "MATERIAL"
            v.shading.show_cavity = True
    bpy.ops.wm.save_as_mainfile(filepath=str(filename), compress=True)
    if "--render" in sys.argv:
        scene.render.filepath = str(folder / "NeDO_Study.png")
        bpy.ops.render.render(write_still=True)
    nedo_cloth.unregister()


if __name__ == "__main__":
    demo()
