"""Optional, streamed close-up geometry. No handlers or model duplication."""
import math

import numpy as np
import torch
import warp as wp

from nedo.warp_utils import KernelLauncher, warp_stream
from .mesh import unit_vectors
from .stitches import SAMPLES


@wp.func
def _transport(v: wp.vec3, a: wp.vec3, b: wp.vec3):
    # Minimal rotation from tangent a to tangent b. Near a reversal,
    # re-orthogonalize directly to avoid an ill-conditioned rotation axis.
    cosine = wp.dot(a, b)
    result = v
    if cosine > -0.9999:
        result -= (a + b) * (wp.dot(v, b) / (1.0 + cosine))
    return wp.normalize(result - b * wp.dot(result, b))


@wp.func
def _spin(v: wp.vec3, tangent: wp.vec3, angle: float):
    return v * wp.cos(angle) + wp.cross(tangent, v) * wp.sin(angle)


@wp.func
def _blender(p: wp.vec3, scale: float):
    return wp.vec3(p[0], -p[2], p[1]) * scale


@wp.kernel(enable_backward=False)
def _frames(x: wp.array[wp.vec3], ids: wp.array[wp.vec3i], tangent: wp.array[wp.vec3],
            normal: wp.array[wp.vec3], n: int, radius: float, scale: float,
            out: wp.array[wp.vec3]):
    i = wp.tid()
    item = ids[i]
    p = x[item[1]]
    t = wp.normalize(p - x[item[0]]) + wp.normalize(x[item[2]] - p)
    if wp.length(t) > 1.e-6:
        t = wp.normalize(t)
    else:
        t = tangent[i]
    u = _transport(normal[i], tangent[i], t)
    tangent[i] = t
    normal[i] = u
    for j in range(n):
        d = _spin(u, t, 6.28318530718 * float(j) / float(n))
        out[i*n+j] = _blender(p + radius * d, scale)


@wp.kernel(enable_backward=False)
def _interior(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i], rings: wp.array[wp.vec2i],
              starts: wp.array[int], tangent: wp.array[wp.vec3], normal: wp.array[wp.vec3],
              turns: wp.array[float], slip: wp.array2d[float], n: int, radius: float,
              scale: float, out: wp.array[wp.vec3]):
    i = wp.tid()
    a = x[edges[i][0]]
    b = x[edges[i][1]]
    first = rings[i][0]
    last = rings[i][1]
    length = wp.length(b - a)
    t = (b - a) / wp.max(length, 1.e-12)
    if length < 1.e-9:
        t = tangent[first]
    u = _transport(normal[first], tangent[first], t)
    v = _transport(normal[last], tangent[last], t)
    angle = wp.atan2(wp.dot(wp.cross(u, v), t), wp.dot(u, v))
    # Follow the previous winding branch. Crossing +/- pi must not make
    # the helix jump by a whole turn between frames.
    tau = 6.28318530718
    angle += tau * wp.round((turns[i] - angle) / tau)
    turns[i] = angle
    steps = starts[i+1] - starts[i] + 1
    for k in range(steps - 1):
        f = float(k+1) / float(steps)
        center = wp.lerp(a, b, f)
        for j in range(n):
            phi = tau * float(j) / float(n) + f * angle
            # The material sample moves along its axis. Limit only the
            # visualization in collapsed segments to keep samples ordered.
            s = wp.clamp(slip[j, i], -0.4*length, 0.4*length)
            z = center + t * (2.0 * wp.min(f, 1.0-f) * s) + radius * _spin(u, t, phi)
            out[(starts[i]+k)*n+j] = _blender(z, scale)


def _layout(bundle):
    top = bundle.top
    a, b = top.edges.T
    rest = top.rest
    omega = math.tau * top.cfg.fiber_twist
    length = np.linalg.norm(rest[b] - rest[a], axis=1)
    turns = omega * length
    if top.cfg.stitch:
        # A single ring shared by consecutive course segments. A cut
        # creates two rings with identical material angle until it opens.
        rings = top.edges
        ids = np.repeat(np.arange(len(rest), dtype=np.int32)[:, None], 3, axis=1)
        ids[a, 2] = b
        ids[b, 0] = a
        angles = np.empty(len(rest), np.float32)
        angles[b] = bundle.angles + turns
        angles[a] = bundle.angles
        cell = top.mesh.rest.reshape(-1, SAMPLES, 3)
        axis = np.cross(cell[:, 6]-cell[:, 0], cell[:, 9]-cell[:, 3])
        axis = np.repeat(unit_vectors(axis), SAMPLES, axis=0)
        if top.twins:
            axis = np.concatenate((axis, np.repeat(axis[a[np.asarray(top.twins)[:, 0]]], 2, axis=0)))
    elif hasattr(top, "strand_rings"):
        from .yarn_paths import knot_frames
        rings = top.strand_rings
        src, dst = rings.T
        centers = np.empty(int(rings.max())+1, dtype=np.int32)
        centers[src], centers[dst] = a, b
        ids = np.repeat(centers[:, None], 3, axis=1)
        ids[src, 2], ids[dst, 0] = b, a
        angles = np.empty(len(ids), np.float32)
        angles[dst] = bundle.angles + turns
        angles[src] = bundle.angles
    else:
        # Different yarn directions meet at a net knot. Each leg needs
        # its own cross-section, not a single ill-defined knot tangent.
        rings = np.arange(2 * len(a), dtype=np.int32).reshape(-1, 2)
        ids = np.column_stack((a.repeat(2), top.edges.ravel(), b.repeat(2)))
        angles = np.column_stack((bundle.angles, bundle.angles + turns)).ravel()
        axis = np.zeros((len(ids), 3), np.float32)
        axis[:, 2] = 1.
    left, center, right = rest[ids].transpose(1, 0, 2)
    tangent = unit_vectors(unit_vectors(center-left) + unit_vectors(right-center))
    bad = np.linalg.norm(tangent, axis=1) < .5
    tangent[bad] = unit_vectors((right-center)[bad])
    if hasattr(top, "strand_rings"):
        axis, _ = knot_frames(centers, tangent, top.cfg.radius)
    normal = axis - tangent * (axis*tangent).sum(1, keepdims=True)
    bad = np.linalg.norm(normal, axis=1) < .1
    if bad.any():
        ref = np.eye(3, dtype=np.float32)[np.argmin(np.abs(tangent[bad]), axis=1)]
        normal[bad] = np.cross(tangent[bad], ref)
    normal = unit_vectors(normal)
    normal = normal * np.cos(angles[:, None]) + np.cross(tangent, normal) * np.sin(angles[:, None])
    return ids, rings, tangent, normal, turns


class FiberCache:
    """Reconstruct helices only when requested, one frame at a time."""

    def __init__(self, bundle, meta):
        top = bundle.top
        n = bundle.n
        ids, rings, tangent, normal, turns = _layout(bundle)
        # Around eight line segments per turn, bounded even for accidental
        # extreme twist settings. Always keep a midpoint for the axial DOF.
        steps = np.clip(np.ceil(turns * (8 / math.tau)), 2, 32).astype(np.int32)
        offsets = np.concatenate(([0], np.cumsum(steps - 1))) + len(ids)
        if n * offsets[-1] > 2**31-1:
            raise ValueError("分股缓存超出 PC2 顶点上限，请缩小近景范围或减少股数")
        # Emit polyline edges in bulk instead of one object per strand.
        first = np.cumsum(steps) - steps
        last = first + steps - 1
        line = np.arange(int(steps.sum()), dtype=np.int32) - np.repeat(
            np.arange(len(steps), dtype=np.int32), steps) + len(ids)
        ends = np.column_stack((line - 1, line))
        ends[first, 0] = rings[:, 0]
        ends[last, 1] = rings[:, 1]
        lane = np.arange(n, dtype=np.int32)
        meta["fiber_edges"] = (ends[:, None, :] * n + lane[None, :, None]).reshape(-1, 2)
        tips = np.flatnonzero(ids[:, 1] >= len(top.mesh.rest)).astype(np.int32)
        meta["fiber_tips"] = (tips[:, None] * n + lane).ravel()
        # Oblique tubes occupy more area in the normal section of a
        # twisted bundle. Account for the local helix angle and leave
        # a small gap for interpolation through tight bends.
        slope = math.tau * top.cfg.fiber_twist * bundle.radius
        profile = .96 * (top.cfg.radius - bundle.radius) / math.hypot(1., slope)
        meta["fiber_radius"] = np.float32(profile / top.cfg.unit)
        self.device = bundle.device
        self.launcher = KernelLauncher()

        def gpu(array):
            return torch.as_tensor(np.ascontiguousarray(array), device=self.device)

        self.x = torch.empty_like(bundle.energy.model.rest[:len(top.rest)])
        self.u = self.x.new_empty((n, len(top.edges)))
        self.out = self.x.new_empty((int(offsets[-1]) * n, 3))
        self.host = torch.empty_like(self.out, device="cpu", pin_memory=True)
        self.slip = np.empty(tuple(self.u.shape), np.float32)
        self.parents = np.asarray(top.twins, np.int32).reshape(-1, 2)
        self.mix = np.asarray([t for _, _, t in top.births[::2]], np.float32)
        self.initial = len(top.bonds)
        shared = [(gpu(tangent), wp.vec3), (gpu(normal), wp.vec3)]
        params = [n, bundle.radius, 1.0/top.cfg.unit, (self.out, wp.vec3)]
        self.frames = [(self.x, wp.vec3), (gpu(ids), wp.vec3i), *shared, *params]
        self.interior = [(self.x, wp.vec3), (gpu(top.edges), wp.vec2i), (gpu(rings), wp.vec2i),
                         gpu(offsets.astype(np.int32)), *shared, gpu(turns), self.u, *params]
        self.ring_count = len(ids)

    def sample(self, positions, stream, cuts):
        # Before each future split, apportion the original displacement to
        # the two halves. No future motion can leak into an earlier frame.
        size = self.initial + cuts
        data = np.fromfile(stream, dtype=np.float32, count=size * len(self.slip))
        self.slip[:, :size] = data.reshape(len(self.slip), size)
        if cuts < len(self.parents):
            p, q = self.parents[cuts:].T
            mix = self.mix[cuts:]
            self.slip[:, q] = self.slip[:, p] * (1.0 - mix)
            self.slip[:, p] *= mix
        self.u.copy_(torch.from_numpy(self.slip))
        self.x.copy_(torch.from_numpy(positions))
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self.launcher.launch(_frames, self.ring_count, self.frames)
            self.launcher.launch(_interior, self.slip.shape[1], self.interior)
        value = self.host.copy_(self.out).numpy()
        if not np.isfinite(value).all():
            raise FloatingPointError("Invalid fiber trajectory")
        return value
