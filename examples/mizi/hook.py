# SPDX-License-Identifier: GPL-3.0-or-later
"""Add the interactive rim shot to the fitted MIZI render copy in Blender."""

from pathlib import Path
from math import sin, cos
import sys
import bpy
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit import take, polar, ease  # noqa: E402
from ladder import layout  # noqa: E402
from shot_mesh import animate, mesh, loft  # noqa: E402
from nedo_cloth.rim_lift import attach  # noqa: E402

from dowel import dowel  # noqa: E402
from needle import FRAMES, WIDTH, LAST, pull, slide, fringe  # noqa: E402

FIRST = 949
START = 996
END = 948 + LAST


def visibility(obj, show):
    for frame, hidden in ((START, show), (START + 1, not show), (END + 1, show)):
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        for key in ("hide_render", "hide_viewport"):
            obj.keyframe_insert(key, frame=frame)


def reveal(mat, anchor, raised):
    """Transfer the knit above the arch onto a separately liftable surface."""
    tree = mat.node_tree
    mix = tree.nodes["Mix Shader"]
    src = mix.inputs[0].links[0].from_socket
    x, y = mix.location

    def node(kind, c, r):
        n = tree.nodes.new("ShaderNode" + kind)
        n.location = (x - 2250 + c * 205, y - 920 + r * 220)
        return n

    def op(kind, a, b, c, r):
        n = node("Math", c, r)
        n.operation = kind
        n.use_clamp = kind in ("DIVIDE", "MULTIPLY")
        tree.links.new(a, n.inputs[0])
        if isinstance(b, (float, int)):
            n.inputs[1].default_value = b
        else:
            tree.links.new(b, n.inputs[1])
        return n.outputs[0]

    ref = node("Attribute", 0, 0)
    ref.attribute_name = "FlexoraBind"
    xyz = node("SeparateXYZ", 1, 1)
    tree.links.new(ref.outputs["Vector"], xyz.inputs[0])
    dist = node("VectorMath", 1, -1)
    dist.operation = "DISTANCE"
    tree.links.new(ref.outputs["Vector"], dist.inputs[0])
    dist.inputs[1].default_value = anchor
    above = op("DIVIDE", op("SUBTRACT", xyz.outputs["Z"], 0.227, 2, 1), 0.003, 3, 1)
    margin = node("Math", 2, -1)
    margin.operation = "SUBTRACT"
    margin.inputs[0].default_value = 0.025
    tree.links.new(dist.outputs["Value"], margin.inputs[1])
    fall = margin.outputs[0]
    band = op("DIVIDE", fall, 0.005, 4, -1)
    area = op("MULTIPLY", above, band, 5, 0)
    level = node("Value", 5, -1)
    level.label = "Transfer to raised rim"
    for f, v in ((996, 0), (1000, 1), (END, 1), (END + 1, 0)):
        level.outputs[0].default_value = v
        level.outputs[0].keyframe_insert("default_value", frame=f)
    area = op("MULTIPLY", area, level.outputs[0], 6, 0)
    if raised:
        clear = node("BsdfTransparent", 8, -1)
        tree.links.new(clear.outputs[0], mix.inputs[1])
    else:
        # Fade out the old contact shadow wherever the fabric is now free.
        scale = next(n for n in tree.nodes if n.label == "Flexora · 裂口内接触阴影")
        light = scale.inputs["Scale"].links[0].from_socket
        blend = node("MixRGB", 8, -2)
        tree.links.new(area, blend.inputs[0])
        tree.links.new(light, blend.inputs[1])
        blend.inputs[2].default_value = (0.76, 0.76, 0.76, 1.0)
        tree.links.new(blend.outputs[0], scale.inputs["Scale"])
        inverse = node("Math", 7, 0)
        inverse.operation = "SUBTRACT"
        inverse.inputs[0].default_value = 1.0
        tree.links.new(area, inverse.inputs[1])
        area = inverse.outputs[0]
    tree.links.new(op("MULTIPLY", src, area, 8, 0), mix.inputs[0])


def patch(collection, body, curve):
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.data
    data.calc_loop_triangles()
    tr = data.loop_triangles
    verts = [evaluated.matrix_world @ v.co for v in data.vertices]
    tree = BVHTree.FromPolygons(verts, [t.vertices[:] for t in tr], all_triangles=True)
    a, _, z = polar(curve)

    def query(angle, height):
        hit = tree.ray_cast(
            (0.095, 0.228, float(height)), (-sin(angle), cos(angle), 0), 0.095
        )
        if hit[0] is None:
            raise ValueError("Expected a continuous fitted stocking above the opening")
        return hit

    ac = float((a[-1] + a[0]) * 0.5)
    level = float((z[0] + z[-1]) * 0.5)
    center = query(ac, level)[0]
    # Sample position, UV and colour from one evaluated triangle. The
    # source leg, rig, Subsurf and vertex colours remain untouched.
    theta = np.linspace(ac - 1.08, ac + 0.96, 257)
    lip = np.interp(theta, a, z)
    levels = lip[None, :] + (0.272 - lip[None, :]) * np.linspace(0, 1, 94)[:, None]
    pos = []
    loops = []
    triangles = []
    coeff = []
    for angle, h in zip(np.broadcast_to(theta, levels.shape).flat, levels.flat):
        pt, normal, index, _ = query(float(angle), h)
        tri = tr[index]
        weight = poly_3d_calc([verts[j] for j in tri.vertices], pt)
        coeff.append(weight)
        loops.append(tri.loops[:])
        triangles.append(tri.vertices[:])
        pos.append(pt + Vector((-sin(angle), cos(angle), 0)) * 0.000095)
    coeff = np.array(coeff, dtype="f")
    triangles = np.asarray(triangles)
    faces = loft(*levels.shape, wrap=False)
    mat = body.material_slots[0].material.copy()
    mat.name = "StockingWhite · Upper rim"
    panel = mesh(collection, "Flexora · Lifted knit", np.array(pos), faces, mat)

    def interpolate(values, index):
        return np.einsum("ij,ijk->ik", coeff, values[index]).astype("f")

    uv_data = data.uv_layers.active.data
    original = np.empty((len(uv_data), 2), "f")
    uv_data.foreach_get("uv", original.ravel())
    sampled = interpolate(original, np.asarray(loops))
    uv = panel.data.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", sampled[np.asarray(faces)].ravel())
    for name in ("StockingMask", "SkinMask", "FlexoraBind"):
        vector = name == "FlexoraBind"
        source = data.attributes[name]
        prop = "vector" if vector else "color"
        values = np.empty((len(source.data), 3 if vector else 4), "f")
        source.data.foreach_get(prop, values.ravel())
        attr = panel.data.attributes.new(
            name, "FLOAT_VECTOR" if vector else "FLOAT_COLOR", "POINT"
        )
        attr.data.foreach_set(prop, interpolate(values, triangles).ravel())
    origin = query(ac - 0.18, level + 0.013)[0]
    reveal(mat, origin, True)
    reveal(body.material_slots[0].material, origin, False)
    # Rolled selvage and a few fine wales moving with the patch.
    paths = []
    for j in range(4):
        paths.append(
            [
                (q, h + 0.000115 * j + 0.00005 * sin(i * 0.87 + j))
                for i, (q, h) in enumerate(zip(a, z))
            ]
        )
    for u in (-0.401, -0.393, -0.337, -0.32, -0.19, 0.20, 0.225):
        q = ac + u * (a[-1] - a[0])
        h = np.interp(q, a, z)
        paths.append(
            [
                (q + 0.011 * t + 0.003 * sin(t * 18 + u), h + 0.021 * t)
                for t in np.linspace(0, 1, len(a))
            ]
        )
    yarn = np.array(
        [
            [
                query(float(q), float(h))[0] + Vector((-sin(q), cos(q), 0)) * 0.00021
                for q, h in path
            ]
            for path in paths
        ]
    )
    tangent = np.gradient(yarn, axis=1)
    width = np.cross(tangent, [0.0, 1.0, 0.0])
    width /= np.maximum(1e-12, np.linalg.norm(width, axis=-1, keepdims=True))
    depth = np.cross(width, tangent)
    depth /= np.maximum(1e-12, np.linalg.norm(depth, axis=-1, keepdims=True))
    angles = np.arange(6) * np.pi / 3
    unit = (
        width[:, :, None] * np.cos(angles)[:, None]
        + depth[:, :, None] * np.sin(angles)[:, None]
    )
    radii = (
        np.array(
            [0.091, 0.059, 0.086, 0.066, 0.071, 0.053, 0.071, 0.05, 0.029, 0.064, 0.048]
        )
        * 1e-3
    )
    tubes = yarn[:, :, None] + unit * radii[:, None, None, None]
    quads = (
        np.asarray(loft(len(a), 6))[None]
        + np.arange(len(paths))[:, None, None] * len(a) * 6
    )
    targets, result = pull()
    surface = theta, levels, polar(np.array(pos))[1].reshape(levels.shape)
    base = tubes.reshape(-1, 3)
    loops = fringe(base, len(a), result, 0)
    extra = (
        np.asarray(loft(*loops.shape[1:3]))[None]
        + len(base)
        + np.arange(len(loops))[:, None, None] * np.prod(loops.shape[1:3])
    )
    threads = mesh(
        collection,
        "Flexora · Rim threads",
        np.vstack([base, loops.reshape(-1, 3)]),
        np.vstack([quads.reshape(-1, 4), extra.reshape(-1, 4)]).tolist(),
        bpy.data.materials["Filaments"],
    )

    def thread_samples():
        for frame, path in enumerate(slide(base, result, a, z, surface)):
            loose = fringe(path, len(a), result, frame)
            yield np.vstack([path, loose.reshape(-1, 3)])

    animate(panel, slide(np.asarray(pos), result, a, z, surface), START + 1)
    animate(threads, thread_samples(), START + 1)
    return center, ac, level, query, panel, threads, targets, result


def insert_rod(collection, center, ac, z, query, panel, threads, targets, result):
    tip = bpy.data.objects.new("Flexora · Rod contact", None)
    tip.empty_display_type = "SPHERE"
    tip.empty_display_size = 0.0024
    tip.show_in_front = True
    collection.objects.link(tip)
    up = Vector((0, 0, 1))
    normal = Vector((-sin(ac - 0.17), cos(ac - 0.17), 0))
    right = up.cross(normal)
    forward = (0.74 * right - 0.68 * up + 0.14 * normal).normalized()
    across = normal.cross(forward).normalized()
    face = forward.cross(across)
    transform = Matrix([forward, face, -across]).transposed()
    radius = 0.0068
    rod = dowel(collection, radius)
    rod.parent = tip
    rod.location = -normal * (radius + 0.00025)
    rod.rotation_euler = transform.to_euler()
    # Use a rigid dowel on the compliant contact instead of modeling joints.
    for part in (panel, threads):
        mod = attach(part, tip, center, normal, up, WIDTH, radius=0.024, reach=0.044)
        socket = next(
            x for x in mod.node_group.interface.items_tree if x.name == "挑起强度"
        )
        amount = getattr(mod.properties.inputs, socket.identifier)
        for f, value in (
            (55, 0.0),
            (57, 0.46),
            (59, 1.0),
            (85, 1.0),
            (87, 0.46),
            (89, 0.0),
        ):
            amount.value = value
            amount.keyframe_insert("value", frame=948 + f)
    # Keep the original table leg out of this orbit only.
    for name in ("table", "outline_obj"):
        if name in bpy.data.objects:
            visibility(bpy.data.objects[name], False)
    for part in (panel, threads, rod):
        visibility(part, True)
    for name in ("Flexora · Spreader.L", "Flexora · Spreader.R"):
        visibility(bpy.data.objects[name], False)
    goal = bpy.data.objects.new("Flexora · Pull target", None)
    collection.objects.link(goal)
    goal.empty_display_type = "PLAIN_AXES"
    goal.empty_display_size = 0.002
    goal.show_in_front = True
    for i, display in enumerate(FRAMES):
        f = int(display)
        frame = 948 + f
        away = 0.110 * (1 - ease(f, 49, 57) + ease(f, 87, 95))
        for obj, (x, y, lift) in ((goal, targets[i]), (tip, result.tip[i])):
            obj.location = (
                query(ac + float(x) / 0.037, z + float(y))[0]
                + normal * float(lift)
                + forward * away
            )
            obj.keyframe_insert("location", frame=frame)
        tip["force_N"] = float(np.linalg.norm(result.force[i]))
        tip["broken"] = int(result.broken[i].sum())
        for key in ("force_N", "broken"):
            tip.keyframe_insert(data_path=f'["{key}"]', frame=frame)
    print(
        "PHYSICS",
        result.broken.sum(axis=(1, 2)).tolist(),
        result.broken[-1].sum(axis=0).tolist(),
        flush=True,
    )
    pad = rod.location.copy()
    # Keep the shaft under the lip. Offset the solid by the residual gap
    # between the projected stocking and the local contact surface.
    rod.data.calc_loop_triangles()
    faces = [tri.vertices[:] for tri in rod.data.loop_triangles]
    for f in range(56, 90):
        bpy.context.scene.frame_set(948 + f)
        dep = bpy.context.evaluated_depsgraph_get()
        sheet = BVHTree.FromObject(panel, dep)
        seam = BVHTree.FromObject(threads, dep)
        # Pivot around the rounded end as the material moves up the shaft.
        angle = -0.23 * ease(f, 62, 76) * (1 - ease(f, 79, 88))
        pivot = Matrix.Rotation(float(angle), 3, normal)
        pose = pivot @ transform
        rod.rotation_euler = pose.to_euler()
        rod.keyframe_insert("rotation_euler", frame=948 + f)
        sample = [pose @ (v.co * rod.scale.x) for v in rod.data.vertices]
        start = tip.location + pivot @ pad

        def clear(offset):
            origin = start + normal * offset
            dowel_surface = BVHTree.FromPolygons(
                [origin + v for v in sample], faces, all_triangles=True
            )
            return not dowel_surface.overlap(sheet) and not dowel_surface.overlap(seam)

        lo, hi = 0.0, 0.0022 * ease(f, 57, 61) * (1 - ease(f, 82, 87))
        while not clear(lo) and lo > -0.003:
            lo -= 0.00025
        if not clear(lo):
            raise ValueError(f"Check shaft clearance on frame {f}")
        for _ in range(6):
            test = (lo + hi) / 2
            if clear(test):
                lo = test
            else:
                hi = test
        # Slide the shaft back slightly as it rounds the calf. Sliding
        # along its axis keeps the supported yarn on the cylindrical side.
        slide_back = 0.00235 * ease(f, 61, 64) * (1 - ease(f, 65, 68))
        rod.location = (
            pivot @ pad + normal * (lo - 0.00012) + (pivot @ forward) * slide_back
        )
        rod.keyframe_insert("location", frame=948 + f)
    return tip


def shot(scene, center):
    cam = scene.camera
    base = cam.location.copy()
    rot = cam.rotation_euler.copy()
    target = center + Vector((0.006, 0.005, 0.008))
    for f in range(49, LAST + 1):
        w = ease(f, 48, 61) * (1 - ease(f, 77, 95))
        angle = 0.135 + 0.56 * w
        direction = Vector((sin(angle), cos(angle), 0.060 - 0.25 * w)).normalized()
        aim = Vector((0.101, 0.266, 0.209)).lerp(target, w)
        cam.location = aim + direction * (0.409 - 0.130 * w)
        cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        cam.rotation_euler.rotate_axis("Z", -0.336 + 0.12 * w)
        if f == LAST:
            cam.location = base
            cam.rotation_euler = rot
        for name in ("location", "rotation_euler"):
            cam.keyframe_insert(name, frame=948 + f)


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    folder = Path(args[1]).resolve()
    folder.mkdir(exist_ok=False, parents=True)
    scene = bpy.context.scene
    scene.frame_set(START)
    scene.eevee.taa_render_samples = 256
    scene.frame_end = END
    scene.frame_preview_end = END
    collection = bpy.data.collections.new("Flexora · Under the rim")
    scene.collection.children.link(collection)
    data, _, lines = take(Path(args[0]).resolve())
    contour = layout(data, lines)[0][0][-1, :121]
    center, ac, z, query, panel, threads, targets, result = patch(
        collection, bpy.data.objects["body_base"], contour
    )
    tip = insert_rod(collection, center, ac, z, query, panel, threads, targets, result)
    shot(scene, center)
    for display, label in [
        (9, "双棒抵住织物"),
        (18, "开始撕裂"),
        (28, "双棒撑开"),
        (48, "木棒撤离 · 原破口"),
        (66, "木棒挑起"),
        (76, "继续撕开"),
        (96, "木棒退出 · 新破口"),
    ]:
        scene.timeline_markers.new(label, frame=948 + display)
    scene.frame_set(976)
    print("CONTACT", center, ac, z, tip.location, flush=True)
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    active = scene.objects["Flexora · Spreader.L"]
    active.select_set(True)
    bpy.context.view_layer.objects.active = active
    scene.render.filepath = "//frames/"
    bpy.ops.wm.save_as_mainfile(
        filepath=str(folder / "WhiteStocking_MIZI-Flexora.blend"), compress=True
    )
    frames = (
        range(49, LAST + 1) if args[2:] == ["all"] else map(int, args[2:] or ["66"])
    )
    for f in frames:
        if not 49 <= f <= LAST:
            raise ValueError("The dowel shot runs from 49 to 96.")
        scene.frame_set(948 + f)
        scene.render.filepath = str(folder / f"{f:03d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
