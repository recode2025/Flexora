# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-solve the saved 1.8 MIZI insert after editing Pull target in Blender.

Open this file in Blender's Text Editor and run it. Only the generated upper
lip, yarn shape keys and solved rod contact are updated. Save a copy yourself.
"""

from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

# In a text block Blender supplies a virtual .blend/text name for __file__.
# Use the open external file path and restore module search paths on exit.
editor = getattr(bpy.context.space_data, "text", None)
path = bpy.path.abspath(editor.filepath) if editor and editor.filepath else __file__
folder = Path(path).resolve().parent
if not (folder / "needle.py").is_file():
    raise RuntimeError("Open examples/mizi/retake.py from the Flexora source folder")
sys.path[:0] = [str(folder), str(folder.parents[1])]
try:
    from fit import polar, ease
    from needle import pull, FRAMES, slide, fringe
finally:
    del sys.path[:2]


def base(obj):
    blocks = obj.data.shape_keys.key_blocks
    if len(blocks) != len(FRAMES):
        raise ValueError("Expected 48 absolute shape keys on the 1.8 insert")
    xyz = np.empty((len(blocks[0].data), 3), "f")
    blocks[0].data.foreach_get("co", xyz.ravel())
    return blocks, xyz.astype(float)


def solve(scene):
    panel = scene.objects["Flexora · Lifted knit"]
    yarn = scene.objects["Flexora · Rim threads"]
    tip = scene.objects["Flexora · Rod contact"]
    goal = scene.objects["Flexora · Pull target"]
    cloth_keys, cloth = base(panel)
    thread_keys, tubes = base(yarn)
    n = 121
    length = 11 * n * 6
    slots, rem = divmod(len(tubes) - length, 17 * 5)
    if slots < 0 or rem or len(cloth) != 94 * 257:
        raise ValueError("This script needs the original MIZI 1.8 patch topology")
    tubes = tubes[:length]
    a, _, lip = polar(tubes[: n * 6].reshape(n, 6, 3).mean(axis=1))
    angles, r, levels = polar(cloth.reshape(94, 257, 3))
    surface = angles[0], levels, r
    ac, z = (a[0] + a[-1]) * 0.5, (lip[0] + lip[-1]) * 0.5
    up = np.array([0.0, 0.0, 1.0])
    normal = np.array([-np.sin(ac - 0.17), np.cos(ac - 0.17), 0.0])
    tangent = np.cross(up, normal)
    forward = 0.74 * tangent - 0.68 * up + 0.14 * normal
    forward /= np.linalg.norm(forward)
    scene.frame_set(996)
    body = scene.objects["body_base"].evaluated_get(
        bpy.context.evaluated_depsgraph_get()
    )
    me = body.data
    me.calc_loop_triangles()
    bvh = BVHTree.FromPolygons(
        [body.matrix_world @ v.co for v in me.vertices],
        [tri.vertices[:] for tri in me.loop_triangles],
        all_triangles=True,
    )

    def world(positions):
        values = []
        for display, (x, y, lift) in zip(FRAMES, positions):
            t = ac + x / 0.037
            p = bvh.ray_cast(
                (0.095, 0.228, z + y), (-np.sin(t), np.cos(t), 0.0), 0.095
            )[0]
            if p is None:
                raise ValueError("Target moved outside the fitted knit")
            away = 0.110 * (1 - ease(display, 49, 57) + ease(display, 87, 95))
            values.append(np.asarray(p) + normal * lift + forward * away)
        return np.asarray(values)

    samples = []
    for f in FRAMES:
        scene.frame_set(948 + int(f))
        samples.append(tuple(goal.matrix_world.translation))
    reference, _ = pull()
    change = (np.asarray(samples) - world(reference)) @ np.stack(
        (tangent, up, normal)
    ).T
    change[np.abs(change) < 1e-7] = 0
    targets, result = pull(change)
    # Offset the user's world-space gesture by just the compliant reaction.
    positions = np.asarray(samples) + world(result.tip) - world(targets)
    fabric = list(slide(cloth, result, a, lip, surface))
    threads = []
    for i, path in enumerate(slide(tubes, result, a, lip, surface)):
        free = fringe(path, n, result, i, slots)
        threads.append(np.vstack([path, free.reshape(-1, 3)]))
    if not all(np.isfinite(x).all() for x in (fabric, threads, positions)):
        raise ValueError("Invalid contact samples")
    for i, f in enumerate(FRAMES):
        for keys, sequence in ((cloth_keys, fabric), (thread_keys, threads)):
            keys[i].data.foreach_set("co", np.asarray(sequence[i], dtype="f").ravel())
        tip.location = positions[i]
        tip["broken"] = int(result.broken[i].sum())
        tip["force_N"] = float(np.linalg.norm(result.force[i]))
        for key in ("location", '["broken"]', '["force_N"]'):
            tip.keyframe_insert(data_path=key, frame=948 + int(f))
    panel.data.update()
    yarn.data.update()
    print("Re-solved MIZI", int(result.broken[-1].sum()), "dropped stitches")


if __name__ == "__main__":
    scene = bpy.context.scene
    frame, subframe = scene.frame_current, scene.frame_subframe
    try:
        solve(scene)
    finally:
        scene.frame_set(frame, subframe=subframe)
