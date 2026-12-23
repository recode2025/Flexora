"""Optional display filaments for the surviving bridges of a torn knit sheet.

The center lines remain the solver's contact and failure samples. Each visible
filament is a separate open curve with the exact same two moving attachments.
"""
import numpy as np

from .mesh import unit_vectors


def fan_strands(paths, count, radius, *, normal=None, ids=None):
    """Fan N ordered paths into N x count x samples x 3 Blender coordinates.

    Radius denotes the original yarn, in the same units as the points. Pass
    stable rung IDs when sampling a subset. No random numbers or frame state
    are used, so temporal order, rebaking and reverse scrubbing agree.
    """
    paths = np.asarray(paths, np.float32)
    if paths.ndim != 3 or paths.shape[-1] != 3 or paths.shape[1] < 2:
        raise ValueError("Expected a batch of polylines with at least two points")
    if not isinstance(count, (int, np.integer)) or not 1 <= count <= 6:
        raise ValueError("Expected one to six filaments per rung")
    if not np.isfinite(radius) or radius <= 0:
        raise ValueError("Expected positive yarn radius")
    if count == 1:
        return paths[:, None]
    n, width = paths.shape[:2]
    segments = max(12, width - 1)
    # Retain every contact sample, including paths with 4 or 8 segments.
    # Insert only linear samples, never smoothing across a contact corner.
    knots = np.rint(np.linspace(0, segments, width))
    u = np.interp(np.arange(segments+1), knots, np.arange(width)).astype(np.float32)
    k = u.astype(np.int32)
    center = paths[:, k]
    center += (paths[:, np.minimum(k + 1, width - 1)] - center) * (u-k.astype(np.float32))[:, None]
    t = u / (width - 1)

    # The cross product narrows the fan continuously as a yarn turns out
    # of the sheet plane. Switching coordinate axes here would cause pops.
    normal = (.42, .8, .43) if normal is None else normal
    axis = unit_vectors(np.broadcast_to(np.asarray(normal, np.float32), (n, 3)))
    step = np.diff(center, axis=1)
    tangent = unit_vectors(step[:, :-1] + step[:, 1:])
    side = np.cross(axis[:, None], tangent)
    length = np.linalg.norm(step, axis=-1).sum(axis=1)
    half_span = np.minimum(length * .064, radius * (1.2 + count))
    # A shallow bend towards one margin, and irregular strand spacing. The
    # mean offset stays zero so the visible bundle follows the central path.
    phase = np.arange(n, dtype=np.float32) if ids is None else np.asarray(ids, np.float32)
    phase = phase.reshape(n, 1, 1) * 2.399963
    lane = np.linspace(-1., 1., count, dtype=np.float32)[None, :, None]
    x = t[None, None, 1:-1]
    envelope = np.sin(np.pi*x) * (.88 + .12*np.cos(phase+3*x))
    offsets = lane + (.34/count)*np.sin(phase+6*x+lane*3)
    offsets -= offsets.mean(axis=1, keepdims=True)
    offsets *= half_span[:, None, None] * envelope
    result = np.broadcast_to(center[:, None], (n, count, segments+1, 3)).copy()
    result[:, :, 1:-1] += side[:, None] * offsets[..., None]
    return result


class RungFans:
    """A streamed PC2 companion. Make one connected, unbranched spline per lane."""

    def __init__(self, top, meta, indices, pairs, unit):
        self.count = top.cfg.rung_fibers
        self.radius = top.cfg.radius / unit
        self.indices = indices
        self.pairs = pairs
        steps = max(12, indices.shape[1]-1)
        self.width = len(indices) * self.count * (steps+1)
        if self.width > 2**31-1:
            raise ValueError("Too many rung filaments for the PC2 format")
        sequence = np.arange(self.width, dtype=np.int32).reshape(-1, steps+1)
        edges = np.stack((sequence[:, :-1], sequence[:, 1:]), axis=-1).reshape(-1, 2)
        repeats = self.count * steps
        meta.update(rung_fiber_edges=edges,
                    rung_fiber_vertices=np.empty((self.width, 3), np.float32),
                    rung_fiber_count=np.int32(self.count),
                    rung_fiber_radius=np.float32(self.radius/self.count**.8),
                    rung_fiber_born=np.repeat(np.asarray(top.rung_birth, np.int32), repeats),
                    rung_fiber_died=np.repeat(np.asarray(top.rung_death, np.int32), repeats))
        self.initial = meta["rung_fiber_vertices"]
        # Only normals at attachments matter. Gather adjacent triangles
        # once, then evaluate this small subset on each deformed sheet.
        used = np.zeros(len(top.rest), bool)
        used[pairs] = True
        self.faces = top.faces[np.any(used[top.faces], axis=1)]

    def write(self, stream, frame, cloth, rungs):
        tri = cloth[self.faces]
        area = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
        normals = np.zeros_like(cloth)
        for corners in self.faces.T:
            np.add.at(normals, corners, area)
        axis = unit_vectors(normals[self.pairs]).sum(axis=1)
        written = 0
        for start in range(0, len(self.indices), 2048):
            batch = slice(start, start+2048)
            lines = rungs[self.indices[batch]]
            fans = fan_strands(lines, self.count, self.radius, normal=axis[batch],
                               ids=np.arange(start, start+len(lines)))
            packed = fans.reshape(-1, 3).astype("<f4", copy=False)
            if not np.isfinite(packed).all():
                raise FloatingPointError("Invalid rung filament samples")
            if frame == 0:
                self.initial[written:written+len(packed)] = packed
            stream.write(packed)
            written += len(packed)
