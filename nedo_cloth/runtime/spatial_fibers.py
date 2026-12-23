"""Independent 3D material samples following deforming NeDO yarns.

The yarn supplies a moving spring target for each filament sample, not a
kinematic position. Particle momentum, stretch, dry contact, and reaction
on the carrier yarn are integrated for every accepted NeDO substep.
"""
import math

import numpy as np
import torch
import warp as wp

from nedo.warp_utils import KernelLauncher, warp_stream
from .fiber_cache import _layout, _transport
from .fiber_scene import FiberScene
from .mesh import unit_vectors
from .yarn_paths import knot_frames


def _align(normals, tangents, target):
    den = (1. + (tangents * target).sum(axis=1, keepdims=True))
    coeff = (normals * target).sum(axis=1, keepdims=True) / np.maximum(den, 1.e-5)
    value = normals - (tangents + target) * np.where(den > 1.e-4, coeff, 0.)
    return unit_vectors(value - target * (value*target).sum(axis=1, keepdims=True))


def _material(bundle):
    """Sample each helix once. At least one sample is exactly at the
    not-yet-broken material coordinate so no resampling is needed at a cut.
    Each row represents one ring of independent particles.
    """
    top = bundle.top
    ids, ends, t, u, turns = _layout(bundle)
    # Up to 8 intervals per full turn, rounded up symmetrically around
    # the future cut. Keep the physical and displayed discretization equal.
    twist = turns * (4. / math.tau)
    slenderness = top.pitch / (40.*(top.cfg.radius-bundle.radius))
    half = np.clip(np.ceil(np.maximum(twist, slenderness)), 1, 16).astype(np.int32)
    steps = 2 * half
    starts = np.cumsum(steps, dtype=np.int64) - steps
    count = int(steps.sum())
    size = len(ids) + count - len(steps)
    if bundle.n * (size + len(steps)) >= 2**31 or bundle.n * count >= 2**31:
        raise ValueError("微纤维网格超过索引上限，请减少股数、针数或捻度")
    first = starts.astype(np.int32)
    owner = np.repeat(np.arange(len(steps), dtype=np.int32), steps)
    row = np.arange(count, dtype=np.int32)
    local = row - first[owner]
    left = (local == 0)
    right = (local == steps[owner]-1)
    end = len(ids) + row - owner
    links = np.column_stack((end-1, end)).astype(np.int32)
    links[left, 0] = ends[:, 0]
    links[right, 1] = ends[:, 1]
    # For a sample on a joint source=(incoming, outgoing). For a sample
    # within a link both fields name the same physical yarn segment.
    source = np.full((size, 2), -1, np.int32)
    src, dst = ends.T
    source[src, 1] = source[dst, 0] = np.arange(len(steps), dtype=np.int32)
    inner = owner[~right]
    source[len(ids):] = inner[:, None]
    f = (local[~right] + 1).astype(np.float32) / half[inner].astype(np.float32)
    alpha = np.zeros(size, np.float32)
    cut = top.cut_fraction[inner]
    alpha[len(ids):] = np.where(f <= 1., f * cut, cut + (f-1.) * (1.-cut))

    # Transport the endpoint directors onto the edge's normal plane,
    # then interpolate the winding number as well as the endpoint phase.
    a, b = top.edges.T
    axis = unit_vectors(top.rest[b]-top.rest[a])
    start_frame = _align(u[src], t[src], axis)
    end_frame = _align(u[dst], t[dst], axis)
    angle = np.arctan2((np.cross(start_frame, end_frame)*axis).sum(1), (start_frame*end_frame).sum(1))
    angle += math.tau * np.rint((turns-angle)/math.tau)
    phi = (angle[inner] * alpha[len(ids):])[:, None]
    radial = start_frame[inner] * np.cos(phi) + np.cross(axis, start_frame)[inner] * np.sin(phi)
    tangent = np.concatenate((t, axis[inner]))
    normal = np.concatenate((u, radial))

    # Physical mass of all lanes on a ring. Use the NeDO mass convention
    # and distribute each interval equally to its two endpoints.
    density = top.linear if top.cfg.stitch else top.cfg.density * top.spacing * .5
    fraction = np.where(right, 1., alpha[links[:, 1]]) - alpha[links[:, 0]]
    half_mass = .5 * (top.pitch * density)[owner] * fraction
    weight = np.bincount(links.ravel(), np.repeat(half_mass, 2), minlength=size)
    neighbor = np.full((size, 2), -1, np.int32)
    neighbor[links[:, 0], 1] = links[:, 1]
    neighbor[links[:, 1], 0] = links[:, 0]
    center = np.zeros_like(normal)
    if top.cfg.net:
        _, offset = knot_frames(ids[:, 1], t, top.cfg.radius)
        center[:len(ids), 0] = (u * offset).sum(1)
        center[:len(ids), 1] = (np.cross(t, u) * offset).sum(1)
        center[:len(ids), 2] = (t * offset).sum(1)
    phase = np.arange(bundle.n) * (math.tau/bundle.n)
    radial = np.column_stack((np.cos(phase), np.sin(phase), np.zeros(bundle.n))) * bundle.radius
    local = center[:, None] + radial[None].astype(np.float32)
    return dict(links=links, owner=owner, source=source, alpha=alpha, weight=weight.astype(np.float32),
                tangent=tangent.astype(np.float32), normal=normal.astype(np.float32),
                neighbor=neighbor, spans=np.column_stack((first, half)), local=local)


@wp.kernel(enable_backward=False)
def _guides(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i], slip: wp.array2d[float],
            source: wp.array[wp.vec2i], alpha: wp.array[float], tangent: wp.array[wp.vec3],
            normal: wp.array[wp.vec3], local: wp.array[wp.vec3], n: int,
            target: wp.array[wp.vec3]):
    i = wp.tid()
    before = source[i][0]
    after = source[i][1]
    center = wp.vec3(0.)
    direction = wp.vec3(0.)
    length = float(0.)
    shape = float(0.)
    if before == after:
        edge = edges[before]
        p = x[edge[0]]
        q = x[edge[1]]
        direction = q - p
        length = wp.length(direction)
        center = wp.lerp(p, q, alpha[i])
        shape = 2.0 * wp.min(alpha[i], 1.0-alpha[i])
    else:
        if before >= 0:
            edge = edges[before]
            center = x[edge[1]]
            direction = wp.normalize(center - x[edge[0]])
        if after >= 0:
            edge = edges[after]
            center = x[edge[0]]
            direction += wp.normalize(x[edge[1]] - center)
    t = tangent[i]
    if wp.length(direction) > 1.e-8:
        t = wp.normalize(direction)
    u = _transport(normal[i], tangent[i], t)
    tangent[i] = t
    normal[i] = u
    v = wp.cross(t, u)
    for j in range(n):
        offset = local[i*n+j]
        pos = center + u*offset[0] + v*offset[1] + t*offset[2]
        if before == after:
            pos += t * (shape * wp.clamp(slip[j, before], -0.4*length, 0.4*length))
        target[i*n+j] = pos


@wp.kernel(enable_backward=False)
def _rest(x: wp.array[wp.vec3], guide: wp.array[wp.vec3], tangent: wp.array[wp.vec3],
          normal: wp.array[wp.vec3], n: int, local: wp.array[wp.vec3]):
    # Preserve the relaxed state at a crossing, instead of pulling all
    # filaments back into the initial overlap at the start of every step.
    i = wp.tid()
    t = tangent[i//n]
    u = normal[i//n]
    delta = x[i] - guide[i]
    local[i] += wp.vec3(wp.dot(delta, u), wp.dot(delta, wp.cross(t, u)), wp.dot(delta, t))
    guide[i] = x[i]


@wp.kernel(enable_backward=False)
def _round_knots(guide: wp.array[wp.vec3], neighbor: wp.array[wp.vec2i], n: int,
                 out: wp.array[wp.vec3]):
    # Quadratic B-spline smoothing on the actual spring targets. The
    # shorter side bounds corner rounding near irregular cut positions.
    # Apply the same translation to every lane, preserving its diameter.
    i = wp.tid()
    a = neighbor[i][0]
    b = neighbor[i][1]
    offset = wp.vec3(0.)
    if a >= 0 and b >= 0:
        left = wp.vec3(0.)
        right = wp.vec3(0.)
        for j in range(n):
            p = guide[i*n+j]
            left += guide[a*n+j]-p
            right += guide[b*n+j]-p
        u = wp.length(left)
        v = wp.length(right)
        offset = (0.3/float(n))*wp.min(u, v)*(wp.normalize(left)+wp.normalize(right))
    for j in range(n):
        out[i*n+j] = guide[i*n+j]+offset


@wp.kernel(enable_backward=False)
def _bind_bundle(x: wp.array[wp.vec3], n: int, radius: float, dirty: wp.array[int], loose: wp.array[int]):
    # A twisted yarn can spread when it catches. Beyond the envelope
    # conserve the mean motion and pull the outliers back toward the ply.
    i = wp.tid()
    if loose[i] != 0:
        return
    center = wp.vec3(0.)
    for lane in range(n):
        center += x[i*n+lane]
    center /= float(n)
    widest = float(0.)
    for lane in range(n):
        widest = wp.max(widest, wp.length(x[i*n+lane] - center))
    if widest > radius:
        blend = 0.72*(1.0-radius/widest)
        for lane in range(n):
            idx = i*n+lane
            x[idx] += blend*(center - x[idx])
            dirty[idx] = 1


@wp.kernel(enable_backward=False)
def _inertia(x: wp.array[wp.vec3], velocity: wp.array[wp.vec3], guide: wp.array[wp.vec3],
             old_guide: wp.array[wp.vec3], dt: float, drag: float, compliance: float, out: wp.array[wp.vec3]):
    i = wp.tid()
    # Implicit Euler on a damped spring to a moving target. The damping
    # acts on relative velocity so translating the whole cloth is free.
    z = guide[i]
    out[i] = z + compliance * (drag*(x[i] - old_guide[i]) + (dt*velocity[i] - (z-old_guide[i])))


@wp.kernel(enable_backward=False)
def _stretch(guess: wp.array[wp.vec3], guide: wp.array[wp.vec3],
             neighbors: wp.array[wp.vec2i], inv: wp.array[float], n: int,
             out: wp.array[wp.vec3]):
    i = wp.tid()
    p = guess[i]
    correction = wp.vec3(0.)
    for side in range(2):
        j = neighbors[i][side]
        if j >= 0:
            # NeDO already carries mean axial strain. Resist *additional*
            # extension of this strand rather than doubling yarn stiffness.
            rest = wp.length(guide[i]-guide[j])
            d = guess[j] - p
            length = wp.length(d)
            w = inv[i] / wp.max(inv[i] + inv[j], 1.e-16)
            if length > 1.e-10:
                correction += w * (1.0-rest/length) * d
    out[i] = p + 0.45 * correction


@wp.kernel(enable_backward=False)
def _limit(x: wp.array[wp.vec3], guide: wp.array[wp.vec3], neighbors: wp.array[wp.vec2i],
           inv: wp.array[float], n: int, radius: float, out: wp.array[wp.vec3], dirty: wp.array[int]):
    # A unilateral strain constraint resists accidental elongation during
    # impacts. Allow bending, slack and small independent radial movement.
    i = wp.tid()
    p = x[i]
    correction = wp.vec3(0.)
    for side in range(2):
        j = neighbors[i][side]
        if j >= 0:
            bound = 1.045*wp.length(guide[i] - guide[j]) + 0.12*radius
            d = x[j] - p
            length = wp.length(d)
            if length > bound:
                w = inv[i] / (inv[i] + inv[j])
                correction += w*(1.0-bound/length)*d
    p += 0.84*correction
    offset = guide[i]-p
    reach = wp.length(offset)
    if reach > 3.0*radius:
        p += 0.14*(1.0-3.0*radius/reach)*offset
    if wp.dot(p-x[i], p-x[i]) > 0.0:
        dirty[i] = 1
    out[i] = p


@wp.kernel(enable_backward=False)
def _tension(x: wp.array[wp.vec3], links: wp.array[wp.vec2i], spans: wp.array[wp.vec2i],
             owner: wp.array[int], n: int, reference: wp.array[float], initial: bool,
             strain: wp.array[float]):
    # Segment strain uses the actual arc length along each independent
    # lane. A compressed or sliding neighbour cannot cancel tensile energy.
    e = wp.tid()
    first = spans[e][0]
    half = spans[e][1]
    if owner[first + half] != e:
        return
    total = float(0.)
    for lane in range(n):
        length = float(0.)
        for s in range(first, first+2*half):
            length += wp.length(x[links[s][1]*n+lane] - x[links[s][0]*n+lane])
        if initial:
            reference[e*n+lane] = length
        else:
            ext = wp.max(0., length/wp.max(reference[e*n+lane], 1.e-10)-1.0)
            total += ext*ext
    if not initial:
        strain[e] = wp.max(strain[e], wp.sqrt(total/float(n)))


# Contacts are unordered. Quantize only the scatter, keeping all the
# spring forces and velocities in their original floating point units.
_IMPULSE_SCALE = wp.constant(72057594037927936.0)


@wp.func
def _impulse(d: wp.vec3):
    return wp.vec3l(wp.int64(d[0]*_IMPULSE_SCALE), wp.int64(d[1]*_IMPULSE_SCALE),
                    wp.int64(d[2]*_IMPULSE_SCALE))


@wp.kernel(enable_backward=False)
def _momentum(x: wp.array[wp.vec3], prev: wp.array[wp.vec3], free: wp.array[wp.vec3],
              velocity: wp.array[wp.vec3], edges: wp.array[wp.vec2i], source: wp.array[wp.vec2i],
              alpha: wp.array[float], mobility: wp.array[float], n: int, scale: float, inv_dt: float,
              reaction: wp.array[wp.vec3l]):
    i = wp.tid()
    impulse = wp.vec3(0.)
    for j in range(n):
        idx = i*n+j
        velocity[idx] = (x[idx] - prev[idx]) * inv_dt
        if mobility[idx] > 0.0:
            impulse += (x[idx] - free[idx]) / mobility[idx]
    impulse *= scale * inv_dt
    if wp.dot(impulse, impulse) > 0.0:
        left = source[i][0]
        right = source[i][1]
        if left == right:
            pair = edges[left]
            wp.atomic_add(reaction, pair[0], _impulse(impulse * (1.0-alpha[i])))
            wp.atomic_add(reaction, pair[1], _impulse(impulse * alpha[i]))
        elif left >= 0:
            wp.atomic_add(reaction, edges[left][1], _impulse(impulse))
        else:
            wp.atomic_add(reaction, edges[right][0], _impulse(impulse))


@wp.kernel(enable_backward=False)
def _feedback(velocity: wp.array[wp.vec3], reaction: wp.array[wp.vec3l],
              mass: wp.array[float], pinned: wp.array[wp.bool], max_speed: float):
    i = wp.tid()
    if not pinned[i]:
        q = reaction[i]
        dv = wp.vec3(float(q[0]), float(q[1]), float(q[2])) / (_IMPULSE_SCALE * wp.max(mass[i], 1.e-14))
        velocity[i] += dv * wp.min(1.0, max_speed / wp.max(wp.length(dv), 1.e-12))
    reaction[i] = wp.vec3l()


@wp.kernel(enable_backward=False)
def _open_tips(batch: wp.array[wp.vec4i], spans: wp.array[wp.vec2i], n: int, base: int,
               links: wp.array[wp.vec2i], adjacent: wp.array[wp.vec2i], mobility: wp.array[float],
               copies: wp.array[int], tips: wp.array[int], source: wp.array[wp.vec2i], alpha: wp.array[float],
               neighbor: wp.array[wp.vec2i], tangent: wp.array[wp.vec3], normal: wp.array[wp.vec3],
               x: wp.array[wp.vec3], velocity: wp.array[wp.vec3], guide: wp.array[wp.vec3],
               local: wp.array[wp.vec3], mass: wp.array[float], inv: wp.array[float],
               loose: wp.array[int]):
    # A ring is reserved on the first break. Only the broken lanes gain
    # a new material particle. Unused slots have zero mobility and no
    # incident edges, so they never collide, transmit forces or render.
    i = wp.tid()
    e = batch[i][0]
    b = batch[i][1]
    mask = batch[i][2]
    boundary = spans[e][0]+spans[e][1]
    a = links[(boundary-1)*n][1]//n
    fraction = alpha[a]
    if batch[i][3] != 0:
        copies[b-base] = a
        tips[e] = b
        source[b] = source[a]
        alpha[b] = fraction
        neighbor[b] = neighbor[a]
        tangent[b] = tangent[a]
        normal[b] = normal[a]
        mass[b] = 0.0
        for lane in range(n):
            u = a*n+lane
            v = b*n+lane
            local[v] = local[u]
            x[v] = x[u]
            velocity[v] = velocity[u]
            guide[v] = guide[u]
            adjacent[v] = wp.vec2i(-1, -1)
            mobility[v] = 0.0
    loose[a] = loose[a] | mask
    loose[b] = loose[a]
    norm = inv[a] * mass[a]
    moved = float(0.)
    for lane in range(n):
        if mask & (1 << lane) != 0:
            u = a*n+lane
            v = b*n+lane
            edge = boundary*n+lane
            following = links[edge][1]
            links[edge] = wp.vec2i(v, following)
            adjacent[following] = wp.vec2i(v, adjacent[following][1])
            adjacent[u] = wp.vec2i(adjacent[u][0], -1)
            adjacent[v] = wp.vec2i(-1, following)
            x[v] = x[u]
            velocity[v] = velocity[u]
            guide[v] = guide[u]
            mobility[v] = mobility[u]/(1.0-fraction)
            mobility[u] /= fraction
            moved += norm/(float(n)*mobility[v])
    mass[b] += moved
    mass[a] -= moved
    inv[a] = norm/mass[a]
    inv[b] = norm/mass[b]


@wp.kernel(enable_backward=False)
def _unload(copies: wp.array[int], base: int, n: int, masks: wp.array[int],
            source: wp.array[wp.vec2i], spans: wp.array[wp.vec2i], edges: wp.array[wp.vec2i],
            pitch: wp.array[float], rings: wp.array[wp.vec2i], alpha: wp.array[float],
            x: wp.array[wp.vec3], radius: float, guide: wp.array[wp.vec3]):
    # A failed strand no longer follows the tensile strain of its intact
    # neighbours. Its free tips recoil toward their own endpoint. Distribute
    # the released extension along both arms, preserving winding and slip.
    i = wp.tid()
    a = copies[i]
    b = base+i
    e = source[a][0]
    half = spans[e][1]
    mid = spans[e][0]+half
    pair = edges[e]
    left = x[pair[0]]
    axis = x[pair[1]] - left
    length = wp.length(axis)
    t = wp.normalize(axis)
    partial = source[a][1] == e
    f = alpha[a]
    # Once NeDO splits the carrier it supplies the free-end motion.
    # Keep only the material offset between cuts through the thickness.
    extension = wp.max(0.0, length-pitch[e]) if partial else 0.0
    right = t
    if not partial:
        other = edges[source[b][1]]
        right = wp.normalize(x[other[1]]-x[other[0]])
    for lane in range(n):
        if masks[a] & (1 << lane) != 0:
            spread = (float(lane)/float(n-1)-0.5)*wp.min(1.6*radius, .12*pitch[e])
            dl = wp.min(f*extension, .65*length*f) + spread
            dr = wp.min((1.0-f)*extension, .65*length*(1.0-f)) - spread
            guide[a*n+lane] -= t*dl
            guide[b*n+lane] += right*dr
            for s in range(1, half):
                decay = 1.0-float(s)/float(half)
                guide[rings[mid-s][0]*n+lane] -= t*(decay*dl)
                guide[rings[mid+s][0]*n+lane] += right*(decay*dr)


@wp.kernel(enable_backward=False)
def _split(twins: wp.array[wp.vec2i], spans: wp.array[wp.vec2i], tips: wp.array[int],
           links: wp.array[wp.vec2i], owner: wp.array[int], neighbor: wp.array[wp.vec2i],
           source: wp.array[wp.vec2i], alpha: wp.array[float]):
    # One new ring per severed bundle. Every interval keeps its ID, so
    # neither the BVH nor any unaffected particle has to be reallocated.
    i = wp.tid()
    left = twins[i][0]
    right = twins[i][1]
    first = spans[left][0]
    half = spans[left][1]
    boundary = first + half
    end = boundary + half
    a = links[boundary][0]
    b = tips[left]
    fraction = alpha[a]
    next_ring = links[boundary][1]
    last = links[end-1][1]
    links[boundary] = wp.vec2i(b, next_ring)
    # Only the incoming edge writes the shared endpoint. Its outgoing
    # neighbour remains valid even if that segment is cut in this batch.
    neighbor[next_ring] = wp.vec2i(b, neighbor[next_ring][1])
    neighbor[a] = wp.vec2i(neighbor[a][0], -1)
    neighbor[b] = wp.vec2i(-1, next_ring)
    source[last] = wp.vec2i(right, source[last][1])
    source[a] = wp.vec2i(left, -1)
    source[b] = wp.vec2i(-1, right)
    alpha[a] = 0.0
    alpha[b] = 0.0
    for s in range(first, boundary-1):
        ring = links[s][1]
        alpha[ring] /= fraction
    for s in range(boundary, end):
        owner[s] = right
        if s > boundary:
            ring = links[s][0]
            source[ring] = wp.vec2i(right, right)
            alpha[ring] = (alpha[ring]-fraction)/(1.0-fraction)


class SpatialFibers:
    def __init__(self, bundle, positions, fingers=None, *, coupled=False):
        self.bundle = bundle
        self.top = top = bundle.top
        self.device = positions.device
        self.n = bundle.n
        self.launcher = KernelLauncher()
        self.cuts = 0
        self.stages = {}
        cfg = top.cfg
        layout = _material(bundle)
        self.base = self.rings = len(layout["source"])
        reserve = min(len(top.bonds), cfg.limit * (cfg.frames - 1)) if cfg.tearing else 0
        capacity = self.base + reserve

        def tensor(values):
            return torch.as_tensor(np.ascontiguousarray(values), device=self.device)

        def padded(name):
            data = layout[name]
            buf = np.empty((capacity, *data.shape[1:]), data.dtype)
            buf[:self.base] = data
            return tensor(buf)

        self.links = tensor(layout["links"])
        self.spans = tensor(layout["spans"])
        self.owner = tensor(layout["owner"])
        self.source = padded("source")
        self.alpha = padded("alpha")
        self.neighbor = padded("neighbor")
        self.mass = padded("weight")
        self.inv = torch.empty_like(self.mass)
        self.norm = float(np.median(layout["weight"]))
        self.inv[:self.base] = self.norm / self.mass[:self.base]
        self.scale = self.norm / self.n
        lanes = torch.arange(self.n, device=self.device, dtype=torch.int32)[None, :, None]
        self.endpoints = (self.links[:, None, :]*self.n+lanes).reshape(-1, 2)
        adj = self.neighbor[:, None, :]
        self.adjacent = torch.where(adj >= 0, adj*self.n+lanes, -1).reshape(-1, 2)
        self.mobility = self.inv.repeat_interleave(self.n)
        self.loose = self.links.new_zeros(capacity)
        self.tips = self.links.new_full((len(self.spans),), -1)
        self.rows = {}
        self.masks = {}
        self.completed = 0
        self.failures = 0
        self.births = []
        self.tangent = padded("tangent")
        self.normal = padded("normal")
        self.copies = self.source.new_empty(reserve)
        self.local = padded("local").reshape(-1, 3)
        slope = math.tau * cfg.fiber_twist * bundle.radius
        self.radius = .89 * (cfg.radius - bundle.radius) / math.hypot(1., slope)
        self.reaction = positions.new_zeros((len(top.rest)+2*reserve, 3), dtype=torch.int64)
        self.velocity = positions.new_zeros((capacity*self.n, 3))
        self.guide, self.old_guide, self.x, self.prev, self.free, self.guess = [
            torch.empty_like(self.velocity) for _ in range(6)]
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self._pose(positions)
        self.x.copy_(self.guide)
        self.fingers = fingers
        if not coupled:
            FiberScene([self])

    def relaxed(self):
        """Freeze the relaxed initial pose for reference strain."""
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self.launcher.launch(_rest, self.particles, [
                (self.x, wp.vec3), (self.guide, wp.vec3), (self.tangent, wp.vec3),
                (self.normal, wp.vec3), self.n, (self.local, wp.vec3)])

        if self.top.cfg.tearing:
            self.reference = self.x.new_empty(len(self.spans)*self.n)
            self.measure(initial=True)

    def measure(self, initial=False):
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self.launcher.launch(_tension, len(self.spans), [
                (self.x, wp.vec3), (self.links, wp.vec2i), (self.spans, wp.vec2i),
                self.owner, self.n, self.reference, initial, self.bundle.strain])

    @property
    def particles(self):
        return self.n * self.rings

    def _pose(self, positions):
        smooth = self.top.cfg.stitch
        raw = self.guess if smooth else self.guide
        self.launcher.launch(_guides, self.rings, [
            (positions, wp.vec3), (self.bundle.energy.pairs, wp.vec2i), self.bundle.slip,
            (self.source, wp.vec2i), self.alpha, (self.tangent, wp.vec3),
            (self.normal, wp.vec3), (self.local, wp.vec3), self.n, (raw, wp.vec3)])
        if smooth:
            self.launcher.launch(_round_knots, self.rings, [
                (raw, wp.vec3), (self.neighbor, wp.vec2i), self.n, (self.guide, wp.vec3)])

    def release(self, masks, frame, substep):
        """Split only newly failed material lanes. Never overwrite an old tip."""
        batch = []
        for e, mask in masks:
            e = int(e)
            bits = int(mask) & ~self.masks.get(e, 0)
            if not bits:
                continue
            new = e not in self.rows
            if new:
                if self.cuts >= len(self.copies):
                    raise ValueError("Exceeded the configured per-frame tear budget")
                self.rows[e] = self.rings
                self.rings += 1
                self.cuts += 1
            row = self.rows[e]
            self.masks[e] = self.masks.get(e, 0) | bits
            self.births.append((frame, substep, e, row, bits))
            self.failures += bits.bit_count()
            batch.append((e, row, bits, int(new)))
        if batch:
            ids = torch.as_tensor(batch, dtype=torch.int32, device=self.device)
            with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
                self.launcher.launch(_open_tips, len(ids), [
                    (ids, wp.vec4i), (self.spans, wp.vec2i), self.n, self.base,
                    (self.endpoints, wp.vec2i), (self.adjacent, wp.vec2i), self.mobility, self.copies,
                    self.tips, (self.source, wp.vec2i), self.alpha, (self.neighbor, wp.vec2i),
                    (self.tangent, wp.vec3), (self.normal, wp.vec3), (self.x, wp.vec3),
                    (self.velocity, wp.vec3), (self.guide, wp.vec3), (self.local, wp.vec3),
                    self.mass, self.inv, self.loose])

    def split(self):
        twins = self.top.twins[self.completed:]
        if not twins:
            return
        # When individual damage is off all lanes fail simultaneously.
        self.release(((e, (1 << self.n)-1) for e, _ in twins), 0, 0)
        ids = torch.as_tensor(twins, dtype=torch.int32, device=self.device)
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self.launcher.launch(_split, len(ids), [
                (ids, wp.vec2i), (self.spans, wp.vec2i), self.tips,
                (self.links, wp.vec2i), self.owner, (self.neighbor, wp.vec2i),
                (self.source, wp.vec2i), self.alpha])
        self.completed += len(ids)

    def _stage(self, function, positions=None):
        if not self.contacts.use_graph:
            function(positions)
            return
        # Guides alternate every substep. Keep just the two current
        # descriptors per stage. A split or a replacing NeDO buffer
        # invalidates the corresponding captured pointers and counts.
        slot = (function.__name__, self.guide.data_ptr())
        stamp = (self.rings,)
        if positions is not None:
            stamp += (positions.data_ptr(), self.bundle.energy.pairs.data_ptr(),
                      self.bundle.energy.slack.data_ptr(), self.bundle.slip.data_ptr())
        previous = self.stages.get(slot)
        if previous is None or stamp != previous[0]:
            stream = self.contacts.stream
            with (wp.ScopedStream(stream, sync_enter=False, sync_exit=False),
                  wp.ScopedCapture(stream=stream, force_module_load=False) as captured):
                function(positions)
            self.stages[slot] = (stamp, captured.graph)
        wp.capture_launch(self.stages[slot][1], stream=warp_stream(self.device))

    def _predict(self, positions):
        cfg = self.top.cfg
        self._pose(positions)
        if self.cuts and cfg.fiber_breaks:
            self.launcher.launch(_unload, self.cuts, [
                self.copies, self.base, self.n, self.loose, (self.source, wp.vec2i), (self.spans, wp.vec2i),
                (self.bundle.energy.pairs, wp.vec2i), self.bundle.energy.slack, (self.links, wp.vec2i),
                self.alpha, (positions, wp.vec3), self.radius, (self.guide, wp.vec3)])
        drag = 1. + 1800. * cfg.dt
        compliance = 1. / (drag + (490. * cfg.dt)**2)
        self.launcher.launch(_inertia, self.particles, [
            (self.prev, wp.vec3), (self.velocity, wp.vec3), (self.guide, wp.vec3),
            (self.old_guide, wp.vec3), cfg.dt, drag, compliance, (self.guess, wp.vec3)])
        self.launcher.launch(_stretch, self.particles, [
            (self.guess, wp.vec3), (self.guide, wp.vec3), (self.adjacent, wp.vec2i),
            self.mobility, self.n, (self.x, wp.vec3)])
        dirty = self.dirty
        envelope = [(self.x, wp.vec3), self.n, 1.3*cfg.radius, dirty, self.loose]
        self.launcher.launch(_bind_bundle, self.rings, envelope)

    def _limit_strain(self, _):
        dirty = self.dirty
        envelope = [(self.x, wp.vec3), self.n, 1.3*self.top.cfg.radius, dirty, self.loose]
        common = [(self.guide, wp.vec3), (self.adjacent, wp.vec2i), self.mobility, self.n, self.radius]
        for _ in range(2):
            self.launcher.launch(_bind_bundle, self.rings, envelope)
            self.launcher.launch(_limit, self.particles, [(self.x, wp.vec3), *common, (self.guess, wp.vec3), dirty])
            self.launcher.launch(_limit, self.particles, [(self.guess, wp.vec3), *common, (self.x, wp.vec3), dirty])

    def predict(self, state, packet):
        if self.packet is not None:
            self.packet.copy_(packet)
        self.guide, self.old_guide = self.old_guide, self.guide
        self.prev[:self.particles].copy_(self.x[:self.particles])
        self._stage(self._predict, state.positions)
        self.free[:self.particles].copy_(self.x[:self.particles])

    def feedback(self, state, solver):
        cfg = self.top.cfg
        self.launcher.launch(_momentum, self.rings, [
            (self.x, wp.vec3), (self.prev, wp.vec3), (self.free, wp.vec3), (self.velocity, wp.vec3),
            (self.bundle.energy.pairs, wp.vec2i), (self.source, wp.vec2i), self.alpha,
            self.mobility, self.n, self.scale, 1./cfg.dt, (self.reaction, wp.vec3l)])
        model = solver.model
        self.launcher.launch(_feedback, len(self.top.rest), [
            (state.velocity, wp.vec3), (self.reaction, wp.vec3l), model.vertex_mass, model.pinned,
            min(0.2*self.top.spacing, cfg.radius) / cfg.dt])
        # NeDO's graph can retain its own velocity storage between
        # steps. Keep the next predictor and the host snapshot in sync.
        graph = solver.iteration_graph
        if graph is not None and graph.is_resident(state, (None, None)):
            graph.state.velocity.copy_(state.velocity)

    def step(self, state, solver, packet=None):
        self.scene.step([(state, solver, packet)])

    def finish(self):
        self.scene.finish()

    def report(self):
        from collections import Counter
        batches = Counter(e for _, _, e, _, _ in self.births)
        return dict(particles=self.base*self.n+self.failures, segments=len(self.links)*self.n,
                    independent_breaks=self.top.cfg.fiber_breaks, broken_plies=self.failures,
                    partially_torn=self.cuts-self.completed, affected_bundles=self.cuts,
                    staggered_bundles=sum(count > 1 for count in batches.values()),
                    first_ply_break=self.births[0][0] if self.top.cfg.fiber_breaks and self.births else None,
                    radius_mm=self.radius*1000., iterations=self.scene.iterations, objects=len(self.scene.members),
                    **self.contacts.report())
