"""Real moving contact test. A pair of seamless sleeves on expanding moulds.

Run through Blender as described in README_zh.md. Uses the ordinary add-on
UI operators and produces a portable scene with native PC2 playback.
"""
# ruff: noqa: E402 -- Blender CLI does not add the source tree to sys.path.
from pathlib import Path
import json
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import nedo_cloth
from nedo_cloth.capture import uv_storage
from make_demo import build_object, material, textile, label, sheet


def cylinder(group, name, x, radius, height, nx, ny, tint, closed=False):
    j, i = np.indices((ny+1, nx))
    u, v = i.ravel()/nx, j.ravel()/ny
    theta = 2*np.pi*(u-.5)
    z = (v-.5)*height
    xyz = np.column_stack((radius*np.sin(theta), -radius*np.cos(theta), z)).astype(np.float32)
    quads, uv = [], []
    for row in range(ny):
        for col in range(nx):
            a = row*nx + col
            b = row*nx + (col+1) % nx
            quads.append((a, b, b+nx, a+nx))
            uv.extend([(col/nx, row/ny), ((col+1)/nx, row/ny),
                       ((col+1)/nx, (row+1)/ny), (col/nx, (row+1)/ny)])
    if closed:
        quads.extend([tuple(reversed(range(nx))), tuple(range(nx*ny, nx*ny+nx))])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(xyz.tolist(), [], quads)
    mesh.update()
    obj = build_object(name, mesh, group, tint)
    obj.location.x = x
    mesh.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
    if closed:
        for cap in mesh.polygons[-2:]:
            cap.use_smooth = False
    if not closed:
        layer = mesh.uv_layers.new(name="Cylindrical")
        storage, field = uv_storage(layer)
        storage.foreach_set(field, np.asarray(uv, np.float32).ravel())
        pins = obj.vertex_groups.new(name="Cuffs")
        pins.add(np.flatnonzero((v == 0) | (v == 1)).tolist(), 1., "REPLACE")
        obj.nedo_cloth.pin_group = pins.name
        weak = obj.vertex_groups.new(name="Snag")
        weight = np.exp(-((theta/.32)**2 + (z/.05)**2))
        for k in np.flatnonzero(weight > .03):
            weak.add([int(k)], float(weight[k]), "REPLACE")
        obj.nedo_cloth.weak_group = weak.name
    return obj, xyz


def form(group, x, amount, tint):
    obj, co = cylinder(group, "Expanding mould", x, .061, .37, 56, 48, tint, closed=True)
    obj.shape_key_add(name="Basis")
    shape = obj.shape_key_add(name="Pressure", from_mix=False)
    offset = np.maximum(0, 1 - (co[:, 2] / .151)**2)**2
    co[:, :2] *= (1. + offset[:, None]*amount/.061)
    shape.data.foreach_set("co", co.ravel())
    for frame, value in ((1, 0.), (38, 1.)):
        shape.value = value
        shape.keyframe_insert(data_path="value", frame=frame)
    return obj


def sleeve(ctx, fabric, x, amount, tint, mould):
    scene = ctx.scene
    net = fabric == "FISHNET"
    group = scene.collection
    driver = form(group, x, amount, mould)
    obj, _ = cylinder(group, "Diamond" if net else "Knit", x, .065, .316,
                      24 if net else 40, 20 if net else 32, tint)
    o = obj.nedo_cloth
    o.fabric = fabric
    o.collider = driver
    if net:
        o.net_source = "DIAMOND"
        o.radius_mm = .67
    else:
        o.refine = 1
        o.radius_mm = .28
        o.ladder_span = 8.
    for item in list(ctx.selected_objects):
        item.select_set(False)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    scene.frame_set(1)
    assert bpy.ops.nedo_cloth.bake() == {"FINISHED"}
    result = ctx.active_object
    pc = Path(bpy.path.abspath(result.modifiers[0].filepath))
    report = json.loads((pc.parent / "result.json").read_text(encoding="utf-8"))
    (pc.parent / "worker.log").unlink(missing_ok=True)
    pos = np.fromfile(pc, dtype="<f4", offset=32).reshape(48, -1, 3)
    assert np.isfinite(pos).all()
    # Compare against the smooth analytic profile. This deliberately includes
    # faceting error, so the value is an estimate, not exact contact distance.
    radial = np.hypot(pos[-1, :, 0] - x, pos[-1, :, 1])
    analytic = .061 + np.maximum(0, 1-(pos[-1, :, 2]/.151)**2)**2 * amount
    print("SLEEVE", fabric, "cuts", report["cuts"], "rungs", report["ladder_count"],
          "peak", round(report["peak_strain"], 4), "time", round(report["mean_ms"], 1),
          "min / mean gap mm", round(float((radial-analytic).min())*1000, 2),
          round(float((radial-analytic).mean())*1000, 2),
          "max radius", round(float(radial.max()), 4),
          "first", next((e["frame"] for e in report["events"]), None), flush=True)
    return result


def stage(scene):
    group = bpy.data.collections.new("Studio")
    scene.collection.children.link(group)
    paper = material("Slate", (.034, .05, .072))
    ink = material("Ivory type", (.85, .84, .8))
    sh = ink.node_tree.nodes.get("Principled BSDF")
    emission = sh.inputs.get("Emission Color") or sh.inputs.get("Emission")
    if emission:
        emission.default_value = (.56, .58, .56, 1)
    sheet(group, "Backdrop", paper, 0, .2, 0, 2., 2.)
    label(group, ink, "01    /    KNIT RUN", -.145, -.225, .017, 1.2, "CENTER")
    label(group, ink, "02    /    DIAMOND MESH", .145, -.225, .017, 1.2, "CENTER")
    world = scene.world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .45
    for location, strength, color in (
            ((-.29, -.4, .32), 8., (1., .93, .83)),
            ((.42, -.3, -.03), 3.5, (.87, .91, 1.)),
            ((0., .08, .3), 2., (.86, .94, 1.))):
        lamp = bpy.data.lights.new("Softbox", "AREA")
        lamp.size = .38
        lamp.energy = strength
        lamp.color = color
        o = build_object("Softbox", lamp, group)
        o.location = location
        o.rotation_euler = (-o.location).to_track_quat("-Z", "Y").to_euler()
    camera = bpy.data.cameras.new("Sleeve study")
    camera.type = "ORTHO"
    camera.ortho_scale = .647
    scene.camera = cam = build_object("Camera", camera, group)
    cam.location = (0, -1.34, .215)
    cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 28
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.25
    scene.render.resolution_x = 1344
    scene.render.resolution_y = 1120
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "//Sleeve_"


def main():
    assert bpy.app.background
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    c = bpy.context
    c.preferences.filepaths.save_version = 0
    folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "NeDO_Sleeves.blend"
    if output.exists():
        raise FileExistsError(output)
    scene = c.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 48, 24
    scene.nedo_bake.quality = "BALANCED"
    scene.nedo_bake.damping = 2.4
    scene.nedo_bake.gravity = .9
    scene.nedo_bake.clearance_mm = 1.6
    bpy.ops.wm.save_as_mainfile(filepath=str(output))
    stage(scene)
    mould = material("Glazed ceramic", (.74, .76, .78), .32)
    sleeve(c, "STOCKING", -.145, .029, textile("Red knit", (.48, .048, .035), True), mould)
    sleeve(c, "FISHNET", .145, .046, material("Lacing", (.017, .032, .067), .49), mould)
    scene.frame_set(28)
    for area in c.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.region_3d.view_perspective = "CAMERA"
            space.region_3d.view_camera_zoom = 7.
            space.overlay.show_overlays = False
            space.shading.type = "SOLID"
            space.shading.color_type = "MATERIAL"
            space.shading.show_cavity = True
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)
    if "--render" in sys.argv:
        scene.render.filepath = str(folder / "NeDO_Sleeves.png")
        bpy.ops.render.render(write_still=True)
    nedo_cloth.unregister()


if __name__ == "__main__":
    main()
