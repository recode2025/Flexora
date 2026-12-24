# SPDX-License-Identifier: GPL-3.0-or-later
"""Mesh, tube and shape-key helpers shared by both MIZI shots."""

import bpy
import numpy as np


def mesh(collection, name, points, faces, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(points.tolist(), [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(faces))
    me.update()
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    return obj


def animate(obj, frames, first):
    obj.shape_key_add(name="Basis")
    keys = obj.data.shape_keys
    keys.use_relative = False
    for i, positions in enumerate(frames):
        key = keys.key_blocks[0] if not i else obj.shape_key_add(name=f"F{i + 1:02}")
        key.interpolation = "KEY_LINEAR"
        key.data.foreach_set("co", np.asarray(positions, dtype="f").ravel())
        keys.eval_time = key.frame
        keys.keyframe_insert("eval_time", frame=first + i)


def loft(rows, cols, flip=False, wrap=True):
    j, k = np.mgrid[: rows - 1, : cols - int(not wrap)]
    a = (j * cols + k).ravel()
    b = (j * cols + (k + 1) % cols).ravel()
    faces = np.stack([a, b, b + cols, a + cols], axis=1)
    return (faces[:, ::-1] if flip else faces).tolist()
