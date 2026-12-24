# SPDX-License-Identifier: GPL-3.0-or-later
"""Solve paired grips and bake separate stitch fronts on a fitted arch."""

from contextlib import ExitStack

import bpy
import numpy as np

from . import arch

from .i18n import tr


_TIPS = ("flexora_spread_left", "flexora_spread_right")


def _sample(context, obj, basis):
    """Evaluate material-relative targets, including parents and constraints."""
    scene = context.scene
    context.view_layer.update()
    controls = obj.nedo_cloth
    a, b = controls.arch_pull_a, controls.arch_pull_b
    if (
        not a
        or not b
        or a == b
        or any(p.name not in context.view_layer.objects for p in (a, b))
        or any(p == obj or p.get("flexora_spread_tip") for p in (a, b))
    ):
        raise ValueError(tr("Choose two different grip targets. Do not use the tear or solved contacts"))
    if scene.frame_end <= scene.frame_start:
        raise ValueError(tr("Set the start and end frames for the pull"))
    original = scene.frame_current, scene.frame_subframe
    samples = []
    engaged = []
    scale = None
    try:
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            graph = context.evaluated_depsgraph_get()
            evaluated = obj.evaluated_get(graph)
            matrix = evaluated.matrix_world
            engaged.append(evaluated.nedo_cloth.arch_spread_engage)
            scales = np.asarray(matrix.to_scale())
            if scale is None:
                scale = scales[0]
            if scale <= 0 or not np.allclose(scales, scale):
                raise ValueError(tr("Keep a constant, uniform scale on the tear copy while baking"))
            inverse = matrix.inverted()
            samples.append(
                [
                    (inverse @ p.evaluated_get(graph).matrix_world.translation)[:]
                    for p in (a, b)
                ]
            )
    finally:
        scene.frame_set(original[0], subframe=original[1])
    samples = np.asarray(samples)
    if (samples[0, 1] - samples[0, 0]) @ basis[0] < 0:
        samples = samples[:, ::-1]
    unit = float(scale * scene.unit_settings.scale_length)
    return samples[0], (samples - samples[0]) @ basis.T * unit, unit, engaged


def _base(mesh):
    keys = mesh.shape_keys
    if keys and (
        keys.get("flexora_steps") != len(keys.key_blocks) - 1
        or keys.use_relative
        or any(
            k.name != f"Flexora {i:02}" for i, k in enumerate(keys.key_blocks[1:], 1)
        )
    ):
        raise ValueError(tr("This mesh has other shape keys. Create a new tear copy from the source mesh"))
    points = keys.key_blocks[0].data if keys else mesh.vertices
    xyz = np.empty((len(points), 3), dtype="f")
    points.foreach_get("co", xyz.ravel())
    return xyz


def _field(obj, basis, cloth, threads, yarn):
    """Map every contour and its yarn to the local stitch coordinate.

    Collapsing each bank to the *same* centreline seals the inactive part
    of each slit. Both banks then follow the same elastic grip deformation.
    """
    anchor = np.asarray(obj["flexora_anchor"])
    width = obj["flexora_width"]
    chart = (cloth - anchor) @ basis.T / width
    patch = np.empty(len(cloth), "f")
    obj.data.attributes["flexora_tear_patch"].data.foreach_get("value", patch)
    patch = patch > 0
    if yarn is None:
        local = chart
        contours = np.empty(len(cloth), np.int32)
        obj.data.attributes["flexora_contour"].data.foreach_get("value", contours)
    else:
        # Keep the six vertices of each ring together when hiding a tube.
        tubes = yarn.reshape(-1, 13, 6, 3)
        local = (tubes.mean(axis=2).reshape(-1, 3) - anchor) @ basis.T / width
        start = 9 * threads["flexora_plies"] + 25
        labels = np.ones(len(tubes), np.int32)
        labels[start:-16] = 2
        labels[-16:] = np.repeat(np.arange(3, 11), 2)
        contours = np.repeat(labels, 13)
    columns = np.maximum(0, contours - 2)
    center = local.copy()
    depth = np.zeros(len(local))
    weight = (contours >= 2).astype(float)
    holes = arch.pattern(
        height=obj["flexora_height"],
        offset=obj["flexora_offset"],
        length=obj["flexora_length"],
        plies=threads["flexora_plies"],
    )[0]
    for i, poly in enumerate(holes[1:]):
        first, second = np.split(poly, 2)
        line = 0.5 * (first + second[::-1])
        y0, y1 = line[[0, -1], 1]
        if y1 < y0:
            line = line[::-1]
        selected = contours == i + 2
        y = local[selected, 1]
        center[selected, 0] = np.interp(y, line[:, 1], line[:, 0])
        depth[selected] = np.clip((y - y0) / (y1 - y0), 0, 1)
    if yarn is not None:
        # Keep a transverse strand gathered until the row itself releases.
        rows = depth.reshape(-1, 13)[start + 24 : -16]
        rows[:] = rows.mean(axis=1, keepdims=True)
        center = center.repeat(6, axis=0)
        local = (yarn - anchor) @ basis.T / width
        columns, depth, weight = (a.repeat(6) for a in (columns, depth, weight))
    # Slide the closing banks along the underlying curved garment.
    from .hook_bake import _surface

    surface = _surface(chart[patch], 1.0)
    center[:, 2] += surface(center) - surface(
        local
        if yarn is None
        else local.reshape(-1, 6, 3).mean(axis=1).repeat(6, axis=0)
    )
    # The CDT patch can end close to a grip. Extend the displacement
    # smoothly over the same facing fabric, not across to its back side.
    if yarn is None:
        normals = np.empty_like(cloth)
        obj.data.vertices.foreach_get("normal", normals.ravel())
        facing = arch.ease(normals @ basis[2], 0.0, 0.65)
        facing[patch] = 1.0
    else:
        facing = np.ones(len(local))
    correct = _projector(obj.data, cloth) if yarn is None else None
    return local, center - local, facing, columns, depth, weight, correct


def _projector(mesh, rest):
    """Keep slender triangles near the sealed cuts from turning inside out.

    The constrained triangulation of a curved swatch may contain slivers
    at intersections with a UV seam. Move their free vertices first and
    preserve the cut borders and yarn anchors as closely as possible.
    """
    mesh.calc_loop_triangles()
    triangles = np.empty((len(mesh.loop_triangles), 3), np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
    contour = np.empty(len(rest), np.int32)
    mesh.attributes["flexora_contour"].data.foreach_get("value", contour)
    mobility = np.where(contour > 0, 0.10, 1.0)
    a, b, c = rest[triangles].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    area = np.linalg.norm(normal, axis=1)
    normal /= np.maximum(area[:, None], 1e-15)

    def correct(points):
        selected = np.arange(len(triangles))
        # Check the one-ring first, then refresh the full set every 12
        # projections in case correcting a border moved a neighbour.
        for iteration in range(48):
            ids = triangles[selected]
            a, b, c = points[ids].transpose(1, 0, 2)
            current = np.cross(b - a, c - a)
            projected = np.einsum("ij,ij->i", current, normal[selected])
            error = (
                np.maximum(0.25 * area[selected], 0.5 * np.linalg.norm(current, axis=1))
                - projected
            )
            hit = error > 0
            if not hit.any():
                break
            ids = ids[hit]
            edges = points[ids[:, 1:]] - points[ids[:, :1]]
            grad = np.cross(
                np.stack(
                    [edges[:, 0] - edges[:, 1], edges[:, 1], -edges[:, 0]], axis=1
                ),
                normal[selected[hit], None, :],
            )
            sq = np.einsum("ijk,ijk->ij", grad, grad)
            weight = mobility[ids]
            step = error[hit] * 1.08 / np.maximum(np.sum(sq * weight, axis=1), 1.0e-15)
            count = np.bincount(ids.ravel(), minlength=len(rest))
            np.add.at(
                points, ids, grad * (step[:, None] * weight / count[ids])[..., None]
            )
            if iteration % 12 == 0:
                selected = np.flatnonzero(count[triangles].any(axis=1))
            elif iteration % 12 == 11:
                selected = np.arange(len(triangles))

    return correct


def _motion(obj, basis, base, field, result, unit, engaged):
    local, delta, facing, columns, depth, weight, correct = field
    width = obj["flexora_width"]
    # Transfer the two solved displacements to the material, with the tips
    # at the ends of the arch. The outer knit remains attached to the form.
    for front, tips, grip in zip(result.progress, result.tips, engaged):
        opened = arch.ease(front[columns] * 1.065 - depth, 0, 0.065)
        closure = delta * ((1 - opened) * weight)[:, None]
        x, y = (local + closure)[:, :2].T
        mix = np.clip(x + 0.5, 0, 1)
        follow = (
            grip
            * facing
            * np.exp(-((y / 0.52) ** 2) - (np.maximum(abs(x) - 0.56, 0) / 1.10) ** 2)
        )
        move = tips[0] + (tips[1] - tips[0]) * mix[:, None]
        offset = closure * width + move * (follow / unit)[:, None]
        positions = base + offset @ basis
        if correct:
            correct(positions)
        yield positions


def _animate(obj, base, motion, first):
    """Keep the static, fully cut geometry as the unmodified Basis."""
    obj.data.vertices.foreach_set("co", base.ravel())
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    keys = obj.data.shape_keys
    # Reuse the copied shape blocks. Clearing them can leave stale key data
    # on 4.x. Unlink the old action before writing any new samples.
    keys.animation_data_clear()
    keys.use_relative = False
    index = 0
    previous = None
    for i, positions in enumerate(motion):
        points = np.asarray(positions, "f")
        if previous is None or not np.array_equal(previous, points):
            index += 1
            k = (
                keys.key_blocks[index]
                if index < len(keys.key_blocks)
                else obj.shape_key_add(name=f"Flexora {index:02}", from_mix=False)
            )
            k.interpolation = "KEY_LINEAR"
            k.data.foreach_set("co", points.ravel())
            previous = points
        keys.eval_time = keys.key_blocks[index].frame
        keys.keyframe_insert("eval_time", frame=first + i)
    keys["flexora_steps"] = len(keys.key_blocks) - 1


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


def _stage_tip(context, obj, side, positions, result, rollback):
    from . import hook_bake

    label = ("Flexora · Left Dowel Contact", "Flexora · Right Dowel Contact")[side]
    tip = bpy.data.objects.new(tr(label), None)
    rollback.callback(hook_bake._drop_tip, tip)
    tip.parent = obj
    tip.empty_display_type = "SPHERE"
    tip.empty_display_size = obj["flexora_width"] * 0.055
    tip.show_in_front = True
    tip["nedo_rungs"] = tip["flexora_spread_tip"] = True
    context.scene.collection.objects.link(tip)
    for i, point in enumerate(positions):
        frame = context.scene.frame_start + i
        tip.location = point
        tip.keyframe_insert("location", frame=frame)
        counts = result.broken[i].sum(axis=-1)
        props = {
            "force_N": float(np.linalg.norm(result.force[i, side])),
            "broken": int(counts.sum()),
        }
        props.update({f"broken_{j}": int(value) for j, value in enumerate(counts)})
        for name, value in props.items():
            tip[name] = value
            tip.keyframe_insert(f'["{name}"]', frame=frame)
    return tip


def _set_action(anim, action, slot):
    anim.action = action
    if slot:
        anim.action_slot = slot


def _publish(obj, name, tip, rollback, cleanup):
    from . import hook_bake

    previous = obj.get(name)
    if not previous or not previous.get("flexora_spread_tip"):
        if name in obj:
            rollback.callback(obj.__setitem__, name, previous)
        else:
            rollback.callback(obj.__delitem__, name)
        obj[name] = tip
        return
    # Preserve parented dowels and keep the previous action alive until
    # *both* replacements have succeeded, including the 4.4+ action slots.
    old = hook_bake._action(previous)
    anim = previous.animation_data_create()
    rollback.callback(_set_action, anim, old, getattr(anim, "action_slot", None))
    _set_action(
        anim, hook_bake._action(tip), getattr(tip.animation_data, "action_slot", None)
    )
    cleanup.callback(hook_bake._drop_action, old)
    cleanup.callback(hook_bake._drop_tip, tip)


def bake(context, obj):
    from .spread_physics import solve

    threads = [
        c
        for c in obj.children
        if c.type == "MESH" and c.get("nedo_rungs") and c.get("flexora_plies")
    ]
    if len(threads) != 1 or not obj.get("flexora_width"):
        raise ValueError(tr("The tear needs intact cross threads. Create it again from the source mesh"))
    parts = (obj, threads[0])
    bases = [_base(o.data) for o in parts]
    scene = context.scene
    normal = np.asarray(obj["flexora_normal"])
    axis = np.asarray(obj["flexora_along"])
    basis = np.array([np.cross(axis, normal), axis, normal])
    origin, targets, unit, engaged = _sample(context, obj, basis)
    result = solve(
        targets,
        obj["flexora_width"] * unit,
        fps=scene.render.fps / scene.render.fps_base,
        strength=obj.nedo_cloth.arch_spread_strength,
        engaged=engaged,
        offset=obj["flexora_offset"],
        length=obj["flexora_length"],
    )
    originals = [part.data for part in parts]
    cleanup = ExitStack()
    with ExitStack() as rollback:
        for part, base in zip(parts, bases):
            field = _field(
                obj, basis, bases[0], parts[1], None if part == obj else base
            )
            candidate = part.data.copy()
            rollback.callback(_discard, candidate)
            rollback.callback(setattr, part, "data", part.data)
            part.data = candidate
            motion = _motion(obj, basis, base, field, result, unit, engaged)
            _animate(part, base, motion, scene.frame_start)
        positions = origin + result.tips @ basis / unit
        tips = [
            _stage_tip(context, obj, i, positions[:, i], result, rollback)
            for i in range(2)
        ]
        for name, tip in zip(_TIPS, tips):
            _publish(obj, name, tip, rollback, cleanup)
        rollback.pop_all()
    cleanup.close()
    for mesh in originals:
        _discard(mesh)
    scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
    return int(result.broken[-1].sum())


class NEDO_OT_animate_run(bpy.types.Operator):
    bl_idname = "nedo_cloth.animate_run"
    bl_label = "Bake Two-Dowel Tear"
    bl_description = "Sample both targets over the scene range and solve the two contact positions and release of each stitch"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        from . import operators

        obj = context.active_object
        if obj and obj.get("nedo_rungs"):
            obj = obj.parent
        return bool(
            obj
            and obj.mode == "OBJECT"
            and obj.get("flexora_arch")
            and operators.active_job is None
        )

    def execute(self, context):
        obj = context.active_object
        if obj.get("nedo_rungs"):
            obj = obj.parent
        try:
            released = bake(context, obj)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if not released:
            self.report({"INFO"}, tr("No stitches released. Increase the pull or reduce Release Strength"))
        else:
            self.report({"INFO"}, tr("Two-dowel tear baked. Released {released} stitches").format(released=released))
        return {"FINISHED"}


CLASSES = (NEDO_OT_animate_run,)
