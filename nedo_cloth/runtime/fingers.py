"""Moving finger capsules against particles and physical strands, in metres."""
import numpy as np
import torch
import warp as wp


# A substep packet stores five rows per capsule, two rows for its expanded
# swept box, then two rows per eight-capsule group for coarse rejection.
_GROUP = wp.constant(8)


@wp.func
def _closest(p: wp.vec3, q: wp.vec3, a: wp.vec3, b: wp.vec3, edge: bool):
    if edge:
        return wp.closest_point_edge_edge(p, q, a, b, 1.0e-16)
    axis = b - a
    u = wp.clamp(wp.dot(p - a, axis) / wp.max(1.0e-16, wp.dot(axis, axis)), 0.0, 1.0)
    return wp.vec3(0.0, u, wp.length(p - wp.lerp(a, b, u)))


@wp.func
def _crossing(gap: float, end: float):
    # Fraction of the *remaining* interval before the projected gap closes.
    if end > 0.0:
        return 2.0
    return gap / wp.max(gap - end, 1.0e-10)


@wp.func
def _toi(p0: wp.vec3, q0: wp.vec3, p1: wp.vec3, q1: wp.vec3, edge: bool,
         a0: wp.vec3, b0: wp.vec3, a1: wp.vec3, b1: wp.vec3, r0: float, r1: float):
    # Conservative advancement: at the closest pair the normal separates both
    # finite segments. Every point-pair gap along this axis is a convex
    # combination of the four endpoint gaps. The earliest projected closure
    # is safe even if a distant endpoint swings much faster than the tip.
    time = float(0.)
    normal = wp.vec3(0.0)
    uv = wp.vec2(0.0)
    for iteration in range(16):
        p, q = wp.lerp(p0, p1, time), wp.lerp(q0, q1, time)
        a, b = wp.lerp(a0, a1, time), wp.lerp(b0, b1, time)
        hit = _closest(p, q, a, b, edge)
        delta = wp.lerp(p, q, hit[0]) - wp.lerp(a, b, hit[1])
        radius = wp.lerp(r0, r1, time)
        gap = hit[2] - radius
        n = delta / wp.max(hit[2], 1.0e-10)
        if gap < 1.0e-6:
            # Endpoints already have their own particle constraint.
            if not edge or (hit[0] > 0.001 and hit[0] < 0.999):
                normal = n
                uv = wp.vec2(hit[0], hit[1])
            break
        step = wp.min(_crossing(wp.dot(p-a, n) - radius, wp.dot(p1-a1, n) - r1),
                      _crossing(wp.dot(p-b, n) - radius, wp.dot(p1-b1, n) - r1))
        if edge:
            step = wp.min(step, _crossing(wp.dot(q-a, n) - radius, wp.dot(q1-a1, n) - r1))
            step = wp.min(step, _crossing(wp.dot(q-b, n) - radius, wp.dot(q1-b1, n) - r1))
        if step > 1.0:
            break
        time += (1.0 - time) * wp.max(0.0, step)
    return normal, uv


@wp.func
def _overlap(lo: wp.vec3, hi: wp.vec3, packet: wp.array[wp.vec3], row: int):
    gap = wp.max(packet[row] - hi, lo - packet[row+1])
    return wp.max(gap[0], wp.max(gap[1], gap[2])) <= 0.0


@wp.kernel(enable_backward=False)
def _near(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], pinned: wp.array[wp.bool],
          edges: wp.array[wp.vec2i], packet: wp.array[wp.vec3], offset: int, count: int,
          ids: wp.array[wp.vec4i], old: wp.array[wp.vec3], normals: wp.array[wp.vec3],
          coords: wp.array[wp.vec2]):
    i = wp.tid()
    ids[i] = wp.vec4i(-1, -1, -1, -1)
    edge = i >= x.shape[0]
    left, right = i, i
    if edge:
        ends = edges[i - x.shape[0]]
        left = ends[0]
        right = ends[1]
        if left < 0:
            return
    else:
        old[i] = prev[i]
    if pinned[left] and pinned[right]:
        return
    p, q, u, v = x[left], x[right], prev[left], prev[right]
    lo = wp.min(wp.min(p, q), wp.min(u, v))
    hi = wp.max(wp.max(p, q), wp.max(u, v))
    first, second = int(-1), int(-1)
    d0, d1 = float(1.e9), float(1.e9)
    third, fourth = int(-1), int(-1)
    d2, d3 = float(1.e9), float(1.e9)
    n0, n1 = wp.vec3(0.0), wp.vec3(0.0)
    s0, s1 = wp.vec2(0.0), wp.vec2(0.0)
    for group in range((count + _GROUP - 1) // _GROUP):
        if not _overlap(lo, hi, packet, offset + 7*count + 2*group):
            continue
        for k in range(group * _GROUP, wp.min(count, (group+1) * _GROUP)):
            if not _overlap(lo, hi, packet, offset + 5*count + 2*k):
                continue
            j = offset + 5*k
            a, b, info = packet[j], packet[j+1], packet[j+2]
            c, d = packet[j+3], packet[j+4]
            final = _closest(p, q, a, b, edge)
            dist = final[2] - info[0]
            normal, uv = _toi(u, v, p, q, edge, c, d, a, b, info[2], info[0])
            if wp.dot(normal, normal) > 0.5:
                # Keep the incoming side even if the capsule has completely
                # passed through the predicted endpoint of the trajectory.
                delta = wp.lerp(p, q, uv[0]) - wp.lerp(a, b, uv[1])
                dist = wp.min(dist, wp.dot(delta, normal) - info[0])
            elif dist > wp.max(0.004, info[0] * 0.6):
                continue
            # At a pinch, two adjacent capsules on one digit can occupy
            # both swept slots. Keep two extra IDs for a cheap overlap test
            # after the solver and the opposing finger move this particle.
            if dist < d2:
                d3, fourth = d2, third
                if dist < d1:
                    d2, third = d1, second
                else:
                    d2, third = dist, j
            elif dist < d3:
                d3, fourth = dist, j
            if dist < d0:
                d1, second, n1, s1 = d0, first, n0, s0
                d0, first, n0, s0 = dist, j, normal, uv
            elif dist < d1:
                d1, second, n1, s1 = dist, j, normal, uv
    if first >= 0:
        ids[i] = wp.vec4i(first, second, third, fourth)
        normals[2*i] = n0
        normals[2*i+1] = n1
        coords[2*i] = s0
        coords[2*i+1] = s1


@wp.func
def _response(p: wp.vec3, q: wp.vec3, u: wp.vec3, v: wp.vec3, edge: bool,
              packet: wp.array[wp.vec3], j: int, n: wp.vec3, uv: wp.vec2,
              friction: float):
    a, b, r = packet[j], packet[j+1], packet[j+2][0]
    c, d = packet[j+3], packet[j+4]
    final = _closest(p, q, a, b, edge)
    s = final[0]
    t = final[1]
    delta = wp.lerp(p, q, s) - wp.lerp(a, b, t)
    dx = r - final[2]
    normal = delta / wp.max(1.0e-10, final[2])
    if wp.dot(n, n) > 0.5:
        gap = wp.lerp(p, q, uv[0]) - wp.lerp(a, b, uv[1])
        push = r - wp.dot(gap, n)
        if push >= dx:
            s = uv[0]
            t = uv[1]
            normal, delta, dx = n, gap, push
    if dx <= 0.0 or (edge and (s <= 0.001 or s >= 0.999)):
        return wp.vec4(0.0)
    prev = wp.lerp(u, v, s) - wp.lerp(c, d, t)
    if wp.dot(normal, normal) < 0.5:
        normal = wp.normalize(prev) if wp.length(prev) > 1.e-10 else wp.vec3(0.0, 0.0, 1.0)
    slip = delta - prev
    tangent = slip - wp.dot(slip, normal) * normal
    gain = wp.min(1.0, friction * dx / wp.max(1.0e-10, wp.length(tangent)))
    correction = dx * normal - gain * tangent
    return wp.vec4(correction[0], correction[1], correction[2], s)


# Fixed point keeps the order of incident edge contacts immaterial. At
# this scale one integer unit is < 1 pm, far below the input precision.
_FINGER_SCALE = wp.constant(1099511627776.0)


@wp.func
def _packed(step: wp.vec4):
    return wp.vec4l(wp.int64(step[0]*_FINGER_SCALE), wp.int64(step[1]*_FINGER_SCALE),
                    wp.int64(step[2]*_FINGER_SCALE), wp.int64(1))


@wp.kernel(enable_backward=False)
def _edge_push(x: wp.array[wp.vec3], old: wp.array[wp.vec3], packet: wp.array[wp.vec3],
               ids: wp.array[wp.vec4i], normals: wp.array[wp.vec3], coords: wp.array[wp.vec2],
               friction: float, hits: wp.array[int], edges: wp.array[wp.vec2i],
               pinned: wp.array[wp.bool], accum: wp.array[wp.vec4l]):
    e = wp.tid()
    i = e + x.shape[0]
    if ids[i][0] < 0:
        return
    left, right = edges[e][0], edges[e][1]
    for k in range(4):
        j = ids[i][k]
        if j < 0:
            break
        normal = wp.vec3(0.0)
        uv = wp.vec2(0.0)
        if k < 2:
            normal = normals[2*i+k]
            uv = coords[2*i+k]
        push = _response(x[left], x[right], old[left], old[right], True, packet, j,
                         normal, uv, friction)
        t = push[3]
        if t > 0.0:
            # Distribute the contact's positional constraint by its shape
            # functions. A fixed endpoint has zero mobility. Bound leverage
            # next to a pin instead of launching the free tip across the mesh.
            m = 0.0 if pinned[left] else 1.0 - t
            n = 0.0 if pinned[right] else t
            scale = 1.0 / wp.max(m*m + n*n, 0.25)
            if m > 0.0:
                step = m * scale * push
                wp.atomic_add(accum, left, _packed(step))
            if n > 0.0:
                step = n * scale * push
                wp.atomic_add(accum, right, _packed(step))
            wp.atomic_max(hits, int(packet[j+2][1]), 1)


@wp.kernel(enable_backward=False)
def _touch(x: wp.array[wp.vec3], old: wp.array[wp.vec3], packet: wp.array[wp.vec3],
           ids: wp.array[wp.vec4i], normals: wp.array[wp.vec3], coords: wp.array[wp.vec2],
           friction: float, hits: wp.array[int], accum: wp.array[wp.vec4l], use_edges: bool):
    i = wp.tid()
    p = x[i]
    q = old[i]
    if use_edges:
        packed = accum[i]
        if packed[3] > wp.int64(0):
            p += wp.vec3(float(packed[0]), float(packed[1]), float(packed[2])) / (float(packed[3])*_FINGER_SCALE)
            accum[i] = wp.vec4l()
            x[i] = p
    if ids[i][0] < 0:
        return
    for k in range(4):
        j = ids[i][k]
        if j < 0:
            break
        normal = wp.vec3(0.0)
        uv = wp.vec2(0.0)
        if k < 2:
            normal = normals[2*i+k]
            uv = coords[2*i+k]
        push = _response(p, p, q, q, False, packet, j, normal, uv, friction)
        dp = wp.vec3(push[0], push[1], push[2])
        if wp.dot(dp, dp) > 0.0:
            p = p + dp
            wp.atomic_max(hits, int(packet[j+2][1]), 1)
    x[i] = p


class Fingers:
    def __init__(self, mesh, cfg, device):
        self.motion = mesh.fingers
        self.device = device
        self.friction = float(cfg.finger_friction)
        self.offset = cfg.finger_margin + (cfg.radius if cfg.yarn else 0.)
        self.use_edges = cfg.yarn and cfg.swept_contact
        self.initial_edges = mesh.edges if self.use_edges else None
        self.base = len(mesh.rest)
        self.digits, indices = np.unique(self.motion[0, :, 2, 1].astype(np.int32), return_inverse=True)
        self.hits = torch.zeros(len(self.digits), device=device, dtype=torch.int32)
        self.count = self.motion.shape[1]
        self.groups = (self.count + 7) // 8
        self.packet = np.empty((cfg.substeps, 7*self.count + 2*self.groups, 3), np.float32)
        self.packet[:, 2:5*self.count:5, 1] = indices.reshape(-1)
        self.alpha = (np.arange(1, cfg.substeps + 1, dtype=np.float32) / cfg.substeps)[:, None, None, None]

    def reserve(self, size, edges=None):
        if self.use_edges:
            if edges is None:
                edges = self.initial_edges
            capacity = len(self.initial_edges) + (size - self.base) // 2
        else:
            capacity = 0
        # Keep pointers and kernel launch dimensions fixed across graph replay.
        self.edges = torch.empty((max(1, capacity), 2), device=self.device, dtype=torch.int32)
        if self.use_edges:
            self.update_edges(edges)
        total = size + capacity
        self.ids = torch.empty((total, 4), device=self.device, dtype=torch.int32)
        self.old = torch.empty((size, 3), device=self.device, dtype=torch.float32)
        self.coords = torch.empty((2*total, 2), device=self.device, dtype=torch.float32)
        self.normals = torch.empty((2*total, 3), device=self.device, dtype=torch.float32)
        self.accum = torch.zeros((size if capacity else 1, 4), device=self.device, dtype=torch.int64)

    def update_edges(self, edges):
        if self.use_edges:
            if len(edges) > len(self.edges):
                raise ValueError("Finger contact edge reserve exhausted")
            self.edges[:len(edges)].copy_(torch.from_numpy(edges))
            self.edges[len(edges):].fill_(-1)

    def controls(self, index):
        if index == 0:
            a = b = self.motion[0]
        else:
            a, b = self.motion[index-1:index+1]
        v = a + self.alpha * (b - a)
        n = self.count
        p = self.packet[:, :5*n].reshape(len(v), n, 5, 3)
        p[:, :, :2] = v[:, :, :2]
        p[:, :, 2, 0] = v[:, :, 2, 0] + self.offset
        p[0, :, 2, 2] = a[:, 2, 0] + self.offset
        p[1:, :, 2, 2] = p[:-1, :, 2, 0]
        p[0, :, 3:] = a[:, :2]
        p[1:, :, 3:] = v[:-1, :, :2]
        # Compute each swept box once per substep, not once per cloth vertex.
        reach = np.maximum(p[:, :, 2, 0], p[:, :, 2, 2])
        extent = (reach + np.maximum(.004, .6 * reach))[:, :, None]
        lo = np.minimum(np.minimum(p[:, :, 0], p[:, :, 1]), np.minimum(p[:, :, 3], p[:, :, 4]))
        hi = np.maximum(np.maximum(p[:, :, 0], p[:, :, 1]), np.maximum(p[:, :, 3], p[:, :, 4]))
        boxes = self.packet[:, 5*n:7*n].reshape(len(v), n, 2, 3)
        boxes[:, :, 0], boxes[:, :, 1] = lo - extent, hi + extent
        starts = np.arange(0, n, 8)
        self.packet[:, 7*n::2] = np.minimum.reduceat(boxes[:, :, 0], starts, axis=1)
        self.packet[:, 7*n+1::2] = np.maximum.reduceat(boxes[:, :, 1], starts, axis=1)
        return torch.as_tensor(self.packet, device=self.device)

    def project(self, solver, x, packet, prev, apply):
        if prev is not None:
            offset = len(solver.pin_indices) + 2 * len(solver.fingers)
            solver._launcher.launch(_near, len(self.ids), [
                (x, wp.vec3), (prev, wp.vec3), solver.model.pinned, (self.edges, wp.vec2i),
                (packet, wp.vec3), offset, self.count, (self.ids, wp.vec4i), (self.old, wp.vec3),
                (self.normals, wp.vec3), (self.coords, wp.vec2)])
        if apply:
            common = [(x, wp.vec3), (self.old, wp.vec3), (packet, wp.vec3),
                      (self.ids, wp.vec4i), (self.normals, wp.vec3), (self.coords, wp.vec2),
                      self.friction, self.hits]
            if self.use_edges:
                solver._launcher.launch(_edge_push, len(self.edges), common + [
                    (self.edges, wp.vec2i), solver.model.pinned, (self.accum, wp.vec4l)])
            solver._launcher.launch(_touch, len(x), common + [(self.accum, wp.vec4l), self.use_edges])

    def report(self):
        return dict(capsules=self.motion.shape[1], digits=len(self.digits),
                    swept_edges=self.use_edges,
                    contact_ids=self.digits[self.hits.cpu().numpy().astype(bool)].tolist())
