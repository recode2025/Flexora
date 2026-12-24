# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the visible fingertip gestures and raised fabric in the MIZI shot.
The grips drive the simulation. The digits follow it, with no second collision pass.
"""

from math import pi
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from bake import extract
from fit import cartesian, ease, polar, take
from ladder import layout


def material(name, color, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    return mat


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


def pads(cloth, side):
    x, y, z = cloth[0].T
    core = (np.hypot(x - 0.095 - side * 0.016, z - 0.224) < 0.005) & (y > 0.234)
    center = cloth[:, core].mean(axis=1)
    center[:, 1] = cloth[:, core, 1].max(axis=1)
    center[31:] = center[30]
    return center


def digit(collection, first, tip, side, index, materials):
    # Longitudinal section of the distal, middle and proximal phalanges in mm.
    # Radius changes at the creases. The thumb has two phalanges and a wider pad.
    profile = np.array(
        [
            [-7, 1, 8, 0.06, 0.06],
            [-6.8, 1, 8, 1.9, 1.7],
            [-6, 1, 8, 3.6, 3.4],
            [-4, 0.5, 7.8, 5.05, 5.45],
            [-2, 0.2, 7.6, 5.8, 6.65],
            [1, 0, 7.6, 6.35, 7.24],
            [4, 0.16, 7.8, 6.55, 7.35],
            [7, 0.55, 8.4, 6.63, 7.12],
            [11, 1.6, 10, 6.66, 6.86],
            [14, 2.55, 11.7, 6.64, 6.9],
            [15.6, 3.1, 12.5, 6.45, 6.86],
            [16.5, 3.4, 13, 6.83, 7.28],
            [19.5, 4.5, 14.7, 7.16, 7.63],
            [22, 5.4, 16, 7.10, 7.52],
            [25, 6.6, 17.35, 7.04, 7.24],
            [30, 8.3, 19.45, 7.22, 7.47],
            [36, 10.4, 21.65, 7.37, 7.5],
            [40, 12, 22.65, 7.36, 7.45],
            [41, 12.4, 22.75, 7.05, 7.12],
            [42, 12.8, 22.95, 7.6, 7.8],
            [46, 14, 23.3, 8.15, 8.39],
            [51, 15.6, 22.5, 8.12, 8.44],
            [60, 19, 20.6, 8.24, 8.65],
            [72, 25, 17, 8.55, 9.1],
            [82, 31, 12, 9, 10],
            [92, 35, 8, 12.5, 14],
            [103, 41, 7, 17, 20],
            [150, 65, 8, 21, 28],
        ]
    )
    sign = 1 if index else -1
    if not index:
        profile[:, :] *= [1.16, 1.48, 1.20, 1.31, 1.12]
        profile[:, 2] -= np.maximum(0, profile[:, 0] - 25) * 0.21
        profile[:, 2] = np.maximum(profile[:, 2], 8.5)
        profile[:, 3:] += np.clip((profile[:, 0:1] - 37) * 0.28, 0, 11)
    profile[:, 3:] *= [1.12, 1.09]
    profile[:, 2] += 0.21
    # Soften the transition across the interphalangeal joints.
    for k in (10, 18):
        profile[k, 3:] = 0.5 * (profile[k - 1, 3:] + profile[k + 1, 3:]) - 0.08
    profile[:, 2] -= np.minimum(4.3, np.maximum(0, profile[:, 0] - 9) * 0.11)

    # Cubic interpolation keeps the silhouette rounded without a subdivision
    # modifier changing the position of the nail bed.
    def sample(u, angle, extra=0):
        i = np.clip(np.searchsorted(profile[:, 0], u) - 1, 0, len(profile) - 2)
        x1, x2 = profile[i, 0], profile[i + 1, 0]
        t = ((u - x1) / (x2 - x1))[..., None]
        p0, p1, p2, p3 = (
            profile[np.clip(i + k, 0, len(profile) - 1)] for k in (-1, 0, 1, 2)
        )
        m1 = (p2 - p0) * (p2 - p1)[..., :1] / (p2 - p0)[..., :1]
        m2 = (p3 - p1) * (p2 - p1)[..., :1] / (p3 - p1)[..., :1]
        q = p1 + (p2 - p1) * t * t * (3 - 2 * t) + t * (1 - t) * ((1 - t) * m1 - t * m2)
        _, y, z, ry, rz = np.moveaxis(q, -1, 0)
        return np.stack(
            (
                u,
                y + (ry + extra) * np.cos(angle),
                sign * (z + (rz + extra) * np.sin(angle)),
            ),
            -1,
        )

    curve = np.linspace(profile[:-1, 0], profile[1:, 0], 6, endpoint=False).T.ravel()
    u, angle = np.meshgrid(curve, np.arange(48) * 2 * pi / 48, indexing="ij")
    pts = sample(u, angle)
    faces = loft(*u.shape, flip=side * sign < 0)
    faces.append(list(range(48))[:: -side * sign])
    # Rounded, curved nail with a small free edge.
    r, phi = np.meshgrid(
        np.array(
            [
                0.001,
                0.25,
                0.5,
                0.65,
                0.72,
                0.76,
                0.8,
                0.85,
                0.88,
                0.91,
                0.94,
                0.97,
                0.985,
                1,
            ]
        ),
        np.arange(96) * 2 * pi / 96,
        indexing="ij",
    )

    def oval(a):
        return np.sign(a) * abs(a) ** 0.71

    nx = r * oval(np.cos(phi))
    ny = r * oval(np.sin(phi))
    u_nail = (1.05 + 6.7 * nx) * (1 if index else 1.16)
    angle_nail = (0.98 if index else 0.68) + ny * 0.68
    nail = sample(
        u_nail, angle_nail, 0.12 + 0.32 * (1 - r**2) - 0.22 * ease(r, 0.96, 1)
    )
    nf = np.array(loft(*r.shape, flip=side * sign > 0, wrap=True))
    start = pts.size // 3
    geom = np.vstack((pts.reshape(-1, 3), nail.reshape(-1, 3)))
    label = ("Index" if index else "Thumb") + (".L" if side == 1 else ".R")
    obj = mesh(
        collection, label, geom * 0.001, faces + (nf + start).tolist(), materials[0]
    )
    for mat in materials[1:]:
        obj.data.materials.append(mat)
    obj.data.polygons.foreach_set(
        "material_index", np.r_[np.zeros(len(faces), "i"), np.ones(len(nf), "i")]
    )
    # A little colour at the fingertip and in the flexion creases.
    v = geom[:, 0]
    pink = 0.24 * np.exp(-(((v - 1) / 10) ** 2))
    for k in [15.55, 41] if index else [18]:
        pink += 0.09 * np.exp(-(((v - k) / 0.68) ** 2))
    col = np.array([0.64, 0.35, 0.265, 1]) - pink[:, None] * [0.22, 0.42, 0.26, 0]
    edge = ease(-nx.ravel() - 0.13 * ny.ravel() ** 2, 0.74, 0.85)
    col[start:] = np.array([0.73, 0.384, 0.34, 1]) + edge[:, None] * [
        0.08,
        0.226,
        0.164,
        0,
    ]
    obj.data.color_attributes.new("Blush", "FLOAT_COLOR", "POINT").data.foreach_set(
        "color", col.astype("f").ravel()
    )
    for i, anchor in enumerate(tip):
        f = i + 1
        enter = 1 - ease(f, 1, 8)
        leaving = ease(f, 35, 44)
        open_pad = 1 - ease(f, 4, 10) + ease(f, 31, 37)
        obj.location = (
            anchor[0] + side * (0.152 * enter + 0.099 * leaving),
            anchor[1]
            + 0.0002
            + 0.007 * open_pad
            + 0.018 * leaving
            + 0.004 * ease(f, 9, 16) * (1 - ease(f, 16, 25)),
            anchor[2] + sign * (0.009 * open_pad + 0.013 * leaving),
        )
        obj.scale = (side, 1, 1)
        obj.rotation_euler = (
            -0.16 * side,
            -side * sign * (0.02 + 0.12 * open_pad),
            side * (0.035 - 0.09 * leaving),
        )
        for prop in ("location", "rotation_euler"):
            obj.keyframe_insert(prop, frame=first + i)
    return obj


def hands(collection, first, cloth):
    skin = material("Fingertips", (0.64, 0.35, 0.265), 0.51)
    tree = skin.node_tree
    color = tree.nodes.new("ShaderNodeVertexColor")
    color.layer_name = "Blush"
    color.location = (-520, 260)
    shader = tree.nodes["Principled BSDF"]
    tree.links.new(color.outputs[0], shader.inputs["Base Color"])
    shader.inputs["Subsurface Weight"].default_value = 0.08
    shader.inputs["Subsurface Scale"].default_value = 0.0012
    nail = skin.copy()
    nail.name = "Nail"
    gloss = nail.node_tree.nodes["Principled BSDF"]
    gloss.inputs["Roughness"].default_value = 0.295
    gloss.inputs["Coat Weight"].default_value = 0.24
    mats = [skin, nail]
    # Feather the finger shadows under the source scene's directional sun.
    for mat in mats:
        nt = mat.node_tree
        path = nt.nodes.new("ShaderNodeLightPath")
        strength = nt.nodes.new("ShaderNodeMath")
        strength.operation = "MULTIPLY"
        strength.inputs[1].default_value = 0.68
        shade = nt.nodes.new("ShaderNodeMixShader")
        clear = nt.nodes.new("ShaderNodeBsdfTransparent")
        nt.links.new(path.outputs["Is Shadow Ray"], strength.inputs[0])
        nt.links.new(strength.outputs[0], shade.inputs[0])
        nt.links.new(nt.nodes["Principled BSDF"].outputs[0], shade.inputs[1])
        nt.links.new(clear.outputs[0], shade.inputs[2])
        nt.links.new(shade.outputs[0], nt.nodes["Material Output"].inputs[0])
        for n, xy in [
            (path, (-510, 670)),
            (strength, (-260, 670)),
            (clear, (40, 680)),
            (shade, (350, 480)),
            (nt.nodes["Material Output"], (580, 480)),
        ]:
            n.location = xy

    return [
        digit(collection, first, pads(cloth, side), side, index, mats)
        for side in (1, -1)
        for index in (True, False)
    ]


def fit_pads(digits, first, body, patch):
    """Place each visible pad against the evaluated fold without moving the leg.
    This is one-way contact for the shot, independent of the solver's two grips.
    """
    scene = bpy.context.scene
    samples = [
        np.array([v.co[:] for v in ob.data.vertices if v.co.x < 0.019]) for ob in digits
    ]

    def front(vertices, surface):
        shift = -0.02
        for x, y, z in vertices.tolist():
            hit = surface.ray_cast((x, 0.335, z), (0, -1, 0), 0.128)[0]
            if hit is not None:
                shift = max(shift, hit.y - y)
        return shift

    for f in range(7, 33):
        scene.frame_set(first + f - 1)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        fold = BVHTree.FromObject(patch, depsgraph)
        for ob, verts in zip(digits, samples):
            mat = np.array(ob.matrix_world)
            v = verts @ mat[:3, :3].T + mat[:3, 3]
            # The patch has zero thickness. Allow 0.25 mm of pad compression
            # there, but keep a separate positive margin to the underlying body.
            clearance = front(v, body) + 0.00018
            contact = front(v, fold) - 0.00025
            if f in (7, 32):
                contact = max(contact + 0.0016, 0)
            elif f == 8:
                contact = max(contact, 0)
            ob.location.y += max(clearance, contact)
            ob.keyframe_insert("location", frame=first + f - 1)
    scene.frame_set(996)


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
    points, normals, quads, uv, colors = extract()
    source = data["original"]
    if not np.allclose(
        (points + 0.0024 * normals)[source], data["vertices"], atol=1.0e-6
    ):
        raise ValueError(
            "Rebake with the matching pose, file version and zero refinement."
        )
    collection = bpy.data.collections.new("Flexora · Pinch")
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
        # Sharpen the fold where the two pads meet. Keep the spread and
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
            # Come flush with the calf by the time the pads meet at frame 9.
            h -= 0.0038 * (1 - ease(f, 8, 9) + ease(f, 31, 36))
            # The backing only rises under the pinched fold. Keep the
            # lower, running courses visible on the original fitted knit.
            h -= 0.006 * (1 - ease(z, 0.200, 0.211)) * ease(f, 17, 22)
        out = cartesian(theta, body + h, z)
        # The left grip leads the pull. Amplify the raised part into a tapered
        # veil beyond the silhouette. Both the jaws and yarn follow this map.
        load = ease(f, 16, 28) * grip * ease(height, 0.002, 0.013)
        pull = ease(-theta, 0.355, 0.625) * (1 - ease(-theta, 0.83, 1.07)) * load
        if thread:
            # Keep tension along the leading edge without splaying the ladder
            # as far as the loose outer fold between the fingers.
            pull = 0.75 * ease(-theta, 0.0, 0.66) * load * base
        pull *= np.exp(-(((z - 0.218) / 0.016) ** 2))
        out[:, :, 0] += 0.025 * pull
        out[:, :, 1] += 0.008 * pull
        out[:, :, 2] -= 0.0035 * pull
        return out

    theta, _, z = polar(data["vertices"])
    active = (np.abs(theta) < 1.34) & (np.abs(z - 0.224) < 0.064)
    faces = data["faces"]
    faces = faces[np.all(active[faces], axis=1)]
    selected, remap = np.unique(faces.ravel(), return_inverse=True)
    remap = remap.reshape(-1, 3)
    coords = lift(cloth[:, selected])
    digits = hands(collection, first, coords)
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
    fit_pads(digits, first, surface, obj)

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
