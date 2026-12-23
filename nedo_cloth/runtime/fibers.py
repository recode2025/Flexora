"""Reduced multi-filament yarn. One GPU work item per real yarn segment.

Each of n strands has an axial slider between two half springs. Turning
the yarn takes up length on one side of a bend and releases it on the
other. Adjacent strands share a dry contact around the cross-section.
The NeDO vertices carry the common transverse and mean axial modes.
"""
import math

import numpy as np
import torch
import warp as wp

from nedo.warp_utils import KernelLauncher, warp_stream
from .mesh import unit_vectors


def phases(top):
    """Material angle in radians at each segment's A endpoint."""
    start = np.zeros(len(top.bonds), np.float64)
    if (top.cfg.stitch or hasattr(top, "strand_rings")) and top.cfg.fiber_twist:
        # Traverse each directed course once, including UV seams and rings.
        a, b = getattr(top, "strand_rings", top.bonds).T
        out = np.full(max(a.max(), b.max())+1, -1, np.int32)
        out[a] = np.arange(len(a))
        following = out[b].tolist()
        heads = np.flatnonzero(~np.isin(a, b)).tolist()
        seen = bytearray(len(a))
        length = top.pitch.tolist()
        for e in heads + list(range(len(a))):
            distance = 0.
            while e >= 0 and not seen[e]:
                start[e] = distance
                seen[e] = 1
                distance += length[e]
                e = following[e]
    return np.remainder(start * (math.tau * top.cfg.fiber_twist), math.tau).astype(np.float32)


def continuations(top):
    """Follow physical yarns through a knot, never a diagonal or an interlock.

    A course has valence <= 2. For arbitrary nets, use the straightest
    outgoing leg in the rest pose. Treat fans over eight as clamped.
    Entries are *edge IDs*, to redirect the correct half when a leg breaks.
    """
    if hasattr(top, "strand_rings"):
        enter, exit = top.strand_rings.T
        incidence = np.full((int(top.strand_rings.max())+1, 2), -1, np.int32)
        incidence[exit, 0] = incidence[enter, 1] = np.arange(len(enter), dtype=np.int32)
        return np.column_stack((incidence[enter, 0], incidence[exit, 1]))
    a, b = top.bonds.T
    nodes = np.concatenate((a, b))
    order = nodes.argsort(kind="stable")
    degree = np.bincount(nodes)
    start = (degree.cumsum() - degree)[nodes]
    tangent = unit_vectors(top.rest[b] - top.rest[a])
    directions = np.concatenate((tangent, -tangent))
    other = np.full(len(nodes), -1, np.int32)
    best = np.full(len(nodes), np.inf, np.float32)
    for slot in range(min(8, int(degree.max()))):
        ids = np.flatnonzero((degree[nodes] > slot) & (degree[nodes] <= 8))
        candidate = order[start[ids] + slot]
        score = np.einsum("ij,ij->i", directions[ids], directions[candidate])
        take = (candidate != ids) & (score < best[ids])
        best[ids[take]] = score[take]
        other[ids[take]] = candidate[take] % len(a)
    return other.reshape(2, -1).T.copy()


# Keep the impulse and slip vectors local to a single work item. Only
# persistent displacements are stored globally, in a coalesced SoA.
_Vec8 = wp.types.vector(length=8, dtype=wp.float32)


@wp.func
def _bend(p: wp.array[wp.vec3], a: int, b: int, adj: int, edges: wp.array[wp.vec2i]):
    if adj < 0:
        return 0.0
    pair = edges[adj]
    c = pair[0] + pair[1] - a
    # 2 sin(turn / 2), invariant under rigid motions, finite at a hairpin.
    return wp.length(wp.normalize(p[c] - p[a]) + wp.normalize(p[b] - p[a]))


@wp.func
def _slide(drive: _Vec8, n: int, limit: float, failed: int):
    # u = goal - previous, in metres. The common mode is already in
    # NeDO. Solve min 0.5*||v-u||^2 + limit*sum|v[j]-v[j+1]| for the
    # relative INCREMENT v. A constant u is excluded by construction.
    # The static solution requires a feasible set of ring impulses:
    # cumulative sums, up to an arbitrary constant on a closed ring.
    prefix = float(0.0)
    low = float(0.0)
    high = float(0.0)
    for j in range(n - 1):
        prefix += drive[j]
        high = wp.max(high, prefix)
        low = wp.min(low, prefix)
    if failed == 0 and high - low <= wp.where(n == 2, limit, 2.0 * limit) + 1.0e-10:
        return _Vec8()
    if limit <= 0.0:
        return drive
    bound = 0.8 * limit  # dynamic coefficient
    v = drive
    impulse = _Vec8()
    links = wp.where(n == 2, 1, n)
    # Projected Gauss-Seidel on neighbouring pairs only. Each update
    # conserves the sum of displacements and opposes relative motion.
    for sweep in range(6):
        for j in range(links):
            k = wp.where(j + 1 == n, 0, j + 1)
            if failed & ((1 << j) | (1 << k)) != 0:
                continue
            old = impulse[j]
            impulse[j] = wp.clamp(old + 0.5 * (v[j] - v[k]), -bound, bound)
            step = impulse[j] - old
            v[j] -= step
            v[k] += step
    return v


@wp.kernel(enable_backward=False)
def _advance(x: wp.array[wp.vec3], rest: wp.array[wp.vec3], edges: wp.array[wp.vec2i],
             adj: wp.array[wp.vec2i], pitch: wp.array[float], base: wp.array[float],
             n: int, r: float, omega: float, mu: float, theta: wp.array[float], slip: wp.array2d[float],
             k: wp.array[float], ratio: wp.array[float], strain: wp.array[float], stats: wp.array2d[float],
             frayed: wp.array[int], lane_strain: wp.array2d[float]):
    i = wp.tid()
    failed = int(0)
    if i < frayed.shape[0]:
        failed = frayed[i]
    a = edges[i][0]
    b = edges[i][1]
    left = adj[i][0]
    right = adj[i][1]
    length = wp.max(pitch[i], 1.0e-10)
    ext = wp.length(x[b] - x[a]) / length - 1.0
    angle_a = _bend(x, a, b, left, edges)
    angle_b = _bend(x, b, a, right, edges)
    da = angle_a - _bend(rest, a, b, left, edges)
    db = angle_b - _bend(rest, b, a, right, edges)
    radius = wp.min(r, 0.24 * length)
    # Each bend is shared by two segments. A slider takes half of the
    # differential length demand between the two arms of the segment.
    delta = 0.25 * radius
    drive = _Vec8()
    mean = float(0.0)
    live = int(0)
    for j in range(n):
        if failed & (1 << j) != 0:
            continue
        live += 1
        phase = theta[i] + 6.28318530718 * float(j) / float(n)
        goal = delta * (da * wp.cos(phase) - db * wp.cos(phase + omega * length))
        drive[j] = goal - slip[j, i]
        mean += drive[j]
    for j in range(n):
        if failed & (1 << j) == 0:
            drive[j] -= mean / float(live)

    # Contact pressure is a reduced estimate: packing preload plus the
    # radial component of tension from wrapping and helical curvature.
    # Divide by the slider stiffness 4*k/n to put the bound in metres.
    helix = omega * radius
    wrap = 0.25 * (angle_a + angle_b) + helix * omega * length / (1.0 + helix * helix)
    normal = 0.025 * radius + wp.min(1.0, wrap) * wp.max(ext, 0.0) * length
    limit = 0.25 * mu * normal
    v = _slide(drive, n, limit, failed)
    peak = float(0.0)
    shear2 = float(0.0)
    sliding = float(0.0)
    amplitude = float(0.0)
    for j in range(n):
        if failed & (1 << j) != 0:
            continue
        slip[j, i] += v[j]
        residual = 2.0 * (drive[j] - v[j]) / length
        if i < frayed.shape[0]:
            lane_strain[j, i] = wp.max(0.0, ext + wp.abs(residual))
        peak = wp.max(peak, wp.abs(residual))
        shear2 += residual * residual
        amplitude = wp.max(amplitude, wp.abs(slip[j, i]))
        if n > 2 or j == 0:
            q = wp.where(j + 1 == n, 0, j + 1)
            if failed & (1 << q) == 0:
                sliding += wp.abs(v[j] - v[q])
    # Mean squared strain of the two arms is ext^2 + residual^2.
    # A soft toe region stiffens as crimp is pulled out. Lag the secant
    # through the next NeDO solve, preserving its original diagonal bound.
    equivalent = wp.sqrt(ext * ext + shear2 / float(live))
    ratio[i] = (1.0 - 0.28 * 0.06 / (0.06 + equivalent)) * (float(live)/float(n))
    stiffness = base[i] * ratio[i]
    k[i] = stiffness
    strain[i] = wp.max(0.0, ext + peak)
    stats[0, i] = wp.max(stats[0, i], amplitude)
    stats[1, i] += sliding
    stats[2, i] += 4.0 * stiffness / float(n) * 0.8 * limit * sliding


class FiberBundle:
    """Solve once per damage interval, outside neural iterations and capture.

    Warmups and graph replays must never integrate irreversible slip twice.
    No fiber data crosses the PCIe bus during a solve except the usual one
    strain per original bond when tearing is enabled.
    """

    def __init__(self, top, energy):
        self.top = top
        self.launcher = KernelLauncher()
        self.device = energy.k.device
        self.n = top.cfg.fiber_count
        width = len(top.bonds) if top.cfg.fiber_breaks else 0
        self.frayed = energy.pairs.new_zeros(width)
        self.lane_strain = energy.k.new_zeros((self.n, width))
        self.radius = top.cfg.radius / (1 + math.sin(math.pi / self.n))
        self.count = 0
        self.slip = energy.k.new_zeros((self.n, 0))
        self.stats = energy.k.new_zeros((3, 0))
        self.ratio = energy.k.new_empty(0)
        self.host = torch.empty(len(top.bonds), device="cpu", pin_memory=True)
        self.neighbors = continuations(top)
        self.angles = phases(top)
        self.bind(energy)

    def bind(self, energy):
        """Refresh pointers after a cut or capacity growth. Preserve history."""
        top = self.top
        count = len(top.edges)
        capacity = len(energy.k) - len(top.braces)
        if self.slip.shape[1] < capacity:
            old = self.slip.shape[1]
            self.slip = torch.nn.functional.pad(self.slip, (0, capacity - old))
            self.stats = torch.nn.functional.pad(self.stats, (0, capacity - old))
            self.ratio = torch.nn.functional.pad(self.ratio, (0, capacity - old), value=.72)
            self.adj = energy.pairs.new_empty((capacity, 2))
            self.strain = energy.k.new_empty(capacity)
            self.base = energy.k.new_empty(capacity)
            self.theta = energy.k.new_empty(capacity)
        if self.count and count > self.count:
            # Clamp the new free ends to their own half, and keep the
            # accumulated slip strain (displacement / rest length).
            new = top.twins[self.count - len(top.bonds):]
            ids = np.asarray(new, np.int32)[:, 0]
            a, b = top.edges[ids].T
            length = np.linalg.norm(top.rest[a] - top.rest[b], axis=1)
            angle = self.angles[ids] + length * (math.tau * top.cfg.fiber_twist)
            self.angles = np.concatenate((self.angles, angle.astype(np.float32)))
            parent = torch.as_tensor(ids, device=self.device, dtype=torch.long)
            tails = slice(self.count, count)
            part = energy.slack[parent] / (energy.slack[parent] + energy.slack[tails])
            old = self.slip[:, parent]
            self.slip[:, tails] = old * (1.0 - part)
            self.slip[:, parent] = old * part
            self.ratio[tails] = self.ratio[parent]
            more = np.full((len(ids), 2), -1, np.int32)
            more[:, 1] = self.neighbors[ids, 1]
            self.neighbors[ids, 1] = -1
            self.neighbors = np.concatenate((self.neighbors, more))
            # All far-side references to the original B endpoint now
            # terminate on the appended edge, including simultaneous cuts.
            redirect = np.arange(count, dtype=np.int32)
            redirect[ids] = np.arange(self.count, count, dtype=np.int32)
            for side in (0, 1):
                linked = self.neighbors[:, side]
                e = np.flatnonzero((linked >= 0) & (redirect[linked] != linked))
                changed = e[top.edges[e, side] == top.bonds[linked[e], 1]]
                linked[changed] = redirect[linked[changed]]
        self.adj[:count].copy_(torch.from_numpy(self.neighbors))
        self.base[:count].copy_(energy.k[:count])
        self.theta[:count].copy_(torch.from_numpy(self.angles))
        energy.k[:count].mul_(self.ratio[:count])
        self.count = count
        self.energy = energy

    def advance(self, positions, *, read=True):
        cfg = self.top.cfg
        e = self.energy
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self.launcher.launch(_advance, self.count, [
                (positions, wp.vec3), (e.model.rest, wp.vec3), (e.pairs, wp.vec2i),
                (self.adj, wp.vec2i), e.slack, self.base, self.n, self.radius,
                math.tau * cfg.fiber_twist, cfg.fiber_friction, self.theta, self.slip,
                e.k, self.ratio, self.strain, self.stats, self.frayed, self.lane_strain])
        if read and cfg.tearing:
            return self.host.copy_(self.strain[:len(self.host)]).numpy()

    def report(self):
        values = self.stats[:, :self.count]
        peak, distance, work, active = torch.stack((
            values[0].max(), values[1].sum(), values[2].sum(), (values[1] > 1.e-9).sum())).tolist()
        return dict(count=self.n, friction=self.top.cfg.fiber_friction, twist=self.top.cfg.fiber_twist,
                    geometry=self.top.cfg.fiber_geometry, sliding_segments=int(active),
                    max_slip_mm=peak * 1000.0, relative_travel_m=distance, friction_work_j=work)
