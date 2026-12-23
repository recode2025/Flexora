"""Bake the paired Flexora garment study with Blender 3.6 or newer."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_demo import build_object, label, material, nedo_cloth, sheet  # noqa: E402


def stage(scene):
    studio = bpy.data.collections.new("Flexora · Textile study")
    scene.collection.children.link(studio)
    clay = material("Porcelain", (.78, .758, .729))
    ink = material("Graphite", (.013, .025, .035))
    metal = material("Brushed steel", (.12, .147, .16), .35, .47)
    knit = material("Silk · Mulberry", (.39, .028, .068), .43)
    net = material("Net · Deep teal", (.006, .092, .103), .47)
    sheet(studio, "Backdrop", clay, 0, .142, 0, 2., 1.)
    label(studio, ink, "Layered tear", -.304, .221, .046)
    for name, z, mat in (("KNIT   /   4 PLY", .244, knit), ("NET   /   4 PLY", .223, net)):
        sheet(studio, "Swatch", mat, .173, .049, z+.004, .017, .007)
        label(studio, mat, name, .195, z, .014, 1.18)
    for sign in (-1, 1):
        grip = sheet(studio, "Rail", metal, 0, -.006, sign*.199, .318, .012)
        grip.modifiers.new("Depth", "SOLIDIFY").thickness = .010
        bevel = grip.modifiers.new("Rolled rim", "BEVEL")
        bevel.width, bevel.segments = .002, 3
        for x in (-.154, .154):
            sheet(studio, "Rivet", clay, x, -.009, sign*.199, .002, .003)
    sheet(studio, "Rule", metal, 0, .051, -.225, .608, .0009)
    label(studio, ink, "FLEXORA    /    1.5", -.304, -.251, .015, 1.18)
    label(studio, ink, "TWO LAYERS     /     48 FRAMES", .304, -.251, .014, 1.14, "RIGHT")
    scene.world = bpy.data.worlds.new("Diffuse studio")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes.get("Background")
    sky.inputs["Color"].default_value = (.68, .75, .85, 1)
    sky.inputs["Strength"].default_value = .55
    for name, loc, power, size, tint in (
            ("Softbox", (-.4, -.87, 1.05), 48, .95, (1., .92, .84)),
            ("Fill", (.7, -.7, .27), 24, .82, (.8, .91, 1.)),
            ("Rim", (0., .05, -.65), 6, .64, (1., .79, .69))):
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.shape, light.size, light.color = power, "DISK", size, tint
        obj = build_object(name, light, studio)
        obj.location = loc
        obj.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    camera = bpy.data.cameras.new("Two layers")
    camera.type, camera.ortho_scale = "ORTHO", .696
    scene.camera = build_object("Full sample", camera, studio)
    scene.camera.location = (0, -1.7, 0)
    scene.camera.rotation_euler = (math.pi/2, 0, 0)
    detail = camera.copy()
    detail.ortho_scale = .068
    close = build_object("Filament detail", detail, studio)
    close.location = (.026, -.8, .013)
    close.rotation_euler = scene.camera.rotation_euler
    pinch = build_object("Finger contact", detail.copy(), studio)
    pinch.data.ortho_scale = .125
    pinch.location = (-.10, -.8, -.012)
    pinch.rotation_euler = scene.camera.rotation_euler
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 4
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.55
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 1152
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "//Layers_"
    return knit, net, close, pinch


def sample(scene, knit, net):
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 48, 24
    scene.nedo_bake.damping = 4.
    scene.nedo_bake.quality = "BALANCED"
    scene.cursor.location = (0, 0, 0)
    for marker, frame in (("Pinch", 7), ("Pull", 13), ("Release", 27), ("Free", 31)):
        scene.timeline_markers.new(marker, frame=frame)
    bpy.ops.nedo_cloth.stitch_example(columns=36, rows=48, gloves=True, fingers=True)
    lining = bpy.context.active_object
    lining.name = "01 · 针织内层"
    lining.location.y = .002
    lining.data.materials[0] = knit
    first = lining.nedo_cloth
    first.radius_mm, first.tear_ratio = .33, 1.70
    bpy.ops.nedo_cloth.hand_example(fabric="FISHNET", columns=36, rows=48, gloves=False)
    shell = bpy.context.active_object
    shell.name = "02 · 网眼外层"
    shell.location.y = -.002
    shell.data.materials[0] = net
    outer = shell.nedo_cloth
    hem = [v.index for v in shell.data.vertices if v.co.z < -.19999]
    shell.vertex_groups[outer.pin_group].add(hem, 1., "REPLACE")
    # Both garments use the same pair of animated hands. Only remove
    # the two unused empties just created in this new factory scene.
    unused = outer.grip_left, outer.grip_right
    outer.grip_left, outer.grip_right = first.grip_left, first.grip_right
    for ctrl in unused:
        bpy.data.objects.remove(ctrl, do_unlink=True)
    outer.radius_mm, outer.tear_ratio = .53, 1.55
    for props in (first, outer):
        props.finger_collision = props.swept_contact = True
        props.microfibers = props.fiber_geometry = props.fiber_collision = True
        props.fiber_breaks = True
        props.fiber_count = 4
        props.fiber_twist = 32.
        props.fiber_iterations = 4
    for obj in (lining, shell):
        obj.select_set(True)
    bpy.context.view_layer.objects.active = lining
    scene.frame_set(1)


def bake(context):
    if bpy.ops.nedo_cloth.bake(coupled=True) != {"FINISHED"}:
        raise RuntimeError("Failed to bake layers")
    groups = set()
    for item in context.selected_objects:
        path = item.modifiers[0].filepath
        if not path.startswith("//"):
            raise ValueError("Layered sample requires portable paths")
        folder = Path(bpy.path.abspath(path)).resolve().parent
        groups.add(folder.parent)
        result = json.loads((folder/"result.json").read_text(encoding="utf8"))
        stats = result["fiber_collision"]
        print("LAYER", result["fabric"], result["cuts"], stats, flush=True)
        if not stats["cross_object_contacts"] or not stats["broken_plies"] or not result["fingers"]:
            raise ValueError("Expected an inter-layer contact, broken plies and finger motion")
    if len(groups) != 1 or len(context.selected_objects) != 2:
        raise ValueError("Expected exactly two garments in one take")
    (groups.pop()/"worker.log").unlink(missing_ok=True)


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    folder = args.directory.resolve()
    project = folder/"Flexora_Layers.blend"
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError("Use a new, empty showcase directory")
    folder.mkdir(exist_ok=True, parents=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    try:
        context = bpy.context
        context.preferences.filepaths.save_version = 0
        context.preferences.view.use_translate_new_dataname = False
        scene = context.scene
        knit, net, close, pinch = stage(scene)
        bpy.ops.wm.save_as_mainfile(filepath=str(project))
        sample(scene, knit, net)
        bake(context)
        scene.frame_set(21)
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.region_3d.view_perspective = "CAMERA"
                view.region_3d.view_camera_zoom = 7
                view.overlay.show_overlays = False
                view.shading.type = "SOLID"
                view.shading.color_type = "MATERIAL"
                view.shading.show_cavity = True
        bpy.ops.wm.save_as_mainfile(filepath=str(project), compress=True)
        if args.render:
            for camera, frame, name in ((scene.camera, 21, "Flexora_Layers"), (close, 20, "Flexora_Layers_detail"),
                                        (pinch, 17, "Flexora_Layers_grip")):
                scene.camera = camera
                scene.frame_set(frame)
                scene.render.filepath = str(folder / (name+".png"))
                bpy.ops.render.render(write_still=True)
    finally:
        nedo_cloth.unregister()


if __name__ == "__main__":
    main()
