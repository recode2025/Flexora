# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake a hidden simulation proxy. Use render.py on the original scene for the shot.

Run in background Blender 5.2 with a local copy of this repository.
Pass a new output directory after --. The input project is never saved over.
"""

from pathlib import Path
import json
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import nedo_cloth  # noqa: E402


def extract():
    """Freeze the evaluated surface before clearing the source scene."""
    source = bpy.data.objects["body_base"]
    bpy.context.scene.frame_set(996)
    if source.data.materials[0].name != "StockingWhite":
        raise ValueError("Expected the StockingWhite material on body_base.")
    obj = source.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(obj)
    mesh.transform(obj.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if not 0.075 <= v.co.z <= 0.329], context="VERTS"
    )
    bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS"
    )
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    points = np.array([v.co[:] for v in mesh.vertices])
    normals = np.array([v.normal[:] for v in mesh.vertices])
    faces = [tuple(p.vertices) for p in mesh.polygons]
    uv = [tuple(d.uv) for d in mesh.uv_layers.active.data]
    colors = {
        a.name: [tuple(d.color) for d in a.data]
        for a in mesh.color_attributes
        if a.domain == "POINT"
    }
    print("SOURCE", len(points), len(faces), list(colors), len(uv), flush=True)
    return points, normals, faces, uv, colors


def shape(name, vertices, faces, color):
    me = bpy.data.meshes.new(name)
    me.from_pydata(vertices.tolist(), [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    me.update()
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def run(folder):
    points, normals, faces, uv, colors = extract()
    folder.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    c = bpy.context
    c.preferences.filepaths.save_version = 0
    scene = c.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 48, 24
    scene.frame_set(1)
    bake = scene.nedo_bake
    bake.scene_range, bake.quality = True, "FINE"
    bake.gravity, bake.damping, bake.clearance_mm = 1.8, 18.0, 1.2
    # This collider never enters the visible scene.
    mould = shape("MIZI.Form", points, faces, (0.18, 0.18, 0.18))
    xyz = points + normals * 0.0024
    cloth = shape("MIZI.White", xyz, faces, (0.84, 0.82, 0.77))
    cloth.data.uv_layers.new(name="UVMap").data.foreach_set(
        "uv", np.array(uv, "f").ravel()
    )
    for name, values in colors.items():
        layer = cloth.data.color_attributes.new(name, "FLOAT_COLOR", "POINT")
        layer.data.foreach_set("color", np.array(values, "f").ravel())
    cloth.select_set(True)
    c.view_layer.objects.active = cloth
    o = cloth.nedo_cloth
    o.fabric = "STOCKING"
    o.stitch, o.tearing, o.grip, o.finger_collision = False, True, True, False
    o.refine, o.tear_ratio, o.limit = 0, 1.94, 3
    o.grain, o.ladders, o.ladder_span, o.radius_mm = (
        "Z",
        1.0,
        28,
        0.145,
    )
    o.run_opening, o.rung_fibers = 0.52, 4
    o.collider = mould
    x, y, z = xyz.T
    x = 0.095 - x - 0.09 * (z - 0.224)
    front = (y > 0.233 - 0.11 * (z - 0.224)).astype(float)

    def group(label, weights):
        g = cloth.vertex_groups.new(name=label)
        for i in np.flatnonzero(weights > 0.001):
            g.add([int(i)], float(weights[i]), "REPLACE")
        print(
            "GROUP",
            label,
            np.sum(weights > 0.001),
            np.round(xyz[weights > 0.001].mean(0), 5),
            flush=True,
        )
        return label

    o.pin_group = group("Cuffs", (z < 0.095) | (z > 0.311))
    weak = np.exp(-(((x + 0.00095) / 0.0016) ** 2 + ((z - 0.224) / 0.032) ** 2)) * front
    o.weak_group = group("Run", np.where(weak > 0.04, weak * 1.0, 0.0))
    for side, prop in ((-1, "grip_left_group"), (1, "grip_right_group")):
        d = np.hypot((x - side * 0.016) / 0.007, (z - 0.224) / 0.009)
        setattr(
            o,
            prop,
            group(
                "Pull.L" if side < 0 else "Pull.R", np.clip(2 * (1 - d), 0, 1) * front
            ),
        )
    scene.frame_set(1)
    if bpy.ops.nedo_cloth.grip_controllers() != {"FINISHED"}:
        raise RuntimeError("Controller creation failed.")
    o.grip_start, o.grip_close, o.grip_release, o.grip_end = 2, 9, 31, 36
    o.grip_strength, o.grip_friction = 1.25, 1.68
    o.friction = 1.1
    o.anisotropy = 0.96
    o.propagation = 0.80

    def ease(f, start, end):
        t = max(0.0, min(1.0, (f - start) / (end - start)))
        return t * t * (3 - 2 * t)

    for side, hand in ((-1, o.grip_left), (1, o.grip_right)):
        base = hand.location.copy()
        hand.animation_data_clear()
        for frame in range(1, 49):
            squeeze = ease(frame, 3, 9)
            raise_pad = ease(frame, 7, 16)
            spread = ease(frame, 15 + 0.5 * side, 26 + side)
            finish = ease(frame, 25, 31)
            release = ease(frame, 31, 36)
            back = ease(frame, 36, 45)
            hand.location = base.copy()
            hand.location.x -= side * (
                -0.001 * squeeze
                + 0.0015 * raise_pad
                + (0.020 - side * 0.0025) * spread
                + 0.002 * finish
                + 0.042 * back
            )
            hand.location.y += (
                0.0015 * squeeze
                + 0.011 * raise_pad
                + (0.004 - side * 0.001) * spread
                - 0.002 * finish
                + 0.019 * back
            )
            hand.location.z += 0.001 * raise_pad + side * (
                0.004 * spread + 0.002 * finish - 0.006 * back
            )
            hand.scale = (
                1 - 0.09 * (squeeze - release),
                1,
                1 - 0.43 * (squeeze - release),
            )
            hand.rotation_euler = (0, 0.05 * spread, 0)
            for prop in ("location", "rotation_euler", "scale"):
                hand.keyframe_insert(prop, frame=frame)
    scene.frame_set(1)
    file = folder / "MIZI-Take.blend"
    if file.exists():
        raise FileExistsError(file)
    bpy.ops.wm.save_as_mainfile(filepath=str(file))
    if bpy.ops.nedo_cloth.bake() != {"FINISHED"}:
        raise RuntimeError("Flexora bake failed. Check the registered runtime.")
    result = c.active_object
    report = json.loads(
        (
            Path(bpy.path.abspath(result.modifiers[0].filepath)).parent / "result.json"
        ).read_text(encoding="utf8")
    )
    print(
        "RESULT",
        report["cuts"],
        report["mean_ms"],
        report.get("grip"),
        [(e["frame"], e["cuts"]) for e in report["events"] if e["cuts"]],
        flush=True,
    )
    print(
        "APPEARANCE",
        list(result.data.color_attributes.keys()),
        list(result.data.uv_layers.keys()),
    )
    scene.frame_set(28)
    bpy.ops.wm.save_as_mainfile(filepath=str(file), compress=True)
    nedo_cloth.unregister()


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Run this script in background mode on a saved input file.")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) != 1:
        raise ValueError("Expected: -- NEW_FOLDER")
    run(Path(args[0]).resolve())
