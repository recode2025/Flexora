"""Bake the stitch and finger contact showcase using Blender and NeDO.

blender --background --factory-startup --python-exit-code 1 --python scripts/make_stitches.py -- dist/NeDO_Stitches --render
"""
# ruff: noqa: E402 -- Blender CLI does not add the scripts folder to sys.path.
import argparse
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_grip import crop, material, nedo_cloth, rig


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path,
                        default=Path(__file__).resolve().parents[1] / "dist" / "NeDO_Stitches")
    parser.add_argument("--render", action="store_true", help="Render the cover and two yarn close-ups")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def setup(scene):
    scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 48
    scene.nedo_bake.damping = 4.
    plane = rig(scene)
    # Reuse the NeDO_Grip lighting, scale and framing for direct comparison.
    captions = {
        "01   /   LADDER RUN": "01   /   KNIT LOOPS",
        "02   /   YARN BREAK": "02   /   DIAMOND MESH",
        "NeDO    /    HAND TEAR": "NeDO    /    FINGER CONTACT",
    }
    for obj in scene.objects:
        if obj.type == "FONT" and obj.data.body in captions:
            obj.data.body = captions[obj.data.body]
            obj.name = obj.data.name = obj.data.body
    for label, frame in (("Pinch", 7), ("Pull", 13), ("Let go", 27), ("Free", 31)):
        scene.timeline_markers.new(label, frame=frame)
    scene.render.filepath = "//Stitches_"
    return plane


def add_sample(scene, plane, sign):
    scene.cursor.location = (sign * .277, 0, 0)
    if sign < 0:
        status = bpy.ops.nedo_cloth.stitch_example(columns=36, rows=48, gloves=True, fingers=True)
        yarn = material("Mulberry • Knit loops", (.235, .026, .069), .52)
    else:
        status = bpy.ops.nedo_cloth.hand_example(fabric="FISHNET", gloves=True, fingers=True)
        yarn = material("Deep petrol • Net", (.008, .071, .082), .48)
    if status != {"FINISHED"}:
        raise RuntimeError("Could not generate the hand tear sample")
    source = bpy.context.active_object
    o = source.nedo_cloth
    if sign > 0:
        # The stitch sample already has both hems restrained. Add the same
        # lower rail to the fishnet for a common boundary condition.
        hem = [v.index for v in source.data.vertices if v.co.z < -.19999]
        source.vertex_groups[o.pin_group].add(hem, 1., "REPLACE")
    for ctrl in (o.grip_left, o.grip_right):
        glove = next(ob for ob in ctrl.children if ob.get("nedo_glove_side"))
        crop(glove, plane, sign)
    # Opacity comes from the real gaps between yarns, including the loops.
    source.data.materials[0] = yarn
    return source


def bake(folder, source):
    if bpy.ops.nedo_cloth.bake() != {"FINISHED"}:
        raise RuntimeError(f"Bake failed for {source.name}")
    result = bpy.context.active_object
    path = result.modifiers[0].filepath
    cache = Path(bpy.path.abspath(path)).resolve()
    if (result.get("nedo_source") != source or not path.startswith("//") or
            cache.parent.parent != folder / "NeDO_Cache" or not cache.is_file()):
        raise RuntimeError(f"Missing portable PC2 cache for {source.name}")
    if result["nedo_cuts"] <= 0:
        raise RuntimeError(f"No fracture recorded for {source.name}")
    print("STITCHES", source.nedo_cloth.fabric, result["nedo_cuts"], result["nedo_mean_ms"], flush=True)
    (cache.parent / "worker.log").unlink(missing_ok=True)


def render_details(scene, folder):
    """Orthographic close-ups from the same cache, without changing the project."""
    camera = scene.camera
    for name, frame, x, z, width in (
        ("Loops", 1, -.277, .006, .073),
        ("Rupture", 18, -.202, .012, .145),
    ):
        target = folder / f"NeDO_{name}.png"
        if target.exists():
            raise FileExistsError(target)
        camera.location.x, camera.location.z = x, z
        camera.data.ortho_scale = width
        scene.frame_set(frame)
        scene.render.filepath = str(target)
        if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
            raise RuntimeError("Detail render cancelled")


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    args = options()
    folder = args.directory.resolve()
    project = folder / "NeDO_Stitches.blend"
    cover = project.with_suffix(".png")
    if project.exists() or (folder / "NeDO_Cache").exists() or (args.render and cover.exists()):
        raise FileExistsError("Use a fresh sample directory")
    folder.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    try:
        context = bpy.context
        context.preferences.filepaths.save_version = 0
        context.preferences.view.use_translate_new_dataname = False
        scene = context.scene
        plane = setup(scene)
        bpy.ops.wm.save_as_mainfile(filepath=str(project))
        for side in (-1, 1):
            bake(folder, add_sample(scene, plane, side))
        scene.cursor.location = (0, 0, 0)
        scene.frame_set(21)
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.region_3d.view_perspective = "CAMERA"
                view.region_3d.view_camera_zoom = 9
                view.overlay.show_overlays = False
                view.shading.type = "SOLID"
                view.shading.color_type = "MATERIAL"
                view.shading.show_cavity = True
        bpy.ops.wm.save_as_mainfile(filepath=str(project), compress=True)
        if args.render:
            scene.render.filepath = str(cover)
            if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
                raise RuntimeError("Cover render cancelled")
            render_details(scene, folder)
    finally:
        nedo_cloth.unregister()


if __name__ == "__main__":
    main()
