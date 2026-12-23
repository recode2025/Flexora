# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the calf section of a user-supplied WhiteStocking_MIZI scene.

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


def run(folder, tearing=True, threads=True):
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
    bake.scene_range, bake.quality = True, "BALANCED"
    bake.gravity, bake.damping, bake.clearance_mm = 2.4, 3.0, 1.2
    mould = shape("MIZI.Form", points, faces, (0.024, 0.145, 0.145))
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
    o.stitch, o.tearing, o.grip, o.finger_collision = False, tearing, True, False
    o.refine, o.tear_ratio, o.limit = 1, 1.68, 6
    o.grain, o.ladders, o.ladder_span, o.radius_mm = (
        "Z",
        0.95 if threads else 0.0,
        17,
        0.19,
    )
    o.collider = mould
    x, y, z = xyz.T
    x = x - 0.094 + 0.09 * (z - 0.224)
    front = (y < 0.224 - 0.21 * (z - 0.224)).astype(float)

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
    weak = np.exp(-((x / 0.009) ** 2 + ((z - 0.224) / 0.047) ** 2)) * front
    o.weak_group = group("Run", np.where(weak > 0.04, weak * 0.9, 0.0))
    for side, prop in ((-1, "grip_left_group"), (1, "grip_right_group")):
        d = np.hypot((x - side * 0.022) / 0.009, (z - 0.224) / 0.012)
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
    for side, hand in ((-1, o.grip_left), (1, o.grip_right)):
        base = hand.location.copy()
        keys = []
        for frame in range(1, 49):
            scene.frame_set(frame)
            delta = hand.location - base
            delta.x *= 0.61
            delta.y *= 0.73
            delta.z *= 0.75
            keys.append(base + delta)
        for frame, loc in enumerate(keys, 1):
            hand.location = loc
            hand.keyframe_insert(data_path="location", frame=frame)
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
    scene.frame_set(21)
    bpy.ops.wm.save_as_mainfile(filepath=str(file), compress=True)
    nedo_cloth.unregister()


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Run this script in background mode on a saved input file.")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if not args or set(args[1:]) - {"--intact", "--no-threads"}:
        raise ValueError("Expected: -- NEW_FOLDER [--intact | --no-threads]")
    run(Path(args[0]).resolve(), "--intact" not in args, "--no-threads" not in args)
