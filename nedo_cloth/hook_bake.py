# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the two-way fingertip solver on top of the fitted arch and its yarn."""

from contextlib import ExitStack

import bpy
import numpy as np

from . import playback, run_motion

from .i18n import tr


def _owner(context):
    obj = context.active_object
    if obj and obj.get("nedo_rungs"):
        obj = obj.parent
    if obj and obj.get("flexora_arch") and obj.mode == "OBJECT":
        return obj


class NEDO_OT_bake_hook(bpy.types.Operator):
    bl_idname = "nedo_cloth.bake_hook"
    bl_label = "Bake Rim Pull"
    bl_description = "Sample the target across the scene frame range and solve stitch forces, release and fingertip motion"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        from . import operators

        return operators.active_job is None and _owner(context) is not None

    def execute(self, context):
        try:
            obj = _owner(context)
            bake(context, obj)
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, tr("Rim pull baked. Released {count} stitches").format(count=obj['flexora_hook_breaks']))
        return {"FINISHED"}


class NEDO_OT_clear_hook(bpy.types.Operator):
    bl_idname = "nedo_cloth.clear_hook"
    bl_label = "Clear Rim Bake and Restore Preview"
    bl_description = "Clear baked stitch motion and restore the live preview while keeping the target animation and lower run"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = _owner(context)
        return obj is not None and "flexora_hook_breaks" in obj

    def execute(self, context):
        clear(context, _owner(context))
        return {"FINISHED"}


CLASSES = (NEDO_OT_bake_hook, NEDO_OT_clear_hook)


def _surface(xyz, width):
    # Least-squares tangent chart over just the connected front patch. Keep
    # existing vertex depths, add only the change due to tangential sliding.
    def terms(points):
        x, y = np.clip(points[..., :2] / width, -1.0, 1.0).T
        return np.column_stack((x * x, x * y, y * y, x, y, np.ones_like(x)))

    coeff = np.linalg.lstsq(terms(xyz), xyz[:, 2], rcond=None)[0]

    def depth(points):
        return terms(points) @ coeff

    return depth


def _motion(points, result):
    """Interpolate from the surviving stitch rows to the original chart.

    The mesh has a real open boundary. Advance each column's boundary to
    the first intact loop and compress the surviving rows monotonically.
    This avoids making degenerate triangles out of the broken courses.
    """
    rest = result.rest
    rows, cols = rest.shape[:2]
    pitch = rest[1, 0, 1] - rest[0, 0, 1]
    x, y = points[:, :2].T
    # A cubic B-spline across neighbouring wales rounds abrupt differences
    # between adjacent drop counts. Mirror the end weights at pinned corners.
    u = np.interp(x, rest[0, :, 0], np.arange(cols))
    left = np.minimum(u.astype(int), cols - 2)
    f = u - left
    weights = (
        np.stack(
            (
                (1 - f) ** 3,
                4 - 6 * f * f + 3 * f**3,
                4 - 6 * (1 - f) ** 2 + 3 * (1 - f) ** 3,
                f**3,
            ),
            axis=1,
        )
        / 6
    )
    indices = left[:, None] + np.arange(-1, 3)
    end = (indices < 0) | (indices >= cols)
    indices = np.where(end, np.clip(indices, 0, cols - 1) * 2 - indices, indices)
    weights[end] *= -1
    t = (y - np.interp(x, rest[0, :, 0], rest[0, :, 1])) / pitch
    t = np.clip(t, 0, rows - 1)[:, None]
    for positions, broken in zip(result.positions, result.broken):
        front = np.minimum(np.logical_and.accumulate(broken).sum(axis=0), rows - 2)
        rise = front[indices] * (1 - t / (rows - 1))
        v = t + rise
        lower = np.minimum(v.astype(int), rows - 2)
        w = (v - lower)[..., None]
        delta = positions - rest
        # Smooth the normal displacement of interior courses only. Never
        # mix the detached (zeroed) crowns into the surviving edge.
        eligible = ~broken & (np.arange(rows)[:, None] > front)
        for axis in (0, 1):
            z = delta[..., 2]
            lo, hi = np.roll(z, -1, axis), np.roll(z, 1, axis)
            mask = eligible & ~np.roll(broken, -1, axis) & ~np.roll(broken, 1, axis)
            z[1:-1, 1:-1] += ((lo + hi - 2 * z) * mask * 0.22)[1:-1, 1:-1]
        move = (1 - w) * delta[lower, indices] + w * delta[lower + 1, indices]
        move[..., 1] += rise * pitch
        yield np.einsum("ij,ijk->ik", weights, move)


def _untangle(mesh, index, points):
    # Very skinny CDT faces between old UV seams and the patch can invert
    # even under a monotone column mapping. Project only those affected
    # triangles back to a small positive signed area in the local chart.
    mesh.calc_loop_triangles()
    triangles = np.empty((len(mesh.loop_triangles), 3), np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
    triangles = index[triangles] - 1
    triangles = triangles[(triangles >= 0).all(axis=1)]

    def area(p):
        a, b, c = p[triangles].transpose(1, 0, 2)
        ab, ac = b - a, c - a
        return ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]

    minimum = area(points[:, :2]) * 0.10

    def correct(delta):
        p = points[:, :2] + delta[:, :2]
        for _ in range(10):
            miss = minimum - area(p)
            hit = (miss > 0) & (minimum > 0)
            if not hit.any():
                break
            ids = triangles[hit]
            verts = p[ids]
            opposite = verts[:, [1, 2, 0]] - verts[:, [2, 0, 1]]
            grad = opposite[..., [1, 0]] * np.array([1.0, -1.0])
            step = miss[hit] / np.maximum(1e-20, np.sum(grad * grad, axis=(1, 2)))
            np.add.at(p, ids, grad * (0.85 * step[:, None, None]))
        delta[:, :2] = p - points[:, :2]

    return correct


def _patch(part, chart, width, yarn=False):
    # Move all six vertices of a tube ring together to avoid flattening it.
    xyz = chart(run_motion._base(part.data))
    if yarn:
        xyz = xyz.reshape(-1, 6, 3).mean(axis=1)
    x, y = (xyz[:, :2] / width).T
    active = (abs(x) <= 0.501) & (y > 0.0) & (y < 1.6)
    if not yarn:
        layer = part.data.attributes.get("flexora_tear_patch")
        if not layer:
            raise ValueError(tr("Missing tear region. Create the arch tear again"))
        patch = np.empty(len(x), "f")
        layer.data.foreach_get("value", patch)
        active &= patch > 0
    # Index zero is the stationary sample for all untouched vertices.
    index = np.zeros(len(active), dtype=np.int32)
    index[active] = np.arange(1, 1 + active.sum())
    if yarn:
        index = np.repeat(index, 6)
    return xyz[active], index


def _targets(context, obj, target, chart, depth):
    scene = context.scene
    start = scene.frame_current, scene.frame_subframe
    points, engage = [], []
    try:
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            deps = context.evaluated_depsgraph_get()
            mesh = obj.evaluated_get(deps)
            inverse = mesh.matrix_world.inverted()
            engage.append(getattr(mesh.nedo_cloth, "hook_engage", 1.0))
            points.append(
                (inverse @ target.evaluated_get(deps).matrix_world.translation)[:]
            )
    finally:
        scene.frame_set(start[0], subframe=start[1])
    result = chart(np.asarray(points))
    result[:, 2] -= depth(result)
    return result, engage


def _action(data):
    return data.animation_data and data.animation_data.action


def _drop_action(action):
    if action and not action.users:
        bpy.data.actions.remove(action)


def _drop_cache(obj):
    if not obj or not obj.get("flexora_hook_cache"):
        return
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    run_motion._discard(mesh)


def _cache(context, points, motion, rollback):
    # Keep the absolute ladder keys on the garment intact. Store only the
    # moving upper-edge offsets on a hidden, unconnected point cloud.
    mesh = bpy.data.meshes.new(tr("Flexora · Stitch Displacement"))
    helper = bpy.data.objects.new(mesh.name, mesh)
    helper["flexora_hook_cache"] = True
    rollback.callback(_drop_cache, helper)
    context.scene.collection.objects.link(helper)
    helper.hide_render = helper.hide_viewport = True
    mesh.vertices.add(len(points) + 1)
    zero = np.zeros((len(points) + 1, 3), "f")
    mesh.vertices.foreach_set("co", zero.ravel())
    mesh.update()
    for i, delta in enumerate(motion):
        block = helper.shape_key_add(name=f"Loop {i}", from_mix=False)
        keys = mesh.shape_keys
        keys.use_relative = False
        block.interpolation = "KEY_LINEAR"
        zero[1:] = delta
        block.data.foreach_set("co", zero.ravel())
        keys.eval_time = block.frame
        keys.keyframe_insert("eval_time", frame=context.scene.frame_start + i)
    return helper


def _offset(context, part, points, index, motion, rollback):
    helper = _cache(context, points, motion, rollback)
    layer = part.data.attributes.new("flexora_loop_sample", "INT", "POINT")
    rollback.callback(part.data.attributes.remove, layer)
    layer.data.foreach_set("value", index)
    tree = bpy.data.node_groups.new(tr("Flexora · Rim Pull"), "GeometryNodeTree")
    rollback.callback(bpy.data.node_groups.remove, tree, do_unlink=True)
    tree["flexora_hook_sample"] = layer.name
    playback._socket(tree, "INPUT")
    playback._socket(tree, "OUTPUT")

    def node(kind, x, y):
        new = tree.nodes.new(kind)
        new.location = (x * 225, y * 200)
        return new

    source = node("NodeGroupInput", 0, 2)
    info = node("GeometryNodeObjectInfo", -1, 1)
    info.transform_space = "ORIGINAL"
    info.inputs["Object"].default_value = helper
    position = node("GeometryNodeInputPosition", -1, -1)
    attribute = node("GeometryNodeInputNamedAttribute", -1, -2)
    attribute.data_type = "INT"
    attribute.inputs["Name"].default_value = layer.name
    sample = node("GeometryNodeSampleIndex", 0, 1)
    sample.data_type = "FLOAT_VECTOR"
    sample.domain = "POINT"
    move = node("GeometryNodeSetPosition", 1, 2)
    result = node("NodeGroupOutput", 2, 2)
    link = tree.links.new
    enabled = playback._enabled
    link(info.outputs["Geometry"], sample.inputs["Geometry"])
    link(position.outputs["Position"], enabled(sample.inputs, "Value"))
    link(enabled(attribute.outputs, "Attribute"), sample.inputs["Index"])
    link(enabled(sample.outputs, "Value"), move.inputs["Offset"])
    link(source.outputs["Geometry"], move.inputs["Geometry"])
    link(move.outputs["Geometry"], result.inputs["Geometry"])
    modifier = part.modifiers.new(tree.name, "NODES")
    rollback.callback(part.modifiers.remove, modifier)
    modifier.node_group = tree
    return modifier


def _components(part):
    live, baked = None, None
    for modifier in part.modifiers:
        if modifier.type != "NODES" or not modifier.node_group:
            continue
        group = modifier.node_group
        if group.get("flexora_hook_sample"):
            baked = modifier
        elif any(
            node.type == "GROUP_INPUT" and (node.outputs.get("Lift Strength") or node.outputs.get("挑起强度"))
            for node in group.nodes
        ):
            live = modifier
    return live, baked


def _remove(part, baked):
    if baked is None:
        return
    tree = baked.node_group
    layer = part.data.attributes.get(tree["flexora_hook_sample"])
    helper = next(
        (
            n.inputs["Object"].default_value
            for n in tree.nodes
            if n.type == "OBJECT_INFO"
        ),
        None,
    )
    part.modifiers.remove(baked)
    if layer:
        part.data.attributes.remove(layer)
    if not tree.users:
        bpy.data.node_groups.remove(tree)
        _drop_cache(helper)


def _drop_tip(tip):
    action = _action(tip)
    bpy.data.objects.remove(tip, do_unlink=True)
    _drop_action(action)


def _tip(context, obj, positions, result, rollback):
    # Key a fresh action and swap it onto the existing output, so changing
    # the pull never unparents a hand model or invalidates its constraints.
    tip = bpy.data.objects.new(tr("Flexora · Fingertip Contact"), None)
    rollback.callback(_drop_tip, tip)
    tip.parent = obj
    tip.empty_display_type = "SPHERE"
    tip.empty_display_size = obj["flexora_width"] * 0.07
    tip.show_in_front = True
    tip["nedo_rungs"] = True
    tip["flexora_response"] = True
    context.scene.collection.objects.link(tip)
    for i, (position, force, broken) in enumerate(
        zip(positions, result.force, result.broken)
    ):
        tip.location = position
        tip["force_N"] = float(np.linalg.norm(force))
        tip["broken"] = int(broken.sum())
        for prop in ("location", '["force_N"]', '["broken"]'):
            tip.keyframe_insert(prop, frame=context.scene.frame_start + i)
    return tip


def _publish_tip(obj, candidate):
    target = obj.get("flexora_hook_tip") or obj.get("flexora_hook_spare")
    if target and target.get("flexora_response"):
        previous = _action(target)
        target["force_N"] = 0.0
        target["broken"] = 0
        anim = target.animation_data_create()
        anim.action = _action(candidate)
        if hasattr(anim, "action_slot") and candidate.animation_data.action_slot:
            anim.action_slot = candidate.animation_data.action_slot
        _drop_action(previous)
        _drop_tip(candidate)
        constraint = target.constraints.get("Flexora · Target Preview") or target.constraints.get("Flexora · 目标预览")
        if constraint:
            target.constraints.remove(constraint)
        obj["flexora_hook_tip"] = target
        if "flexora_hook_spare" in obj:
            del obj["flexora_hook_spare"]
    else:
        obj["flexora_hook_tip"] = candidate


def _parts(obj):
    return [obj] + [
        child
        for child in obj.children
        if child.type == "MESH" and child.get("flexora_plies")
    ]


def clear(context, obj):
    for part in _parts(obj):
        live, baked = _components(part)
        if live and baked:
            live.show_render = baked.node_group["flexora_render"]
            live.show_viewport = baked.node_group["flexora_viewport"]
        _remove(part, baked)
    tip = obj.get("flexora_hook_tip")
    for name in ("flexora_hook_tip", "flexora_hook_breaks", "flexora_hook_peak"):
        if name in obj:
            del obj[name]
    if tip and tip.get("flexora_response"):
        if tip.users > 1 or tip.children:
            # A hand may already depend on this object. Keep its references
            # valid in preview, then reuse the same control at the next bake.
            previous = _action(tip)
            tip.animation_data_clear()
            _drop_action(previous)
            tip["force_N"] = 0.0
            tip["broken"] = 0
            follow = tip.constraints.new("COPY_LOCATION")
            follow.name = tr("Flexora · Target Preview")
            follow.target = obj.get("flexora_finger")
            obj["flexora_hook_spare"] = tip
        else:
            _drop_tip(tip)
    context.view_layer.update()


def bake(context, obj):
    from .hook_physics import simulate

    finger = obj.get("flexora_finger")
    if not finger or finger.name not in context.view_layer.objects:
        raise ValueError(tr("No fingertip contact found. Create the tear again from the source mesh"))
    scene = context.scene
    if scene.frame_end <= scene.frame_start:
        raise ValueError(tr("Set the scene frame range and keyframe the fingertip target"))
    parts = _parts(obj)
    components = [_components(part) for part in parts]
    if len(parts) != 2 or any(not live for live, old in components):
        raise ValueError(tr("The tear, yarn and fingertip preview modifiers are required"))
    if any(part.data.users > 1 for part in parts):
        raise ValueError(tr("Make the fabric and thread meshes single-user before baking"))
    controls = obj.nedo_cloth
    anchor = np.asarray(obj["flexora_anchor"])
    normal = np.asarray(obj["flexora_normal"])
    axis = np.asarray(obj["flexora_along"])
    basis = np.array([np.cross(axis, normal), axis, normal])
    context.view_layer.update()
    unit = float(scene.unit_settings.scale_length)
    scales = np.array(obj.matrix_world.to_scale())
    if min(scales) <= 0 or not np.allclose(scales, scales[0]):
        raise ValueError(tr("Use uniform scale on the tear copy or rescale the source and create it again"))
    unit *= scales[0]
    width = float(obj["flexora_width"]) * unit

    def chart(points):
        return (points - anchor) @ basis.T * unit

    patches = [_patch(part, chart, width, part != obj) for part in parts]
    if any(len(points) < 3 for points, _ in patches):
        raise ValueError(tr("Could not locate the upper rim"))
    depth = _surface(patches[0][0], width)
    targets, engage = _targets(context, obj, finger, chart, depth)
    result = simulate(
        targets,
        width=width,
        height=obj.get("flexora_height", 0.351),
        radius=controls.hook_radius_mm * 0.001,
        strength=controls.hook_strength,
        stiffness=controls.hook_stiffness,
        fps=scene.render.fps / scene.render.fps_base,
        engage=engage,
    )

    def offsets(part, points, index):
        correct = _untangle(part.data, index, points) if part == obj else None
        rest = depth(points)
        for delta in _motion(points, result):
            if correct:
                correct(delta)
            delta[:, 2] += depth(points + delta) - rest
            yield delta @ basis / unit

    coords = result.tip.copy()
    coords[:, 2] += depth(coords)
    with ExitStack() as rollback:
        for part, patch, (live, old) in zip(parts, patches, components):
            points, index = patch
            new = _offset(
                context, part, points, index, offsets(part, points, index), rollback
            )
            tree = new.node_group
            tree["flexora_render"] = (
                old.node_group["flexora_render"] if old else live.show_render
            )
            tree["flexora_viewport"] = (
                old.node_group["flexora_viewport"] if old else live.show_viewport
            )
        tip = _tip(context, obj, anchor + coords @ basis / unit, result, rollback)
        _publish_tip(obj, tip)
        rollback.pop_all()
    for part, (live, old) in zip(parts, components):
        live.show_render = live.show_viewport = False
        _remove(part, old)
    obj["flexora_hook_breaks"] = int(result.broken[-1].sum())
    obj["flexora_hook_peak"] = float(np.linalg.norm(result.force, axis=1).max())
    scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
    return result
