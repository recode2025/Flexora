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
from pinch import digit, mesh, loft  # noqa: E402
from nedo_cloth.rim_lift import attach  # noqa: E402

FIRST = 949
START = 996
END = 1028


def visibility(obj, show):
    for frame, hidden in ((START, show), (START + 1, not show), (END, show)):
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
    for f, v in ((996, 0), (1000, 1), (1025, 1), (1028, 0)):
        level.outputs[0].default_value = v
        level.outputs[0].keyframe_insert("default_value", frame=f)
    area = op("MULTIPLY", area, level.outputs[0], 6, 0)
    if raised:
        clear = node("BsdfTransparent", 8, -1)
        tree.links.new(clear.outputs[0], mix.inputs[1])
    else:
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
    threads = mesh(
        collection,
        "Flexora · Rim threads",
        tubes.reshape(-1, 3),
        quads.reshape(-1, 4).tolist(),
        bpy.data.materials["Filaments"],
    )
    return center, ac, level, query, panel, threads


def finger(collection, center, ac, z, query, panel, threads):
    tip = bpy.data.objects.new("Flexora · Fingertip", None)
    tip.empty_display_type = "SPHERE"
    tip.empty_display_size = 0.0024
    tip.show_in_front = True
    collection.objects.link(tip)
    index = digit(
        collection,
        START,
        [],
        1,
        True,
        [bpy.data.materials["Fingertips"], bpy.data.materials["Nail"]],
    )
    index.name = "Flexora · Hook index"
    up = Vector((0, 0, 1))
    normal = Vector((-sin(ac - 0.17), cos(ac - 0.17), 0))
    right = up.cross(normal)
    forward = (0.74 * right - 0.68 * up + 0.14 * normal).normalized()
    across = normal.cross(forward).normalized()
    face = forward.cross(across)
    twist = 0.96
    transform = Matrix(
        [
            forward,
            face * cos(twist) + across * sin(twist),
            face * sin(twist) - across * cos(twist),
        ]
    ).transposed()
    index.parent = tip
    index.rotation_euler = transform.to_euler()
    index.scale = (0.815, 0.815, 0.815)
    index.location = -(transform @ Vector((-0.0013, 0.0001, 0.0062))) - normal * 0.00675
    # The empty rides on the upper pad. Drag it to reposition the finger;
    # the same node setup as the standalone add-on deforms knit and yarn.
    for part in (panel, threads):
        mod = attach(part, tip, center, normal, up, 0.036, radius=0.020, reach=0.039)
        socket = next(
            x for x in mod.node_group.interface.items_tree if x.name == "挑起强度"
        )
        amount = getattr(mod.properties.inputs, socket.identifier)
        for f, value in (
            (55, 0.0),
            (57, 0.46),
            (59, 1.0),
            (74, 1.0),
            (76, 0.46),
            (78, 0.0),
        ):
            amount.value = value
            amount.keyframe_insert("value", frame=948 + f)
    # Keep the original table leg out of this orbit only.
    for name in ("table", "outline_obj"):
        if name in bpy.data.objects:
            visibility(bpy.data.objects[name], False)
    for part in (panel, threads, index):
        visibility(part, True)
    for name in ("Index.L", "Thumb.L", "Index.R", "Thumb.R"):
        visibility(bpy.data.objects[name], False)
    for f, angle, dz, lift, away in [
        (48, 0.03, 0.003, 0.015, 0.11),
        (51, 0.03, 0.003, 0.015, 0.071),
        (54, 0.03, 0.003, 0.015, 0.025),
        (57, 0.01, 0.004, 0.015, 0),
        (60, -0.19, 0.007, 0.014, 0),
        (63, -0.29, 0.010, 0.019, 0),
        (66, -0.31, 0.0105, 0.022, 0),
        (68, -0.28, 0.0108, 0.0225, 0),
        (71, -0.16, 0.0105, 0.020, 0),
        (74, -0.075, 0.008, 0.0145, 0),
        (76, 0.03, 0.003, 0.015, 0),
        (78, 0.03, 0.003, 0.015, 0.042),
        (80, 0.03, 0.003, 0.015, 0.112),
    ]:
        tip.location = query(ac + angle, z + dz)[0] + normal * lift + forward * away
        tip.keyframe_insert("location", frame=948 + f)
    pad = index.location.copy()
    # Fit the top of the pad beneath the supported rim. Check the entire
    # fingertip including the free nail edge against cloth and yarn. Keep
    # the controller independent of this secondary pose adjustment.
    rotation = index.matrix_basis.to_3x3()
    sample = [rotation @ v.co for v in index.data.vertices]
    index.data.calc_loop_triangles()
    faces = [tri.vertices[:] for tri in index.data.loop_triangles]
    for f in range(57, 77):
        bpy.context.scene.frame_set(948 + f)
        dep = bpy.context.evaluated_depsgraph_get()
        sheet = BVHTree.FromObject(panel, dep)
        seam = BVHTree.FromObject(threads, dep)
        start = tip.location + pad

        def clear(offset):
            origin = start + normal * offset
            fingertip = BVHTree.FromPolygons(
                [origin + v for v in sample], faces, all_triangles=True
            )
            return not fingertip.overlap(sheet) and not fingertip.overlap(seam)

        if not clear(0):
            raise ValueError(f"Check index pose on frame {f}")
        lo, hi = 0.0, 0.0017 * ease(f, 57, 61) * (1 - ease(f, 72, 76))
        for _ in range(6):
            test = (lo + hi) / 2
            if clear(test):
                lo = test
            else:
                hi = test
        index.location = pad + normal * max(0, lo - 0.00012)
        index.keyframe_insert("location", frame=948 + f)
    return tip


def shot(scene, center):
    cam = scene.camera
    base = cam.location.copy()
    rot = cam.rotation_euler.copy()
    target = center + Vector((0.006, 0.005, 0.008))
    for f in range(49, 81):
        w = ease(f, 48, 61) * (1 - ease(f, 69, 80))
        angle = 0.135 + 0.56 * w
        direction = Vector((sin(angle), cos(angle), 0.060 - 0.25 * w)).normalized()
        aim = Vector((0.101, 0.266, 0.209)).lerp(target, w)
        cam.location = aim + direction * (0.409 - 0.130 * w)
        cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        cam.rotation_euler.rotate_axis("Z", -0.336 + 0.12 * w)
        if f == 80:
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
    scene.frame_end = END
    scene.frame_preview_end = END
    collection = bpy.data.collections.new("Flexora · Under the rim")
    scene.collection.children.link(collection)
    data, _, lines = take(Path(args[0]).resolve())
    contour = layout(data, lines)[0][0][-1, :121]
    center, ac, z, query, panel, threads = patch(
        collection, bpy.data.objects["body_base"], contour
    )
    tip = finger(collection, center, ac, z, query, panel, threads)
    shot(scene, center)
    scene.frame_set(1014)
    print("CONTACT", center, ac, z, tip.location, flush=True)
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    tip.select_set(True)
    bpy.context.view_layer.objects.active = tip
    scene.render.filepath = "//frames/"
    bpy.ops.wm.save_as_mainfile(
        filepath=str(folder / "WhiteStocking_MIZI-Flexora.blend"), compress=True
    )
    frames = range(49, 81) if args[2:] == ["all"] else map(int, args[2:] or ["66"])
    for f in frames:
        if not 49 <= f <= 80:
            raise ValueError("The finger shot runs from 49 to 80.")
        scene.frame_set(948 + f)
        scene.render.filepath = str(folder / f"{f:03d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
