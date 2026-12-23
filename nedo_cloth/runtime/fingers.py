"""Moving finger capsules. One GPU search per substep, then local projections."""
import numpy as np
import torch
import warp as wp


@wp.func
def _along(x: wp.vec3, a: wp.vec3, b: wp.vec3):
    axis = b - a
    return wp.clamp(wp.dot(x - a, axis) / wp.max(1.0e-16, wp.dot(axis, axis)), 0.0, 1.0)


@wp.kernel(enable_backward=False)
def _near(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], pinned: wp.array[wp.bool],
          packet: wp.array[wp.vec3], offset: int, ids: wp.array[wp.vec2i], old: wp.array[wp.vec3]):
    i = wp.tid()
    ids[i] = wp.vec2i(-1, -1)
    if pinned[i]:
        return
    p, q = x[i], prev[i]
    old[i] = q
    first, second = int(-1), int(-1)
    d0, d1 = float(1.e9), float(1.e9)
    # Retain two nearby contact normal directions, including both sides of a pinch.
    for j in range(offset, packet.shape[0], 5):
        a, b = packet[j], packet[j+1]
        c, d = packet[j+3], packet[j+4]
        r = packet[j+2][0]
        reach = r + wp.max(0.004, r * 0.6)
        lo = wp.min(wp.min(a, b), wp.min(c, d)) - wp.max(p, q)
        hi = wp.min(p, q) - wp.max(wp.max(a, b), wp.max(c, d))
        gap = wp.max(lo, hi)
        if wp.max(gap[0], wp.max(gap[1], gap[2])) < reach:
            u = q - wp.lerp(c, d, _along(q, c, d))
            v = p - wp.lerp(a, b, _along(p, a, b))
            dist = wp.length(v) - r
            if wp.dot(u, v) < 0.0:
                # Relative sweep catches a fingertip crossing an entire particle.
                dist = wp.min(dist, wp.length(wp.lerp(u, v, _along(wp.vec3(0.0), u, v))) - r)
            if dist < d0:
                d1, second = d0, first
                d0, first = dist, j
            elif dist < d1:
                d1, second = dist, j
    ids[i] = wp.vec2i(first, second)


@wp.kernel(enable_backward=False)
def _touch(x: wp.array[wp.vec3], old: wp.array[wp.vec3], packet: wp.array[wp.vec3],
           ids: wp.array[wp.vec2i], friction: float, hits: wp.array[int]):
    i = wp.tid()
    if ids[i][0] < 0:
        return
    p = x[i]
    q = old[i]
    for k in range(2):
        j = ids[i][k]
        if j < 0:
            break
        a, b = packet[j], packet[j+1]
        r = packet[j+2][0]
        c, d = packet[j+3], packet[j+4]
        alpha = _along(p, a, b)
        delta = p - wp.lerp(a, b, alpha)
        length = wp.length(delta)
        prev = q - wp.lerp(c, d, _along(q, c, d))
        n = delta / wp.max(1.e-10, length)
        # Approximate the capsule sweep by the segment joining the two
        # closest offsets. Project onto the incoming side on a pass-through.
        if wp.dot(prev, delta) < 0.0 and wp.length(prev) >= r * 0.9:
            t = _along(wp.vec3(0.0), prev, delta)
            side = wp.lerp(prev, delta, t)
            if wp.length(side) < r:
                n = wp.normalize(prev) if wp.length(side) < 0.15 * r else wp.normalize(side)
                length = wp.dot(delta, n)
        if length < r:
            if wp.dot(n, n) < 0.5:
                n = wp.normalize(prev) if wp.length(prev) > 1.e-10 else wp.vec3(0.0, 0.0, 1.0)
            normal_step = r - length
            slip = delta - (q - wp.lerp(c, d, alpha))
            tangent = slip - wp.dot(slip, n) * n
            gain = wp.min(1.0, friction * normal_step / wp.max(1.e-10, wp.length(tangent)))
            p = p + normal_step * n - gain * tangent
            wp.atomic_max(hits, int(packet[j+2][1]), 1)
    x[i] = p


class Fingers:
    def __init__(self, mesh, cfg, device):
        self.motion = mesh.fingers
        self.device = device
        self.friction = float(cfg.finger_friction)
        self.offset = cfg.finger_margin + (cfg.radius if cfg.yarn else 0.)
        self.digits, indices = np.unique(self.motion[0, :, 2, 1].astype(np.int32), return_inverse=True)
        self.hits = torch.zeros(len(self.digits), device=device, dtype=torch.int32)
        count = self.motion.shape[1]
        self.packet = np.empty((cfg.substeps, count, 5, 3), np.float32)
        self.packet[:, :, 2, 1] = indices.reshape(-1)
        self.packet[:, :, 2, 2] = 0
        self.alpha = (np.arange(1, cfg.substeps + 1, dtype=np.float32) / cfg.substeps)[:, None, None, None]

    def reserve(self, size):
        self.ids = torch.empty((size, 2), device=self.device, dtype=torch.int32)
        self.old = torch.empty((size, 3), device=self.device, dtype=torch.float32)

    def controls(self, index):
        a, b = self.motion[index-1:index+1]
        v = a + self.alpha * (b - a)
        p = self.packet
        p[:, :, :2] = v[:, :, :2]
        p[:, :, 2, 0] = v[:, :, 2, 0] + self.offset
        p[0, :, 3:] = a[:, :2]
        p[1:, :, 3:] = v[:-1, :, :2]
        return torch.as_tensor(p.reshape(len(p), -1, 3), device=self.device)

    def project(self, solver, x, packet, prev, apply):
        if prev is not None:
            offset = len(solver.pin_indices) + 2 * len(solver.fingers)
            solver._launcher.launch(_near, len(x), [
                (x, wp.vec3), (prev, wp.vec3), solver.model.pinned, (packet, wp.vec3),
                offset, (self.ids, wp.vec2i), (self.old, wp.vec3)])
        if apply:
            solver._launcher.launch(_touch, len(x), [
                (x, wp.vec3), (self.old, wp.vec3), (packet, wp.vec3),
                (self.ids, wp.vec2i), self.friction, self.hits])

    def report(self):
        return dict(capsules=self.motion.shape[1], digits=len(self.digits),
                    contact_ids=self.digits[self.hits.cpu().numpy().astype(bool)].tolist())
