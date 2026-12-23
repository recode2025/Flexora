"""Irreversible fracture of a triangle membrane or a graph of individual yarns.

The evolving mesh uses stable vertex IDs. A crack removes adjacency between
corners, never an entire triangle. New vertices carry a two-parent interpolation
rule for both state transfer and reconstructing frames before the split.
"""
from heapq import heappop, heappush

import numpy as np

from .mesh import unit_vectors


def lengths(x):
    return np.sqrt(np.einsum("...i,...i->...", x, x))


def interpolate_new(values, births):
    """Append children. A child may itself be split later in the same event."""
    if not len(births):
        return values
    result = np.empty((len(values) + len(births), *values.shape[1:]), values.dtype)
    result[:len(values)] = values
    for i, (a, b, mix) in enumerate(births, len(values)):
        result[i] = result[a] if a == b else result[a] + mix * (result[b] - result[a])
    return result


def _interior_edges(faces):
    # Keep the corner on either side of each topological edge in source order.
    n = faces.size
    flat = faces.ravel()
    nxt = np.roll(np.arange(n, dtype=np.int32).reshape(-1, 3), -1, axis=1).ravel()
    low = np.where(flat < flat[nxt], np.arange(n, dtype=np.int32), nxt)
    high = np.where(flat < flat[nxt], nxt, np.arange(n, dtype=np.int32))
    keys = flat[low].astype(np.int64) * (int(flat.max()) + 1) + flat[high]
    order = np.argsort(keys, kind="stable")
    shared = np.flatnonzero(np.diff(keys[order]) == 0)
    if np.any(np.diff(shared) == 1):
        raise ValueError("Non-manifold cloth edge. Split edges shared by more than two faces.")
    index = np.column_stack((order[shared], order[shared + 1]))
    # One representative half-edge per original edge for cheap graph refresh.
    primary = np.ones(len(order), bool)
    primary[shared + 1] = False
    representatives = order[primary]
    return (np.stack((low[index], high[index], nxt[nxt[index]]), axis=2),
            np.column_stack((low[representatives], high[representatives])))


def _grain(mesh, axis):
    fallback = unit_vectors(np.broadcast_to(mesh.axis, (len(mesh.faces), 3)))
    if axis not in ("U", "V"):
        return fallback
    uv = mesh.uv
    xyz = mesh.rest[mesh.faces]
    first, second = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    determinant = first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0]
    other = 0 if axis == "V" else 1
    direction = ((xyz[:, 2] - xyz[:, 0]) * first[:, other, None] -
                 (xyz[:, 1] - xyz[:, 0]) * second[:, other, None])
    return np.where((np.abs(determinant) > 1e-12)[:, None], unit_vectors(direction), fallback)


class Damage:
    """One normalized tensile limit per original bond. Fatigue integrates seconds."""

    def __init__(self, mesh, settings, bonds, direction_scale):
        self.cfg = settings
        self.bonds = bonds
        self.mesh = mesh
        self.rest = mesh.rest
        self.faces = mesh.faces.copy()
        self.edges = mesh.edges.copy()
        self.births = []
        self.pin = mesh.pin.copy()
        self.original = np.arange(len(mesh.rest), dtype=np.int32)
        self.rng = np.random.default_rng(settings.seed)
        weak = mesh.weak[bonds].mean(axis=1)
        scatter = self.rng.uniform(-settings.scatter, settings.scatter, len(bonds))
        self.threshold = np.maximum(0.01, (settings.tear_ratio - 1) * direction_scale *
                                    (1.0 - 0.72 * weak) * (1.0 + scatter)).astype(np.float32)
        self.broken = np.zeros(len(bonds), bool)
        self.blocked = np.zeros(len(bonds), bool)
        if settings.protect_pins:
            self.blocked = mesh.pin[bonds].any(axis=1)
        self.fatigue = np.zeros(len(bonds), np.float32)
        self.degree = np.zeros(len(mesh.rest), dtype=np.int32)
        self.tip_scale = np.ones(len(bonds), dtype=np.float32)
        self.peak = 0.0

    def choose(self, strain, seconds, budget):
        """Rank by stress concentration, then stable bond ID. Bound work per output frame."""
        if not len(strain):
            return np.empty(0, dtype=np.int32)
        valid = ~(self.broken | self.blocked)
        self.peak = max(self.peak, float(np.max(strain, where=valid, initial=0)))
        score = strain / (self.threshold * self.tip_scale)
        score[~valid] = 0
        if self.cfg.fatigue > 0:
            # Below 72% of the local strength, a long hold never causes a tear.
            load = np.clip((score - 0.72) / 0.28, 0.0, 1.0)
            self.fatigue += (seconds / self.cfg.fatigue) * load * load
        ids = np.flatnonzero(valid & ((score >= 1.0) | (self.fatigue >= 1.0)))
        if not len(ids) or budget <= 0:
            return ids[:0]
        priority = score[ids] + 0.12 * np.minimum(self.fatigue[ids], 1.0)
        if len(ids) > budget * 8:
            # Partial selection avoids a full sort when a uniformly pulled swatch fails.
            pivot = np.partition(priority, -budget * 8)[-budget * 8]
            keep = np.flatnonzero(priority >= pivot)
            ids, priority = ids[keep], priority[keep]
        order = np.lexsort((ids, -priority))
        return ids[order[:budget]]

    def _commit(self, chosen, births):
        self.broken[chosen] = True
        np.add.at(self.degree, self.bonds[chosen].ravel(), 1)
        self.rest = interpolate_new(self.rest, births)
        self.births.extend(births)


class Surface(Damage):
    def __init__(self, mesh, settings):
        self.corners, self.primary = _interior_edges(mesh.faces)
        c = self.corners
        self.hinge_corners = np.column_stack((c[:, 0, 2], c[:, 1, 2], c[:, 0, :2]))
        flat = mesh.faces.ravel()
        bonds = flat[c[:, 0, :2]]
        tangent = mesh.rest[bonds[:, 1]] - mesh.rest[bonds[:, 0]]
        self.pitch = lengths(tangent)
        self.unit = unit_vectors(tangent)
        fiber = _grain(mesh, settings.grain)[c[:, :, 0] // 3]
        self.alignment = np.clip(np.einsum("eij,ej->ei", fiber, self.unit)**2, 0, 1).mean(axis=1)
        factor = 1.0 + settings.anisotropy * (1.0 - self.alignment) * (2.4 if settings.knit else 1.0)
        super().__init__(mesh, settings, bonds, factor)
        if settings.protect_pins:
            # The strain sample spans two triangles. Protect its full support
            # at the clamp, including the two opposite vertices, so an abrupt
            # Dirichlet boundary cannot unzip its first row of elements.
            self.blocked |= mesh.pin[flat[c[:, :, 2]]].any(axis=1)

        # Project the opposite corners along the fixed rest edge. Their local
        # transverse extensions measure crack opening without mistaking rigid
        # rotations, bending, or pure along-seam stretch for tensile failure.
        off = mesh.rest[flat[c[:, :, 2]]] - mesh.rest[bonds[:, :1]]
        self.q = np.einsum("eij,ej->ei", off, tangent) / self.pitch[:, None]**2
        self.inv_h = 1 / np.maximum(lengths(off - self.q[..., None] * tangent[:, None]), 1e-10)

        # Two links per triangle corner join the incident face fan at a vertex.
        self.neighbor = np.full((flat.size, 2), -1, np.int32)
        self.link = np.full_like(self.neighbor, -1)
        for side in (0, 1):
            for end in (0, 1):
                origin, target = c[:, side, end], c[:, 1 - side, end]
                # Outgoing and incoming half-edges have distinct slots even
                # when both are processed in the same vectorized assignment.
                slot = ((origin + 1) % 3 != c[:, side, 1 - end] % 3).astype(np.int32)
                self.neighbor[origin, slot] = target
                self.link[origin, slot] = np.arange(len(c), dtype=np.int32)
        self.rungs = []
        self.rung_limit = []
        self.opening = None
        self.rung_birth = []
        self.rung_death = []
        self.live_rungs = np.empty(0, np.int32)
        self.rung_segments = (min(12, 4 * settings.checks)
                              if settings.knit and settings.ladders and len(mesh.body_faces) else 1)
        self.route_scale = None
        self.routes = None
        self.tip_axis = np.zeros_like(mesh.rest)

    def _opening(self, bond):
        """Taper the draw limit around the first cut in rest-surface distance.

        Walk only edges within nine local pitches. A fold or a second layer
        close in world coordinates must not inherit the primary hole.
        """
        pitch = float(self.pitch[bond])
        radius = self.cfg.run_opening * 9.0 * pitch
        a, b = self.bonds[bond]
        points = self.mesh.rest
        center = .5 * (points[a] + points[b])
        near = lengths(points - center) < radius
        near[a] = near[b] = True
        edges = self.mesh.faces.ravel()[self.primary]
        edges = edges[near[edges].all(axis=1)]
        distances = lengths(points[edges[:, 0]] - points[edges[:, 1]])
        graph = {}
        for (u, v), step in zip(edges.tolist(), distances.tolist()):
            graph.setdefault(u, []).append((v, step))
            graph.setdefault(v, []).append((u, step))
        best = {}
        queue = [(.5 * pitch, int(a)), (.5 * pitch, int(b))]
        while queue:
            distance, vertex = heappop(queue)
            if vertex in best or distance >= radius:
                continue
            best[vertex] = distance
            for neighbor, step in graph.get(vertex, ()):
                if neighbor not in best and distance + step < radius:
                    heappush(queue, (distance + step, neighbor))
        fade = max(pitch, .3 * radius)
        return {v: min(1., (radius - d) / fade) for v, d in best.items()}

    def graph_edges(self):
        flat = self.faces.ravel()
        edges = flat[self.primary]
        # Count a slit side twice only after one of its endpoints split.
        if self.births:
            sides = flat[self.corners[self.broken, :, :2]]
            unique = np.any(sides[:, 0] != sides[:, 1], axis=1)
            edges = np.concatenate((edges, sides[unique, 1]))
        return edges

    def hinges(self):
        result = self.faces.ravel()[self.hinge_corners]
        result[self.broken] = 0
        return result

    def strain(self, x):
        c = self.corners
        p = self.faces.ravel()
        a = x[p[c[:, 0, 0]]]
        edge = x[p[c[:, 0, 1]]] - a
        normal = (x[p[c[:, :, 2]]] - a[:, None] - edge[:, None] * self.q[..., None])
        normal *= self.inv_h[..., None]
        shear = np.einsum("eij,ej->ei", normal, unit_vectors(edge))
        normal2 = np.einsum("eij,eij->ei", normal, normal) - shear**2
        opening = np.maximum(np.sqrt(np.maximum(normal2, 0.0)) - 1.0, 0)
        # Mode I + a smaller Mode II contribution, averaged across the two faces.
        return np.sqrt(np.mean(opening**2 + 0.10 * shear**2, axis=1))

    def _split(self, start, target, births):
        # A closed fan needs two cuts before the vertex actually separates.
        flat = self.faces.ravel()
        parent = int(flat[start])
        if parent != flat[target]:
            return
        sector = {int(start)}
        pending = [start]
        while pending:
            corner = pending.pop()
            for j in (0, 1):
                link = self.link[corner, j]
                if link < 0 or self.broken[link]:
                    continue
                other = int(self.neighbor[corner, j])
                if other == target:
                    return
                if other not in sector:
                    sector.add(other)
                    pending.append(other)
        child = len(self.rest) + len(births)
        flat[list(sector)] = child
        births.append((parent, parent, 0.0))

    def _tips(self):
        # Extend in the direction of the existing run. Avoid eroding an entire
        # row at either side of a ladder when it is already unloaded.
        self.tip_scale.fill(1)
        for end in (0, 1):
            vid = self.bonds[:, end]
            edge = np.flatnonzero(self.degree[vid] == 1)
            if len(edge):
                angle = np.einsum("ij,ij->i", self.tip_axis[vid[edge]], self.unit[edge])**2
                continuation = (0.12 + 0.88 * angle) if self.cfg.knit else (0.45 + 0.55 * angle)
                self.tip_scale[edge] = np.minimum(self.tip_scale[edge],
                                                  1 - self.cfg.propagation * continuation)

    def advance(self, x, seconds, budget, frame, strain=None, *, paths=None):
        snapped = False
        self.routes = self.route_scale = None
        if len(self.live_rungs):
            r = self.live_rungs
            links = np.asarray(self.rungs)[r]
            a, b = x[links[:, 0]], x[links[:, 1]]
            distance = lengths(a - b)
            if paths is not None:
                # The same outside-the-body polyline drives both the tensile
                # limit and the PC2 cache. Linearize its arc-to-chord factor
                # between damage samples, instead of simulating extra knots.
                line = np.concatenate((a[:, None], paths, b[:, None]), axis=1)
                arc = lengths(np.diff(line, axis=1)).sum(axis=1)
                self.route_scale = np.ones(len(self.rungs), np.float32)
                self.route_scale[r] = np.clip(arc / np.maximum(distance, 1e-8), 1., 2.)
                distance = arc
            stretched = distance >= np.asarray(self.rung_limit)[r]
            if paths is not None:
                self.routes = (r[~stretched], paths[~stretched])
            if stretched.any():
                for k in r[stretched]:
                    self.rung_death[k] = frame
                self.live_rungs = r[~stretched]
                snapped = True
        chosen = self.choose(self.strain(x) if strain is None else strain, seconds, budget)
        if not len(chosen):
            return 0, snapped

        if (self.opening is None and self.cfg.knit and self.cfg.ladders
                and self.cfg.run_opening):
            self.opening = self._opening(chosen[0])
        births, new_rungs = [], []
        for bond in chosen:
            self.broken[bond] = True
            self.tip_axis[self.bonds[bond]] = self.unit[bond]
            for end in (0, 1):
                before = len(births)
                self._split(*self.corners[bond, :, end], births)
                if len(births) > before and self.cfg.knit and self.rng.random() < self.cfg.ladders:
                    new_rungs.append(len(self.rungs))
                    self.rungs.append((births[-1][0], len(self.rest) + before))
                    # Draw length in local stitch pitches, so coarse and dense
                    # zones can unravel at different widths on the same garment.
                    span = self.cfg.ladder_span * self.rng.uniform(0.52, 1.48)
                    if self.opening:
                        # The core still needs tension to fail. Keep the same
                        # random draws and never lengthen a deliberately short rung.
                        weight = self.opening.get(self.bonds[bond, end], 0.)
                        span -= weight * max(0., span - 1.5)
                    self.rung_limit.append(float(self.pitch[bond] * span))
                    self.rung_birth.append(frame)
                    self.rung_death.append(2**30)
        if new_rungs:
            self.live_rungs = np.concatenate((self.live_rungs, np.asarray(new_rungs, np.int32)))
            if self.route_scale is not None:
                self.route_scale = np.pad(self.route_scale, (0, len(new_rungs)), constant_values=1.)
        if births:
            self.original = interpolate_new(self.original, births)
            self.pin = self.mesh.pin[self.original]
        self._commit(chosen, births)
        self._tips()
        return len(chosen), True

    def yarns(self):
        ids = self.live_rungs
        if not len(ids):
            return None
        indices = np.asarray(self.rungs, dtype=np.int32)[ids]
        slack = np.asarray(self.rung_limit, dtype=np.float32)[ids] * 0.12
        stiffness = np.full(len(ids), self.cfg.stretch * 0.055, np.float32)
        if self.route_scale is not None:
            # 1/2 k (s * length - slack)^2 = 1/2 (k * s^2) (length - slack/s)^2
            ratio = self.route_scale[ids]
            slack /= ratio
            stiffness *= ratio**2
        return indices, slack, stiffness


class Net(Damage):
    """A link is a real mesh edge, including loose edges. It has no face diagonal."""

    def __init__(self, mesh, settings):
        bonds = mesh.edges
        if settings.net and settings.fiber_collision:
            from .yarn_paths import trace_paths
            bonds, self.strand_rings = trace_paths(mesh.rest, mesh.edges)
        super().__init__(mesh, settings, bonds, 1.0)
        self.edges = bonds.copy()
        self.pitch = lengths(self.rest[self.edges[:, 1]] - self.rest[self.edges[:, 0]])
        self.spacing = float(np.median(self.pitch))
        self.twins = []
        # Material samples must exist at potential tip positions before a cut.
        # Draw once, keeping the previous sampling order in the lightweight path.
        if settings.fiber_collision:
            self.cut_fraction = self.rng.uniform(.42, .58, len(self.edges)).astype(np.float32)
        self.braces = np.empty((0, 2), np.int32)
        if settings.knot_shear and not settings.stitch:
            self._angles()

    def _angles(self):
        """Resist diamond collapse with unilateral ties across knot angles.

        Only a pair of intact strands can resist opening its angle. Combine
        duplicate ties across a cell and keep them out of mass, fracture,
        collision and render geometry. Skip fans above six for bounded cost.
        """
        a, b = self.bonds.T
        center = np.concatenate((a, b))
        order = center.argsort(kind="stable")
        adj = np.concatenate((b, a))[order]
        degree = np.bincount(center)
        offset = np.cumsum(degree) - degree
        pairs, legs = [], []
        for i in range(1, min(6, int(degree.max()))):
            roots = np.flatnonzero((degree > i) & (degree <= 6))
            for j in range(i):
                p, q = offset[roots] + i, offset[roots] + j
                u, v = adj[p], adj[q]
                d, e = unit_vectors(self.rest[u]-self.rest[roots]), unit_vectors(self.rest[v]-self.rest[roots])
                keep = np.abs(np.einsum("ij,ij->i", d, e)) < .84
                pairs.append(np.sort(np.column_stack((u[keep], v[keep])), axis=1))
                legs.append(np.column_stack((order[p[keep]], order[q[keep]])) % len(a))
        if not pairs:
            return
        self.braces, ids = np.unique(np.concatenate(pairs), axis=0, return_inverse=True)
        self.tie_ids = ids.reshape(-1)
        self.legs = np.concatenate(legs).astype(np.int32)
        self.span = lengths(self.rest[self.braces[:, 1]] - self.rest[self.braces[:, 0]])

    def strain(self, x):
        a, b = self.bonds.T
        return np.maximum(lengths(x[b] - x[a]) / self.pitch - 1.0, 0)

    def advance(self, x, seconds, budget, frame, strain=None):
        chosen = self.choose(self.strain(x) if strain is None else strain, seconds, budget)
        return self._snap(chosen)

    def _snap(self, chosen):
        if not len(chosen):
            return 0, False
        # Bisect the strand into two independently moving free ends. Each
        # half gets its share of rest length, mass and interpolated velocity.
        births, tails = [], []
        for idx in chosen:
            a, b = map(int, self.bonds[idx])
            mix = float(self.cut_fraction[idx] if self.cfg.fiber_collision else self.rng.uniform(.42, .58))
            tip = len(self.rest) + len(births)
            births.extend([(a, b, mix), (a, b, mix)])
            self.edges[idx] = (a, tip)
            self.twins.append((int(idx), len(self.edges) + len(tails)))
            tails.append((tip + 1, b))
        self.edges = np.concatenate((self.edges, np.asarray(tails, np.int32)))
        self.pin = np.concatenate((self.pin, np.zeros(len(births), bool)))
        self._commit(chosen, births)
        near = np.any(self.degree[self.bonds] > 0, axis=1)
        self.tip_scale[near] = 1 - 0.45 * self.cfg.propagation
        return len(chosen), True

    def yarns(self):
        a, b = self.edges.T
        rest = lengths(self.rest[b] - self.rest[a])
        scale = np.clip(self.spacing / rest, 0.1, 4.0)
        if not len(self.braces):
            return self.edges, rest, self.cfg.stretch * scale
        intact = ~self.broken[self.legs].any(axis=1)
        multiplicity = np.bincount(self.tie_ids[intact], minlength=len(self.braces))
        k = self.cfg.knot_shear * .5 * multiplicity.astype(np.float32)
        return (np.concatenate((self.edges, self.braces)), np.concatenate((rest, self.span)),
                self.cfg.stretch * np.concatenate((scale, k)))

    def mass(self):
        a, b = self.edges.T
        half_mass = lengths(self.rest[b] - self.rest[a]) * self.cfg.density * self.spacing * 0.25
        return (np.bincount(a, half_mass, len(self.rest)) +
                np.bincount(b, half_mass, len(self.rest))).astype(np.float32)
