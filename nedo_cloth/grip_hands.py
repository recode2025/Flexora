"""Articulated gloves for the hand-tear demo. Local origin is the pinch point."""

import math

import bpy
from mathutils import Vector


# Each row gives the section indices of the centreline and the capsule
# radii in mm. Stop at the centre of the rounded tip, not its outer surface.
_JOINTS = {
    0: ((1, 3, 5, 7, 9, 10), (16.5, 13., 11.9, 11., 11.)),
    1: ((1, 3, 5, 7, 9, 11, 12), (14., 12., 11., 9.8, 8.4, 8.4)),
    2: ((0, 2, 4, 6, 8), (10., 9.6, 9., 8.6)),
    3: ((0, 2, 4, 6, 8), (9.5, 9., 8.5, 8.1)),
    4: ((0, 2, 4, 5, 7), (8.2, 7.8, 7.1, 6.9)),
}


def _materials():
    palette = (
        ("NeDO • Slate knit", (.108, .150, .185), .74),
        ("NeDO • Gripper", (.048, .069, .090), .65),
        ("NeDO • Welts", (.182, .228, .261), .72),
        ("NeDO • Rib cuff", (.032, .055, .078), .78),
        ("NeDO • Sleeve", (.066, .088, .111), .82),
        ("NeDO • Edging", (.058, .084, .106), .69),
    )
    for name, rgb, rough in palette:
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.diffuse_color = (*rgb, 1.)
            mat.use_nodes = True
            nodes, links = mat.node_tree.nodes, mat.node_tree.links
            # New datablock names may be translated by Blender.
            shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
            shader.inputs["Base Color"].default_value = mat.diffuse_color
            shader.inputs["Roughness"].default_value = rough
            sheen = shader.inputs.get("Sheen Weight") or shader.inputs.get("Sheen")
            if sheen is not None:
                sheen.default_value = .16
            if rough < .75:
                # Generated coordinates follow the rest pose as the pads close.
                grain = nodes.new("ShaderNodeTexNoise")
                grain.location = (-650, 0)
                grain.inputs["Scale"].default_value = 185.
                grain.inputs["Detail"].default_value = 1.
                bump = nodes.new("ShaderNodeBump")
                bump.location = (-400, 0)
                bump.inputs["Strength"].default_value = .18
                bump.inputs["Distance"].default_value = .00017
                links.new(grain.outputs["Fac"], bump.inputs["Height"])
                links.new(bump.outputs["Normal"], shader.inputs["Normal"])
        yield mat


def _smooth(points, steps):
    """Sample the swept section centres and radii using the same spline."""
    samples = []
    for i in range(len(points) - 1):
        controls = (points[max(0, i-1)], points[i], points[i+1],
                    points[min(len(points)-1, i+2)])
        for j in range(steps):
            t = j / steps
            samples.append(tuple(b + .5 * t * (c - a + t * (2*a - 5*b + 4*c - d
                                  + t * (3*(b - c) + d - a))) for a, b, c, d in zip(*controls)))
    return samples + points[-1:]


class _Glove:
    """Keep the two poses topologically identical for a single shape key."""

    def __init__(self, side, opened):
        self.side = side
        self.opened = opened
        self.xyz, self.faces, self.slots = [], [], []
        self.capsules = []

    def _face(self, ids, material):
        if self.opened:
            return
        self.faces.append(ids if self.side > 0 else ids[::-1])
        self.slots.append(material)

    def loft(self, profile, mat=0, count=20, steps=3, creases=(), piping=False, ribbed=False):
        # Parallel transport keeps the panel edges continuous around bent joints.
        path = _smooth(profile, steps)
        centres = [Vector(p[:3]) for p in path]
        axis = Vector((0, -1, 0))
        # Bevel each stitched welt with a few sub-millimetre strips, sharing
        # vertices with the finger. No separate curves to retessellate.
        circle = [(i, 1.) for i in range(count)]
        if piping:
            for seam in (3, count-3):
                circle[seam] = (seam, 1.024)
                for delta in (-.23, -.11, .11, .23):
                    circle.append((seam+delta, .981 if abs(delta) > .2 else 1.019))
            circle.sort()
        size = len(circle)
        previous = None
        start = len(self.xyz)
        for n, p in enumerate(path):
            v = centres[n]
            direction = (centres[min(n+steps, len(path)-1)] - centres[max(n-steps, 0)]).normalized()
            if previous is None:
                axis = (axis - axis.dot(direction) * direction).normalized()
            else:
                axis = previous.rotation_difference(direction) @ axis
            previous = direction
            other = direction.cross(axis)
            row = len(self.xyz)
            for i, (u, radius) in enumerate(circle):
                angle = math.tau * u / count
                for q, tilt, amount in creases:
                    gap = n / steps - q + tilt * math.sin(angle)
                    if abs(gap) < .55:
                        radius -= amount * math.exp(-24 * gap*gap)
                if ribbed:
                    radius += .013 if i % 4 in (1, 2) else -.013
                x, y, z = v + (axis * (math.cos(angle) * p[3])
                               + other * (math.sin(angle) * p[4])) * radius
                self.xyz.append((x * self.side * .001, y * .001, z * .001))
                if n:
                    j = (i + 1) % size
                    slot = mat((n - .5) / steps, u, count) if callable(mat) else mat
                    self._face((row-size+i, row-size+j, row+j, row+i), slot)
        self._face(tuple(reversed(range(start, start + size))), 0 if callable(mat) else mat)
        self._face(tuple(range(row, row + size)), 0 if callable(mat) else mat)

    def finger(self, digit, profile, pad, creases=()):
        indices, radii = _JOINTS[digit]
        for a, b, radius in zip(indices, indices[1:], radii):
            for i in (a, b):
                x, y, z = profile[i][:3]
                self.capsules.extend((x * self.side * .001, y * .001, z * .001))
            self.capsules.extend((radius * .001, float(digit + (5 if self.side > 0 else 0)), 0.))

        def textile(t, i, count):
            dist = abs(i + .055 - (3 if i < count/2 else count-3))
            if dist < .10:
                return 2
            if dist < .21:
                return 5
            if 3 < i < count-3:
                return 1 if t > pad else 5
            return 0
        self.loft(profile, textile, creases=creases or ((3.7, .28, .064), (6.6, -.3, .055)),
                  steps=4 if creases else 3, piping=True)

    def build(self):
        a = self.opened
        # Measurements are in mm in a right-hand coordinate system. The origin
        # lies between the pads, with the camera on the negative Y side.
        self.loft([
            (254, -83, -94, 44, 46), (213, -72, -78, 43, 45),
            (190, -67, -70, 42, 42), (181, -63, -67, 41, 41),
            (174, -61, -64, 43, 43), (168, -59, -62, 40, 40),
            (164, -57, -60, 35, 35), (157, -55, -57, 31, 32),
        ], 4, count=32, steps=5, creases=((2.8, .6, .05), (4.1, -.3, .028)))
        self.loft([
            (166, -58, -61, 36, 37), (164, -57, -60, 38, 39),
            (160, -56, -58, 37, 38), (156, -54, -57, 36, 37),
            (130, -47, -47, 30, 33), (124, -45, -45, 29, 32),
            (121, -44, -44, 29, 31), (119, -44, -43, 28, 30),
            (117, -43, -42, 25, 27),
        ], lambda t, i, n: 5 if 5 < t < 6 or 1 < t < 2 else 3, count=144, steps=1, ribbed=True)
        self.loft([
            (139, -49, -50, 21, 26), (115, -42, -40, 24, 28),
            (98, -39, -35, 25, 33), (81, -36, -23, 25, 38),
            (66, -31, -13, 21, 39), (56, -27, -10, 16, 33),
            (50, -23, -7, 10, 23), (49, -22, -5, 6, 13),
        ], lambda t, i, n: 1 if i < 4 or i >= 22 else 0,
            count=28, steps=5, creases=((1.36, .3, .052), (1.83, -.2, .031), (2.6, .7, .029)))
        # Three tucked fingers. The little finger and ring finger flex further
        # into the palm on a firm grip.
        self.finger(4, [
            (80, -30, -31, 7.4, 7.6), (68, -25, -40, 8.6, 8.9),
            (57-3*a, -23, -46, 7.9, 7.8), (51-5*a, -23, -51, 8, 8.1),
            (49-6*a, -27, -57, 7.4, 7.5), (53-8*a, -36, -60-4*a, 7.1, 7),
            (63-10*a, -45, -58-7*a, 6.9, 6.7), (70-11*a, -50, -51-10*a, 6.7, 6.5),
            (72-11*a, -50, -47-10*a, 5, 5), (73-11*a, -50, -45-10*a, 2, 2),
        ], 4)
        self.finger(3, [
            (78, -30, -15, 9, 9), (61, -22, -21, 10.2, 10),
            (46-2*a, -18, -27, 9.2, 9), (37-4*a, -18, -33, 9.4, 9.4),
            (34-6*a, -23, -39, 8.9, 9), (35-8*a, -32, -42-3*a, 8.3, 8.5),
            (42-10*a, -41, -42-6*a, 8.6, 8.5), (53-12*a, -49, -37-10*a, 8, 7.9),
            (59-13*a, -54, -31-12*a, 7.7, 7.5), (62-13*a, -55, -27-12*a, 5.3, 5.2),
            (63-13*a, -55, -25-12*a, 2, 2),
        ], 4)
        self.finger(2, [
            (72, -26, 2, 10.1, 10.1), (56, -20, 2, 10.5, 10.8),
            (39-2*a, -15, -3, 9.7, 9.5), (27-3*a, -14, -10, 10, 10),
            (21-5*a, -18, -17, 9.6, 9.8), (21-6*a, -26, -23-3*a, 8.9, 9.1),
            (26-8*a, -37, -26-6*a, 9.1, 9.3), (38-11*a, -47, -24-11*a, 8.7, 8.7),
            (47-13*a, -54, -19-14*a, 8.4, 8.4), (51-13*a, -56, -15-14*a, 6, 6),
            (53-13*a, -56, -13-14*a, 2.2, 2.2),
        ], 4)
        # The web of the index finger goes around the side of the swatch.
        # Both poses start behind the fabric. Closing the grip never sweeps
        # the finger through the cloth. Each pad ends 1.1 mm from its centre.
        self.finger(1, [
            (113, -32, -25, 15, 15), (121, -12, -14, 15, 15),
            (122, 5, -4, 14.5, 15), (118, 19, 3, 14, 14),
            (99, 29, 10, 13, 13), (76, 32, 17, 12, 12),
            (48, 29, 27+2*a, 11, 11.2), (33, 24+3*a, 31+4*a, 10.5, 10.6),
            (24, 21+4*a, 29+5*a, 9.6, 9.4), (14, 15+8*a, 21+7*a, 9, 9.1),
            (7, 11+11*a, 13+9*a, 9.2, 9.1), (2, 9.5+13*a, 5+11*a, 8.6, 8.5),
            (-1, 9.5+14*a, -.5+12*a, 8.5, 8.2), (-2, 9.5+15*a, -4+13*a, 7, 6.8),
            (-3, 9.5+16*a, -7+14*a, 4, 4), (-3.3, 9.5+16.4*a, -8+14.3*a, 1.5, 1.5),
        ], 9, ((6.5, .4, .055), (7.8, -.2, .05), (10.6, -.33, .06)))
        self.finger(0, [
            (104, -45, -23, 15, 17), (84, -49, -7, 18, 20),
            (68, -49-2*a, 4, 17, 18), (55, -45-5*a, 10, 14, 14.7),
            (44, -39-8*a, 12-3*a, 13, 13.7), (35, -32-11*a, 10-5*a, 11.8, 12.4),
            (26, -24-13*a, 6-6*a, 11.5, 11.8), (18, -18-14*a, 3-7*a, 12, 12),
            (10, -14-16*a, 1-8*a, 11, 11.2), (2, -12.1-17*a, -1-9*a, 11.1, 11.2),
            (-3, -12.1-17*a, -2-9*a, 10.2, 10.2), (-7, -12.1-17*a, -2-9*a, 7, 7),
            (-9, -12.1-17*a, -2-9*a, 3.5, 3.5), (-9.5, -12.1-17*a, -2-9*a, 1.5, 1.5),
        ], 5, ((2.5, .32, .055), (3.5, -.26, .07), (4.65, -.25, .043),
               (6.5, .31, .055), (7.6, .24, .045)))
        return self


def build_hand(collection, side, parent, frames, unit=1.):
    """Attach a left (-1) or right (+1) glove to the moving grip empty."""
    name = "NeDO Glove" + (".L" if side < 0 else ".R")
    closed = _Glove(side, False).build()
    opened = _Glove(side, True).build()
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(closed.xyz, [], closed.faces)
    for mat in _materials():
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", closed.slots)
    mesh.polygons.foreach_set("use_smooth", [True] * len(closed.faces))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    # Store the compact control polylines with the mesh, so reopening this
    # file never requires tessellating or reading back the glove to animate it.
    obj["nedo_glove_side"] = side
    mesh["nedo_pinch"] = closed.capsules
    mesh["nedo_release"] = opened.capsules
    collection.objects.link(obj)
    obj.parent = parent
    obj.scale = (1. / unit,) * 3
    # The controller scales the grabbed patch of fabric, not the forearm.
    # Cancel that component locally while preserving the scene unit conversion.
    unscale = obj.constraints.new("COPY_SCALE")
    unscale.target = parent
    unscale.owner_space = unscale.target_space = "LOCAL"
    unscale.power = -1.
    unscale.use_offset = True
    obj.shape_key_add(name="Pinch")
    release = obj.shape_key_add(name="Release")
    release.data.foreach_set("co", [x for co in opened.xyz for x in co])
    start, close, let_go, end = frames
    keys = [(start, 1.), (close, 0.)]
    if let_go:
        keys.extend([(let_go, 0.), (end, 1.)])
    for frame, value in keys:
        release.value = value
        release.keyframe_insert(data_path="value", frame=frame)
    return obj
