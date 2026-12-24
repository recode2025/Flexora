"""Create editable hand animation in Blender without a second simulation mesh."""
import bpy
from mathutils import Euler, Matrix, Vector
import numpy as np

from .capture import _array, _weights, grip_weights
from .properties import grip_groups
from .runtime.grip_motion import pose, weights

from .i18n import tr


def _basis(evaluated, grip, centers):
    """Face the front of a garment and pull along the line between grips."""
    rotation = evaluated.matrix_world.to_quaternion().to_matrix()
    if all(point is not None for point in centers):
        x = centers[1] - centers[0]
        if x.length < 1e-8:
            raise ValueError(tr("The grip centers coincide. Move them apart"))
        x.normalize()
    else:
        x = rotation.col[0].copy()
    # The action faces -Y and pulls along X. Wire meshes lack reliable
    # normals, so keep the local upright direction for them.
    normal = Vector((0, 0, 0))
    if len(evaluated.data.polygons):
        vertices = evaluated.data.vertices
        normals = _array(vertices, "normal", (len(vertices), 3), np.float32)
        normal = Vector(np.average(normals, axis=0, weights=grip.sum(axis=1)))
        normal = evaluated.matrix_world.to_3x3().inverted_safe().transposed() @ normal
        normal.normalize()
        if any(point is None for point in centers) and normal.length > .99:
            # A single pad on a sleeve may face along object X. Use the
            # surface tangent, otherwise the pull can go inside the garment.
            tangent = rotation.col[2].cross(normal)
            if tangent.length < 1e-4:
                tangent = x - normal * normal.dot(x)
            x = tangent.normalized()
    z = normal.cross(x)
    if z.length < 1e-4:
        up = rotation.col[2]
        if abs(up.dot(x)) > .99:
            up = rotation.col[1]
        z = up - up.dot(x) * x
    z.normalize()
    return Matrix((x, z.cross(x), z)).transposed()


def _anchors(context, obj, groups):
    scene, o = context.scene, obj.nedo_cloth
    old = scene.frame_current, scene.frame_subframe
    try:
        scene.frame_set(o.grip_start)
        ref = obj.evaluated_get(context.evaluated_depsgraph_get())
        pins = _weights(ref, o.pin_group) >= .5
        grip = grip_weights(ref, groups, pins)
        vertices = ref.data.vertices
        points = _array(vertices, "co", (len(vertices), 3), np.float32)
        centers = [ref.matrix_world @ Vector(np.average(points, axis=0, weights=w))
                   if w.any() else None for w in grip.T]
        return centers, _basis(ref, grip, centers)
    finally:
        scene.frame_set(old[0], subframe=old[1])


def _keyframes(timing, end):
    start, closed, release, opened = timing
    bounds = [start, closed]
    if release:
        bounds.extend([release, opened, min(end, opened + 9)])
    else:
        bounds.append(min(end, closed + 20))
    bounds.append(end)
    # Keep every frame of a normal pull. Limit insertion cost if the user's
    # bake range covers many minutes, keeping the exact grip transition keys.
    for left, right in zip(bounds, bounds[1:]):
        yield from range(left, right, max(1, (right - left + 239) // 240))
    yield end


def _controllers(scene, o, centers, basis):
    unit = scene.unit_settings.scale_length
    bake = scene.nedo_bake
    timing = o.grip_start, o.grip_close, o.grip_release, o.grip_end
    last = max(bake.end if not bake.scene_range else scene.frame_end,
               o.grip_end if o.grip_release else o.grip_close)
    for center, name, key, side in zip(centers, (tr("Left Hand"), tr("Right Hand")), ("grip_left", "grip_right"), (-1, 1)):
        if center is None or getattr(o, key) is not None:
            continue
        hand = bpy.data.objects.new("NeDO · " + name, None)
        scene.collection.objects.link(hand)
        hand.empty_display_type = "SPHERE"
        hand.empty_display_size = .012 / unit
        hand.show_in_front = True
        hand.rotation_mode = "XYZ"
        for frame in _keyframes(timing, last):
            move, angle, scale = pose(frame, *timing, side, o.fabric)
            hand.location = center + basis @ (Vector(move) / unit)
            hand.rotation_euler = (basis @ Euler(angle).to_matrix()).to_euler("XYZ", hand.rotation_euler)
            hand.scale = scale
            for field in ("location", "rotation_euler", "scale"):
                hand.keyframe_insert(data_path=field, frame=frame)
        setattr(o, key, hand)
    o.grip = True
    scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)


def generate_controllers(context, obj):
    groups = grip_groups(obj, require_controllers=False)
    o = obj.nedo_cloth
    if not any(group and not ctrl for group, ctrl in zip(groups, (o.grip_left, o.grip_right))):
        raise ValueError(tr("Clear the existing grip controllers before generating new ones"))
    centers, basis = _anchors(context, obj, groups)
    _controllers(context.scene, o, centers, basis)


def setup_hand_sample(scene, obj, points):
    """Create weighted patches in local metres, independent of cursor and units."""
    rest = np.column_stack((points[:, 0], points[:, 2], -points[:, 1]))
    centers = []
    for w, name, key in zip(weights(rest).T, (tr("Left Hand"), tr("Right Hand")), ("grip_left_group", "grip_right_group")):
        group = obj.vertex_groups.new(name=name)
        for i in np.flatnonzero(w):
            group.add([int(i)], float(w[i]), "REPLACE")
        setattr(obj.nedo_cloth, key, group.name)
        local = Vector(np.average(points, axis=0, weights=w))
        centers.append(obj.location + local / scene.unit_settings.scale_length)
    _controllers(scene, obj.nedo_cloth, centers, Matrix.Identity(3))
