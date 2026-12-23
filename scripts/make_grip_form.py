"""Reproduce a two-hand tear on fitted tubular garments using the public API."""
# ruff: noqa: E402
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_grip import crop, rig, sheer
from make_sleeves import cylinder, material, nedo_cloth
from nedo_cloth.grip_hands import build_hand


def shaped(group, x, radius, rows, cols, mat, solid):
    obj, xyz = cylinder(group, "Ceramic last" if solid else "Hosiery", x, radius,
                        .428 if solid else .40, cols, rows, mat, closed=solid)
    # A rounded calf taper. Both surfaces have exactly the same profile.
    z = xyz[:, 2]
    profile = .86 + .13 * np.cos((z - .045) * 10.) + .18 * z
    xyz[:, :2] *= profile[:, None]
    obj.data.vertices.foreach_set("co", xyz.ravel())
    obj.data.update()
    return obj, xyz


def pull(context, sign, plane):
    scene = context.scene
    net = sign > 0
    center = sign * .277
    mould, _ = shaped(scene.collection, center, .068, 60, 72,
                      material("Ceramic", (.64, .572, .479), .42), True)
    garment, p = shaped(scene.collection, center, .072, 34 if net else 52, 40 if net else 64,
                        material("Lagoon", (.005, .047, .067), .54) if net else sheer(), False)
    for obj in list(context.selected_objects):
        obj.select_set(False)
    garment.select_set(True)
    context.view_layer.objects.active = garment
    o = garment.nedo_cloth
    garment.name = "Fishnet on form" if net else "Knit on form"
    o.fabric = "FISHNET" if net else "STOCKING"
    o.collider, o.grip = mould, True
    o.radius_mm = .70 if net else .32
    o.limit = 4 if net else 10
    if net:
        o.net_source, o.knot_shear = "DIAMOND", .025
    else:
        o.refine, o.ladder_span, o.ladders = 1, 9., .94
    for side, prop in ((-1, "grip_left_group"), (1, "grip_right_group")):
        group = garment.vertex_groups.new(name="Grip.L" if side < 0 else "Grip.R")
        sep = np.hypot((p[:, 0] - .034 * side) / .014, p[:, 2] / .018)
        for idx in np.flatnonzero((sep < 1) & (p[:, 1] < 0)):
            group.add([int(idx)], min(1., 2.5 * (1-float(sep[idx]))), "REPLACE")
        setattr(o, prop, group.name)
    scene.frame_set(1)
    assert bpy.ops.nedo_cloth.grip_controllers() == {"FINISHED"}
    for side, ctrl in ((-1, o.grip_left), (1, o.grip_right)):
        # Keep the example pulse but shorten the lateral throw for this
        # narrower strip. The outward lift keeps it clear of the mould.
        base = ctrl.location.copy()
        channels = []
        for f in range(1, 49):
            scene.frame_set(f)
            delta = ctrl.location - base
            delta.x *= .72
            channels.append(base + delta)
        for f, point in enumerate(channels, 1):
            ctrl.location = point
            ctrl.keyframe_insert(data_path="location", frame=f)
        hand = build_hand(scene.collection, side, ctrl, (1, 7, 27, 31))
        crop(hand, plane, sign)
        scene.frame_set(1)
    assert bpy.ops.nedo_cloth.bake() == {"FINISHED"}
    result = context.active_object
    clip = Path(bpy.path.abspath(result.modifiers[0].filepath))
    (clip.parent / "worker.log").unlink(missing_ok=True)
    report = json.loads((clip.parent / "result.json").read_text(encoding="utf-8"))
    assert report["cuts"] and report["grip"] and result.modifiers[0].filepath.startswith("//")
    print("FORM", o.fabric, report["cuts"], report["events"][0]["frame"], report["grip"], flush=True)


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    c = bpy.context
    scene = c.scene
    scene.render.fps, scene.frame_start, scene.frame_end = 24, 1, 48
    s = scene.nedo_bake
    s.gravity, s.damping, s.clearance_mm = 2.4, 3., 1.6
    s.scene_range = True
    c.preferences.filepaths.save_version = 0
    folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    project = folder / "NeDO_Fitted.blend"
    if project.exists() or (folder / "NeDO_Cache").exists():
        raise FileExistsError("Use a fresh sample directory")
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    plane = rig(scene)
    for obj in list(scene.objects):
        if obj.name.split(".")[0] in {"Rail", "Selvedge", "Rivet"}:
            bpy.data.objects.remove(obj, do_unlink=True)
        elif obj.type == "FONT" or obj.name.startswith("Rule"):
            obj.location.y = -.16
            obj.visible_shadow = False
    for side in (-1, 1):
        pull(c, side, plane)
    scene.frame_set(21)
    for area in c.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.region_3d.view_perspective = "CAMERA"
            view.region_3d.view_camera_zoom = 9
            view.overlay.show_overlays = False
            view.shading.color_type = "MATERIAL"
    bpy.ops.wm.save_as_mainfile(filepath=str(project), compress=True)
    if "--render" in sys.argv:
        scene.render.filepath = str(folder / "NeDO_Fitted.png")
        bpy.ops.render.render(write_still=True)
    nedo_cloth.unregister()


if __name__ == "__main__":
    main()
