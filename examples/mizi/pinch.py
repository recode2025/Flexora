# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit two rounded wooden spreaders to the raised fabric in the MIZI shot.
The grips drive the simulation. The spreaders follow the simulated fold.
"""

from math import pi
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector

from shot_mesh import animate, loft, mesh
from dowel import dowel

from bake import extract
from fit import cartesian, ease, polar, take
from ladder import layout, spread_load


def material(name, color, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    return mat


def caught_wales(collection, first, coords, rods, radius, material):
    """Draw the short lifted runs between the fold and each round tip."""
    # Interpolate anchors in material space, keeping both ends of every
    # strand attached to the moving fold as it splits and recoils.
    x, y, z = coords[0].T
    curves = []
    n = 26
    j = np.arange(n)
    drift = (j + 0.23 * np.sin(3.7 * j)) / (n - 1)
    for _, side, _, poses in rods:
        anchors = []
        for sign in (1, -1):
            u = 0.095 + side * (
                0.003 + 0.010 * drift + 0.001 * np.sin(4 * drift + sign)
            )
            h = 0.224 + sign * (
                0.011 + 0.010 * (1 - drift) + 0.003 * np.cos(3.2 * j + side)
            )
            d = (x[None, :] - u[:, None]) ** 2 + (z[None, :] - h[:, None]) ** 2
            w = np.exp(-d / 0.003**2) * (y > 0.234)
            w /= w.sum(axis=1, keepdims=True)
            anchors.append(np.einsum("ij,fjk->fik", w, coords))
        for f, (center, axis) in enumerate(poses, 1):
            if not 9 <= f <= 32:
                continue
            axis = np.array(axis)
            center = np.array(center)
            up = np.cross(axis, [0, 1, 0]) * side
            up /= np.linalg.norm(up)
            front = np.cross(up, axis) * side
            hold = ease(f, 8, 14) * (1 - ease(f, 30, 32.5))
            # Gather around the cap. Strands slide toward its crown on release.
            axial = radius * (
                -0.96 + hold * (0.29 + 0.72 * drift) + 0.015 * np.cos(12 * drift)
            )
            cap = center + axial[:, None] * axis
            r = np.sqrt((radius + 0.000115) ** 2 - np.minimum(axial, 0) ** 2)
            a, b = [p[f - 1] for p in anchors]

            def tangent(p, sign):
                q = p - cap
                vertical = (q @ up) * sign
                depth = q @ front
                target = r - np.minimum(axial, 0) * (q @ axis) / r
                angle = np.arctan2(depth, vertical) + np.arccos(
                    np.clip(target / np.hypot(depth, vertical), -1, 1)
                )
                return np.clip(angle, -0.94, 1.17)

            angle = np.linspace(tangent(a, 1), pi - tangent(b, -1), 42, axis=1)
            arc = cap[:, None, :] + r[:, None, None] * (
                np.sin(angle[..., None]) * front + np.cos(angle[..., None]) * up
            )
            # Blend the fans of fine threads into the visible weave.
            start = np.linspace(a, arc[:, 0], 10, endpoint=False, axis=1)
            end = np.linspace(b, arc[:, -1], 10, endpoint=False, axis=1)
            path = np.concatenate((start, arc, end[:, ::-1]), axis=1)
            curves.append(path)
    steps = curves[0].shape[1]
    lines = (
        np.array(curves)
        .reshape(2, 24, n, steps, 3)
        .transpose(1, 0, 2, 3, 4)
        .reshape(24, 2 * n, steps, 3)
    )
    tangent = np.gradient(lines, axis=2)
    normal = np.cross(tangent, [0, 1, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-9)
    across = np.cross(normal, tangent)
    across /= np.maximum(np.linalg.norm(across, axis=-1, keepdims=True), 1e-9)
    phase = np.arange(6) * pi / 3
    rings = normal[:, :, :, None, :] * np.cos(phase[:, None]) + across[
        :, :, :, None, :
    ] * np.sin(phase[:, None])
    width = np.tile(0.000036 + 0.000012 * np.sin(4.3 * j), 2)
    f = np.arange(9, 33)
    strength = ease(f, 8.8, 15) * (1 - ease(f, 30, 32.3))
    taper = np.linspace(0, 1, 11)[:-1] ** 1.25
    profile = np.r_[taper, np.ones(steps - 20), taper[::-1]]
    pts = (
        lines[:, :, :, None, :]
        + rings
        * (strength[:, None] * width)[..., None, None, None]
        * profile[:, None, None]
    )
    faces = np.array(loft(steps, 6))[None, :, :] + np.arange(2 * n)[:, None, None] * (
        steps * 6
    )
    pts = pts.reshape(24, -1, 3)
    loops = mesh(
        collection,
        "Flexora · Caught wales",
        pts[0],
        faces.reshape(-1, 4).tolist(),
        material,
    )
    loops.visible_shadow = False
    animate(loops, pts, first + 8)
    for f, hidden in [(8, True), (9, False), (33, True)]:
        loops.hide_render = loops.hide_viewport = hidden
        for name in ("hide_render", "hide_viewport"):
            loops.keyframe_insert(name, frame=first + f - 1)


def spread(collection, first, coords, body, patch, yarn, contact):
    """Follow the two simulated grip regions with rounded beech spreaders."""
    radius = 0.0056
    scene = bpy.context.scene
    x, y, z = coords[0].T
    rods = []
    for side, label in ((1, "L"), (-1, "R")):
        # Average a material neighbourhood, including both copies of split
        # vertices. Do not re-pick the closest grips after the mesh stretches.
        core = (np.hypot(x - 0.095 - side * 0.010, z - 0.224) < 0.0045) & (y > 0.234)
        path = coords[:, core].mean(axis=1)
        rod = dowel(collection, radius, "Flexora · Spreader." + label)
        rods.append((rod, side, path, []))

    for f in range(1, 49):
        scene.frame_set(first + f - 1)
        if 9 <= f <= 31:
            deps = bpy.context.evaluated_depsgraph_get()
            cloth = BVHTree.FromObject(patch, deps)
            threads = BVHTree.FromObject(yarn, deps)
        for index, (rod, side, path, poses) in enumerate(rods):
            load = ease(f, 14, 30)
            entry = 1 - ease(f, 1, 9)
            release = ease(f, 31, 40)
            along = Vector(
                (side * (0.62 + 0.31 * load), 0.66, -0.65 + 0.35 * load + side * 0.06)
            ).normalized()
            rod.rotation_euler = along.to_track_quat("X", "Z").to_euler()
            center = Vector(path[min(max(f, 8), 31) - 1])
            center.z -= 0.0015
            center.x += side * (entry * 0.099 + release * 0.092)
            if 9 <= f <= 31:
                # Slide the rounded tip onto the outermost material. Use
                # separate clearance tests for the knit, free strands and calf.
                center.y = 0.320
                for _ in range(24):
                    gap = (
                        min(s.find_nearest(center)[3] for s in (cloth, threads, body))
                        - radius
                    )
                    if gap < 0.00010:
                        break
                    center.y -= gap - 0.00008
                    if center.y < 0.245:
                        raise ValueError(f"Missed the folded surface in frame {f}")
            else:
                center.y = (
                    0.268 + 0.026 * entry
                    if f < 9
                    else path[30, 1] + 0.008 + 0.026 * release
                )
            poses.append((center.copy(), along))
            reaction = contact.force[f - 1, index]
            rod["force_N"] = float(np.linalg.norm(reaction))
            rod["broken"] = int(contact.broken[f - 1].sum())
            counts = contact.broken[f - 1].sum(axis=1)
            for col, count in enumerate(counts):
                rod[f"broken_{col}"] = int(count)
                rod.keyframe_insert(data_path=f'["broken_{col}"]', frame=first + f - 1)
            for name in ("force_N", "broken"):
                rod.keyframe_insert(data_path=f'["{name}"]', frame=first + f - 1)
            rod.location = center
            for key in ("location", "rotation_euler"):
                rod.keyframe_insert(key, frame=first + f - 1)
    caught_wales(collection, first, coords, rods, radius, yarn.data.materials[0])
    scene.frame_set(first + 47)


def gauze(mat, obj, rest):
    """Follow the original knit on a thinning, translucent lifted layer."""
    x, y, z = rest.T
    # Track the columns in material space. The folds change the physical
    # spacing of these lines. They don't slide across the lifted sheet.
    warp = (0.095 - x - 0.09 * (z - 0.224) + 0.00095) * 1000
    field = np.column_stack(
        (
            warp,
            (z - 0.224) * 1000,
            np.exp(-((warp / 43) ** 4) - ((z - 0.224) / 0.064) ** 4),
        )
    )
    attr = obj.data.attributes.new("FlexoraKnit", "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set("vector", field.astype("f").ravel())
    nt = mat.node_tree
    out = nt.nodes.get("Material Output")
    base = out.inputs["Surface"].links[0].from_socket
    x0, y0 = out.location

    def node(tag, x, y):
        item = nt.nodes.new("ShaderNode" + tag)
        item.location = (x0 + x * 205, y0 + y * 185)
        return item

    def wire(a, b):
        if isinstance(a, (int, float)):
            b.default_value = a
        else:
            nt.links.new(a, b)

    def op(kind, a, b, x, y):
        m = node("Math", x, y)
        m.operation = kind
        wire(a, m.inputs[0])
        if b is not None:
            wire(b, m.inputs[1])
        return m.outputs[0]

    ref = node("Attribute", 0, -2)
    ref.attribute_name = "FlexoraKnit"
    sep = node("SeparateXYZ", 1, -2)
    wire(ref.outputs["Vector"], sep.inputs[0])
    u, v, mask = sep.outputs

    def bands(axis, freq, x, y):
        wave = op("MULTIPLY", axis, freq, x, y)
        wave = op("SINE", wave, None, x + 1, y)
        wave = op("ABSOLUTE", wave, None, x + 2, y)
        return op("POWER", wave, 10, x + 3, y)

    warp = bands(u, 4.9, 2, -2)
    weft = bands(v, 7.5, 2, -4)
    veil = op("MULTIPLY", warp, 0.27, 6, -2)
    veil = op("ADD", veil, op("MULTIPLY", weft, 0.22, 6, -4), 7, -3)
    veil = op("SUBTRACT", 0.99, veil, 8, -3)
    veil = op("MULTIPLY", mask, veil, 9, -3)
    path = node("LightPath", 9, -5)
    shadow = op("MULTIPLY", path.outputs["Is Shadow Ray"], 1.0, 10, -5)
    veil = op("MAXIMUM", veil, shadow, 11, -3)
    clear = node("BsdfTransparent", 11, -1)
    mix = node("MixShader", 12, 0)
    wire(veil, mix.inputs[0])
    wire(base, mix.inputs[1])
    wire(clear.outputs[0], mix.inputs[2])
    wire(mix.outputs[0], out.inputs["Surface"])
    out.location = (x0 + 13 * 205, y0)


def dragged_loops(rest, triangles, coords):
    """Sample fine wales from the unsplit material onto the animated fold."""
    # Coordinates in the front-facing portion of the source calf, in metres.
    # Split vertices use the corresponding triangle's copy automatically.
    paths, diameters = [], []
    t = np.linspace(0, 1, 13)
    for side in (-1, 1):
        for i, offset in enumerate(
            (1.1, 2.4, 3.15, 4.0, 6, 6.5, 9.5, 11, 11.65, 15.5, 17, 20)
        ):
            z = 0.225 + (t - 0.5) * (0.070 - 0.016 * np.sin(i * 3.2 + side))
            x = 0.096 - 0.071 * (z - 0.222) + side * offset * 0.001
            paths.append(np.stack((x, z), axis=1))
            diameters.append((0.158, 0.118, 0.052, 0.082, 0.130, 0.075)[i % 6])
    # Fine courses on the stretched, leading side of the fold.
    for i in range(57):
        z = 0.219 + ((i - 28) * 0.00055 + 0.00006 * np.sin(2.4 * i)) * (1 - 0.16 * t)
        x = 0.096 - 0.071 * (z - 0.222) + 0.0012 + 0.0218 * t
        paths.append(np.stack((x, z), axis=1))
        diameters.append(0.046 + 0.014 * np.sin(i * 5.132))
    paths = np.array(paths).reshape(-1, 2)
    tree = BVHTree.FromPolygons(rest.tolist(), triangles.tolist(), all_triangles=True)
    tri_idx = [tree.ray_cast((x, 0.32, z), (0, -1, 0), 0.115)[2] for x, z in paths]
    if None in tri_idx:
        raise ValueError("Expected the front of the MIZI stocking at this pose.")
    faces = triangles[tri_idx]
    support = rest[faces][:, :, [0, 2]]
    basis = np.concatenate([support, np.ones((*support.shape[:2], 1))], axis=2)
    target = np.column_stack([paths, np.ones(len(paths))])
    weights = np.linalg.solve(basis.transpose(0, 2, 1), target[..., None])[..., 0]
    strands = np.einsum("fijk,ij->fik", coords[:, faces], weights).reshape(
        48, -1, 13, 3
    )
    # The small offset keeps the yarn on the surface of the smoothed fold.
    strands[..., 1] += 0.00021
    visible = (np.arange(1, 49) >= 18) & (np.arange(1, 49) < 36)
    widths = np.array(diameters)
    return strands, np.tile(visible[:, None], (1, len(widths))), widths


def insert(path, first):
    data, cloth, yarns = take(path)
    contact = spread_load(data)
    # Move the tips AND the entrained local knit with the elastic recoil.
    # The global NeDO result and its material indices remain unchanged.
    recoil = (contact.tips - data["grips"])[:, :, [0, 2, 1]] * [-1, 1, 1]
    points, normals, quads, uv, colors = extract()
    source = data["original"]
    if not np.allclose(
        (points + 0.0024 * normals)[source], data["vertices"], atol=1.0e-6
    ):
        raise ValueError(
            "Rebake with the matching pose, file version and zero refinement."
        )
    collection = bpy.data.collections.new("Flexora · Spread")
    bpy.context.scene.collection.children.link(collection)
    surface = BVHTree.FromPolygons(points.tolist(), quads)

    def lift(positions, thread=False):
        theta, r, z = polar(positions)
        body = np.array(
            [
                surface.ray_cast(
                    (0.095, 0.228, float(h)), (-np.sin(a), np.cos(a), 0.0), 0.11
                )[3]
                or 0.036
                for a, h in zip(theta.flat, z.flat)
            ]
        ).reshape(z.shape)
        f = np.arange(1, 49)[:, None]
        grip = ease(f, 8, 10) * (1 - ease(f, 31, 36))
        zone = (1 - ease(abs(theta), 0.83, 1.13)) * (
            1 - ease(abs(z - 0.224), 0.034, 0.053)
        )
        # Sharpen the fold where the two rods catch the fabric. Keep the spread and
        # the sides of the split tied to the simulated positions.
        dz = z - 0.225 + np.sign(-theta) * 0.005 * ease(f, 16, 29)
        ridge = np.exp(-np.square(dz / 0.006))
        pleat = 0.15 + 0.85 * np.exp(-np.square(dz / 0.010))
        weight = 1 - ease(f, 16, 25)
        height = (
            ((r - body - 0.0024) * (1 + (pleat - 1) * weight) + 0.0055 * ridge * weight)
            * zone
            * grip
        )

        h = np.maximum(height, 0) + (0.00018 if thread else -0.00052)
        # Submerge the margin into the underlying stocking. At either end the
        # material mask alone carries the tear on the fitted surface.
        if thread:
            h -= 0.0015 * (1 - grip)
            # The dropped curls lower down the calf stay attached. Blend
            # them into the fitted coverage before the pulled region ends.
            base = ease(z, 0.215, 0.223)
            h = h * base - 0.001 * (1 - base)
        else:
            # As the fold loses height, settle the transparent backing first.
            # Otherwise its outer edge would occlude part of the attached run.
            # Come flush with the calf by the time the rods engage at frame 9.
            h -= 0.0038 * (1 - ease(f, 8, 9) + ease(f, 31, 36))
            # The backing only rises under the raised fold. Keep the
            # lower, running courses visible on the original fitted knit.
            h -= 0.006 * (1 - ease(z, 0.200, 0.211)) * ease(f, 17, 22)
        out = cartesian(theta, body + h, z)
        # The left grip leads the pull. Amplify the raised part into a tapered
        # veil beyond the silhouette. Both the dowels and yarn follow this map.
        load = ease(f, 16, 28) * grip * ease(height, 0.002, 0.013)
        pull = ease(-theta, 0.355, 0.625) * (1 - ease(-theta, 0.83, 1.07)) * load
        if thread:
            # Keep tension along the leading edge without splaying the ladder
            # as far as the loose outer fold between the rods.
            pull = 0.75 * ease(-theta, 0.0, 0.66) * load * base
        pull *= np.exp(-(((z - 0.218) / 0.016) ** 2))
        out[:, :, 0] += 0.025 * pull
        out[:, :, 1] += 0.008 * pull
        out[:, :, 2] -= 0.0035 * pull
        # Ease the opposite fold past the calf outline too. The right
        # grip trails the left and lifts slightly higher on the calf.
        right = ease(theta, 0.285, 0.49) * (1 - ease(theta, 0.71, 0.99)) * load
        right *= np.exp(-(((z - 0.230) / 0.014) ** 2))
        out[:, :, 0] -= 0.014 * right
        out[:, :, 1] += 0.0035 * right
        out[:, :, 2] += 0.001 * right
        # Compact support around each contact, fading into the fixed cuff.
        for index, side in enumerate((1, -1)):
            blend = ease(-side * theta, 0.05, 0.33) * zone * grip
            blend *= np.exp(-(((z - 0.224) / 0.024) ** 2))
            out += blend[..., None] * recoil[:, index, None, :]
        return out

    theta, _, z = polar(data["vertices"])
    active = (np.abs(theta) < 1.34) & (np.abs(z - 0.224) < 0.064)
    faces = data["faces"]
    faces = faces[np.all(active[faces], axis=1)]
    selected, remap = np.unique(faces.ravel(), return_inverse=True)
    remap = remap.reshape(-1, 3)
    coords = lift(cloth[:, selected])
    mat = bpy.data.materials["StockingWhite"].copy()
    mat.name = "StockingWhite · Fold"
    obj = mesh(collection, "Fold", coords[0], remap.tolist(), mat)
    idx = source[selected]
    uv_map = np.zeros((len(points), 2), "f")
    uv_map[np.ravel(quads)] = uv
    uv_layer = obj.data.uv_layers.new(name="UVMap")
    uv_layer.data.foreach_set("uv", uv_map[idx[remap]].ravel())
    for name, color in colors.items():
        layer = obj.data.color_attributes.new(name, "FLOAT_COLOR", "POINT")
        layer.data.foreach_set("color", np.asarray(color, "f")[idx].ravel())
    gauze(mat, obj, data["vertices"][selected])
    animate(obj, coords, first)
    weld = obj.modifiers.new("Unsplit vertices", "WELD")
    weld.merge_threshold = 0.00002
    sub = obj.modifiers.new("Fold smoothing", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1

    _, paths, active, widths = layout(data, yarns)
    tracks = lift(paths.reshape(48, -1, 3), True).reshape(paths.shape)
    ribs, growing, sizes = dragged_loops(data["vertices"][selected], remap, coords)
    # Soften the direction changes at the inserted wales. Taper each
    # end into the weave and grow the highlight only as load increases.
    ribs[:, :, 1:-1, :] = (
        0.16 * ribs[:, :, :-2, :]
        + 0.68 * ribs[:, :, 1:-1, :]
        + 0.16 * ribs[:, :, 2:, :]
    )
    tracks = np.concatenate([tracks, ribs], axis=1)
    active = np.column_stack([active, growing])
    widths = np.r_[widths, sizes]
    n_steps = 25
    q = np.linspace(0, 12, n_steps)
    j = np.minimum(11, np.floor(q).astype(int))
    u = (q - j)[None, None, :, None]
    p0, p1, p2, p3 = [tracks[:, :, np.clip(j + k, 0, 12)] for k in (-1, 0, 1, 2)]
    tracks = p1 + u * (
        0.5 * (p2 - p0)
        + u
        * (p0 - 2.5 * p1 + 2 * p2 - 0.5 * p3 + u * (1.5 * (p1 - p2) + 0.5 * (p3 - p0)))
    )
    # Orient cross sections to the local tangent, even on curled ends.
    tangent = np.gradient(tracks, axis=2)
    side = np.cross(tangent, np.array([0.0, 1.0, 0.0]))
    side /= np.maximum(1e-9, np.linalg.norm(side, axis=-1, keepdims=True))
    normal = np.cross(side, tangent)
    normal /= np.maximum(1e-9, np.linalg.norm(normal, axis=-1, keepdims=True))
    angle = np.arange(6) * pi / 3
    unit = (
        side[:, :, :, None, :] * np.cos(angle)[:, None]
        + normal[:, :, :, None, :] * np.sin(angle)[:, None]
    )
    rad = np.broadcast_to(0.0005 * widths[None, :, None], tracks.shape[:3]).copy()
    f = np.arange(1, 49)
    strength = ease(f, 17, 25) * (1 - ease(f, 32, 36))
    radius_ramp = np.sin(q * pi / 12).clip(0, 1) ** 0.6
    rad[:, -len(sizes) :] *= strength[:, None, None] * radius_ramp[None, None, :]
    pos = tracks[:, :, :, None, :] + rad[:, :, :, None, None] * unit
    pos[~active] = tracks[:, :, 0, :][~active][:, None, None, :]
    pos = pos.reshape(48, -1, 3)
    faces = np.array(loft(n_steps, 6))[None, :, :] + np.arange(len(widths))[
        :, None, None
    ] * (6 * n_steps)
    yarn = material("Filaments", (0.92, 0.89, 0.83), 0.38)
    yarn_shader = yarn.node_tree.nodes["Principled BSDF"]
    yarn_shader.inputs["Emission Color"].default_value = (1.0, 0.97, 0.92, 1)
    yarn_shader.inputs["Emission Strength"].default_value = 0.25
    run = mesh(collection, "Filaments", pos[0], faces.reshape(-1, 4).tolist(), yarn)
    animate(run, pos, first)
    for ob in (run, obj):
        for frame, away in [(1, True), (6, False), (37, True)]:
            ob.hide_render = away
            ob.hide_viewport = away
            for name in ("hide_render", "hide_viewport"):
                ob.keyframe_insert(name, frame=first + frame - 1)
    spread(collection, first, coords, surface, obj, run, contact)
