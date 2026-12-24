# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake hand-driven stocking runs to native, fixed-size shape key sequences."""

import bpy
import numpy as np

from . import arch


def _history(context, obj, width):
    scene = context.scene
    context.view_layer.update()
    a, b = obj.nedo_cloth.arch_pull_a, obj.nedo_cloth.arch_pull_b
    if (
        not a
        or not b
        or a == b
        or any(p.name not in context.view_layer.objects for p in (a, b))
    ):
        raise ValueError("请选择当前视图层中两个不同的抓点物体，给它们设置拉开动作")
    if scene.frame_end <= scene.frame_start:
        raise ValueError("请在场景中设置拉开动作的起止帧")
    original = scene.frame_current, scene.frame_subframe
    distance = []
    try:
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            graph = context.evaluated_depsgraph_get()
            left, right = (
                p.evaluated_get(graph).matrix_world.translation for p in (a, b)
            )
            distance.append((left - right).length)
    finally:
        scene.frame_set(original[0], subframe=original[1])
    extension = np.clip((np.array(distance) - distance[0]) / width, 0, 1)
    return arch.run_history(extension, np.ones_like(extension))


def _base(mesh):
    keys = mesh.shape_keys
    if keys and (
        keys.get("flexora_steps") != len(keys.key_blocks) - 1
        or keys.use_relative
        or any(
            k.name != f"Flexora {i:02}" for i, k in enumerate(keys.key_blocks[1:], 1)
        )
    ):
        raise ValueError("已有其他形态键，请先从源网格生成新的破口副本")
    points = keys.key_blocks[0].data if keys else mesh.vertices
    xyz = np.empty((len(points), 3), dtype="f")
    points.foreach_get("co", xyz.ravel())
    return xyz


def _field(obj, cloth, threads):
    """Collapse both lips to a common centreline, including depth on curved cloth."""
    anchor = np.asarray(obj["flexora_anchor"])
    normal = np.asarray(obj["flexora_normal"])
    axis = np.asarray(obj["flexora_along"])
    basis = np.array([np.cross(axis, normal), -axis, normal])
    width = obj["flexora_width"]
    length = obj["flexora_length"]
    offset = obj["flexora_offset"]
    local = (cloth - anchor) @ basis.T / width
    x, y, _ = local.T
    contours = np.empty(len(cloth), np.int32)
    obj.data.attributes["flexora_contour"].data.foreach_get("value", contours)
    patch = np.empty(len(cloth), "f")
    obj.data.attributes["flexora_tear_patch"].data.foreach_get("value", patch)
    # Follow the drift of the centreline even near the tips of long runs.
    outline = arch.pattern(offset=offset, length=length)[0][1]
    first, second = np.split(outline, 2)
    centreline = 0.5 * (first + second[::-1])
    axis_x = np.interp(y, -centreline[:, 1], centreline[:, 0])
    sides = []
    for side in (-1, 1):
        sel = (contours == 2) & (side * (x - axis_x) > 0)
        rows = local[sel]
        if len(rows) < 2:
            raise ValueError("找不到完整的梯纹边缘，请重新生成拱形破口")
        sides.append(rows[np.argsort(rows[:, 1])])

    def centre(depth):
        a, b = (
            np.stack(
                [np.interp(depth, rows[:, 1], rows[:, j]) for j in range(3)], axis=-1
            )
            for rows in sides
        )
        mid = (a + b) * 0.5
        mid[..., 1] = depth
        return mid, np.maximum(0.003, (b[..., 0] - a[..., 0]) * 0.5)

    middle, half = centre(y)
    margin = abs(x - middle[:, 0]) - half
    weight = (
        (1 - arch.ease(margin, 0, 0.16))
        * arch.ease(y, 0.118, 0.175)
        * (1 - arch.ease(y, 0.119 + length, 0.205 + length))
    )
    weight *= (patch > 0) & (contours == 0)
    weight[contours == 2] = 1
    delta = (middle - local) @ basis * (weight * width)[:, None]
    yield delta.astype("f"), np.clip((y - 0.119) / length, 0, 1)

    # Tubes have 13 rings of 6 vertices. The arch and the isolated slipped
    # columns stay stationary. Only the central ladder loses its cross-section.
    plies = threads["flexora_plies"]
    xyz = _base(threads.data)
    tubes = xyz.reshape(-1, 13, 6, 3)
    subset = slice(9 * plies + 25, -16)
    points = tubes[subset]
    depth = ((points.mean(axis=2) - anchor) @ -axis) / width
    # Courses retract together. Longitudinal edges retain their varying depth.
    depth[24:] = depth[24:].mean(axis=1, keepdims=True)
    mid, _ = centre(depth)
    target = anchor + width * (mid @ basis)
    delta = np.zeros_like(tubes)
    front = np.zeros(tubes.shape[:-1], "f")
    delta[subset] = target[:, :, None, :] - points
    front[subset] = np.clip((depth[:, :, None] - 0.119) / length, 0, 1)
    yield delta.reshape(-1, 3), front.ravel()


def _animate(obj, base, field, history, first, steps):
    delta, depth = field
    obj.data.vertices.foreach_set("co", base.ravel())
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    keys = obj.data.shape_keys
    # Reuse the copied shape blocks. Clearing them can leave stale key data
    # on 4.x. Unlink the old action before writing any new samples.
    keys.animation_data_clear()
    keys.use_relative = False
    keys["flexora_steps"] = steps
    for i in range(steps + 1):
        k = (
            keys.key_blocks[i]
            if i < len(keys.key_blocks)
            else obj.shape_key_add(name=f"Flexora {i:02}", from_mix=False)
        )
        k.interpolation = "KEY_LINEAR"
        if i:
            closed = 1 - arch.ease((1 - i / steps) * 1.16 - depth, 0, 0.16)
            k.data.foreach_set(
                "co", np.asarray(base + delta * closed[:, None], "f").ravel()
            )
    end = keys.key_blocks[-1].frame
    for index, value in enumerate(history):
        keys.eval_time = float((1 - value) * end)
        keys.keyframe_insert("eval_time", frame=first + index)


def _discard(mesh):
    if mesh.users:
        return
    keys = mesh.shape_keys
    if keys:
        # Blender 4.x can leave orphan keys with an invalid "from" pointer
        # if the old mesh is removed before its key datablock.
        action = keys.animation_data and keys.animation_data.action
        bpy.data.batch_remove(ids=[keys, mesh])
        if action and not action.users:
            bpy.data.actions.remove(action)
    else:
        bpy.data.meshes.remove(mesh)


def bake(context, obj):
    threads = [
        c
        for c in obj.children
        if c.type == "MESH" and c.get("nedo_rungs") and c.get("flexora_plies")
    ]
    if len(threads) != 1 or not obj.get("flexora_width"):
        raise ValueError("需要带完整横丝的拱形破口，请从源网格重新生成")
    parts = (obj, threads[0])
    bases = [_base(o.data) for o in parts]
    history = _history(context, obj, obj["flexora_width"])
    fields = tuple(_field(obj, bases[0], parts[1]))
    # Stage both meshes independently. A failed second build must leave the
    # previous motion and the original finger modifiers usable.
    steps = min(32, max(8, 192_000_000 // sum(b.nbytes for b in bases)))
    originals = [part.data for part in parts]
    candidates = []
    scene = context.scene
    try:
        for part, base, field in zip(parts, bases, fields):
            candidate = part.data.copy()
            candidates.append(candidate)
            part.data = candidate
            _animate(part, base, field, history, scene.frame_start, steps)
        scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
    except Exception:
        for part, old in zip(parts, originals):
            part.data = old
        for mesh in candidates:
            _discard(mesh)
        raise
    for mesh in originals:
        _discard(mesh)
    return float(history[-1])


class NEDO_OT_animate_run(bpy.types.Operator):
    bl_idname = "nedo_cloth.animate_run"
    bl_label = "按拉距展开梯纹"
    bl_description = (
        "按场景起止帧采样两个抓点，拉开约一个破口宽度并保持几帧可逐行放开梯纹"
    )
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        from . import operators

        obj = context.active_object
        return bool(
            obj
            and obj.mode == "OBJECT"
            and obj.get("flexora_arch")
            and operators.active_job is None
        )

    def execute(self, context):
        try:
            released = bake(context, context.active_object)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if not released:
            self.report(
                {"WARNING"}, "抓点间距增加不足，梯纹保持闭合。增大拉距后再次点击"
            )
        else:
            self.report(
                {"INFO"}, f"梯纹已展开 {released:.0%}，修改抓点动作后可重新生成"
            )
        return {"FINISHED"}


CLASSES = (NEDO_OT_animate_run,)
