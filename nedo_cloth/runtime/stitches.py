"""Explicit weft knitting on orientable quad patches, including closed courses.

Twelve dynamic points trace a sinker, two legs and a crown. Courses are
continuous through shared mesh edges. Cross-course contacts are breakable
constraints, never a second layer of visible geometry or a membrane.
"""
from dataclasses import dataclass

import numpy as np

from .fracture import Net, lengths
from .mesh import check_indices, unit_vectors


# Local course, wale and depth in multiples of the yarn radius. The two
# crown shoulders wrap around the legs of the course above. Sinker
# arcs sit on the reverse side so both rows can overlap in projection.
PATH = np.array([
    (0., .045, -1.12), (.195, .08, -1.12), (.34, .255, -1.12), (.355, .54, -.32),
    (.19, .94, 1.12), (.23, 1.22, 1.12), (.5, 1.35, 1.12), (.77, 1.22, 1.12),
    (.81, .94, 1.12), (.645, .54, -.32), (.66, .255, -1.12), (.805, .08, -1.12)
], np.float32)
SAMPLES = len(PATH)


@dataclass
class Structure:
    above: np.ndarray
    right: np.ndarray
    area: np.ndarray


def _orient(mesh, grain):
    quad, uv = mesh.quads, mesh.quad_uv
    if quad is None or not len(quad) or len(quad)*2 != len(mesh.faces):
        raise ValueError("逐针编织需要全四边面网格")
    check_indices(quad, len(mesh.rest), 4, "knit quads")
    if uv is None or uv.shape != (*quad.shape, 2) or not np.isfinite(uv).all():
        raise ValueError("Invalid quad UVs")
    # Match shared half-edges by vertex ID, including across UV seams.
    src = quad.ravel()
    dst = np.roll(quad, -1, axis=1).ravel()
    key = np.minimum(src, dst).astype(np.int64) * len(mesh.rest) + np.maximum(src, dst)
    order = key.argsort(kind="stable")
    shared = np.flatnonzero(np.diff(key[order]) == 0)
    a, b = order[shared], order[shared + 1]
    if np.any(np.diff(shared) == 1) or np.any(src[a] == src[b]):
        raise ValueError("请清理非流形边并统一四边面法线")
    mate = np.full(quad.size, -1, np.int32)
    mate[a], mate[b] = b, a
    xyz = mesh.rest[quad]
    axis = unit_vectors(np.roll(xyz, -1, axis=1) - xyz) @ mesh.axis
    if grain in ("U", "V"):
        d = np.roll(uv, -1, axis=1) - uv
        component = unit_vectors(d)[:, :, int(grain == "V")]
        axis = np.where((np.max(np.abs(component), axis=1) > .5)[:, None], component, axis)
    # Pick the best aligned vertical edge in each component and transport
    # the orientation through all its neighbours, not separately per face.
    scores = axis - np.roll(axis, 2, axis=1)
    seeds = np.argmax(scores, axis=1)
    rotation = [-1] * len(quad)
    neighbors = mate.reshape(-1, 4).tolist()
    for origin in np.argsort(-scores.max(axis=1), kind="stable").tolist():
        if rotation[origin] != -1:
            continue
        rotation[origin] = (int(seeds[origin]) - 1) % 4
        stack = [origin]
        while stack:
            i = stack.pop()
            for e, h in enumerate(neighbors[i]):
                if h < 0:
                    continue
                j, side = divmod(h, 4)
                expected = (side - e + rotation[i] + 2) % 4
                if rotation[j] == -1:
                    rotation[j] = expected
                    stack.append(j)
                elif rotation[j] != expected:
                    raise ValueError("针织方向不连续，请在网格极点拆分独立四边面片")
    corners = (np.arange(4) + np.asarray(rotation)[:, None]) % 4
    return (np.take_along_axis(quad, corners, axis=1),
            np.take_along_axis(mate.reshape(-1, 4), corners, axis=1) // 4)


def _weights(u, v):
    return np.stack(((1-u)*(1-v), u*(1-v), u*v, (1-u)*v), axis=-1)


def knit(mesh, cfg):
    quad, neighbor = _orient(mesh, cfg.grain)
    n = cfg.stitch_detail
    tiles = n*n
    count = len(quad)*tiles
    nodes = np.arange(count, dtype=np.int32).reshape(-1, n, n)
    right = np.roll(nodes, -1, axis=2)
    above = np.roll(nodes, -1, axis=1)
    r, t = neighbor[:, 1], neighbor[:, 2]
    right[:, :, -1] = np.where(r[:, None] >= 0, nodes[r, :, 0], -1)
    above[:, -1, :] = np.where(t[:, None] >= 0, nodes[t, 0, :], -1)
    above, right = above.ravel(), right.ravel()
    a, b, c, d = mesh.rest[quad].transpose(1, 0, 2)
    normal = np.cross(c-a, d-b)
    area = lengths(normal) * .5 / tiles
    if (area < 1.e-12).any():
        raise ValueError("存在退化的针织单元")
    smooth = np.zeros_like(mesh.rest)
    for v in quad.T:
        np.add.at(smooth, v, normal)
    smooth = unit_vectors(smooth)
    row, col = np.indices((n, n), dtype=np.float32).reshape(2, -1, 1)
    u = (PATH[:, 0] + col) / n
    v = (PATH[:, 1] + row) / n
    w = _weights(u, v).reshape(-1, 4)
    surface = w @ mesh.rest[quad]
    normal = unit_vectors(w @ smooth[quad])
    pos = surface + normal * (cfg.radius * np.tile(PATH[:, 2], tiles)[:, None])
    pos = pos.reshape(-1, 3)
    # On unequal rows evaluate the elevated crown on the next tile.
    low = np.flatnonzero(above >= 0)
    for i in (5, 6, 7):
        cw = _weights((PATH[i, 0] + col) / n, (PATH[i, 1] - 1 + row) / n).reshape(-1, 4)
        mid = cw @ mesh.rest[quad] + unit_vectors(cw @ smooth[quad]) * (1.12*cfg.radius)
        pos[low*SAMPLES+i] = mid.reshape(-1, 3)[above[low]]
    src = np.arange(len(pos), dtype=np.int32)
    dst = src + 1
    dst[SAMPLES-1::SAMPLES] = right * SAMPLES
    edges = np.column_stack((src, dst))[dst >= 0]
    if (lengths(pos[edges[:, 0]] - pos[edges[:, 1]]) < 1.e-7).any():
        raise ValueError("出现零长度纱段，请检查四边面和纱线半径")
    # Transfer animated pin displacements, never the corner positions
    # themselves. This preserves the thickness and shape of the held loops.
    weights = _weights(u, np.minimum(v, 1.)).reshape(-1, 4)
    pin_w = weights[None] * mesh.pin[quad][:, None, :]
    total = pin_w.sum(axis=2)
    pin = total >= .80
    if mesh.pin.any():
        # A sparse painted corner still captures its nearest yarn particle.
        for i in range(4):
            pin[mesh.pin[quad[:, i]], weights[:, i].argmax()] = True
    if pin.all():
        raise ValueError("所有线圈均已固定")
    cells = np.nonzero(pin)[0]
    coeff = pin_w[pin] / total[pin, None]
    pin = pin.ravel()
    pin_ids = (np.cumsum(mesh.pin)-1)[quad[cells]]
    samples = np.broadcast_to(pos[pin], (len(mesh.pins), int(pin.sum()), 3)).copy()
    if pin.any():
        bases = mesh.rest[mesh.pin]
        for j in range(4):
            idx = pin_ids[:, j]
            samples += (mesh.pins[:, idx] - bases[idx]) * coeff[:, j, None]
    mesh.weak = (mesh.weak[quad] @ weights.T).ravel()
    if mesh.grip is not None:
        g = (weights @ mesh.grip[quad]).reshape(-1, 2)
        g[pin | (g > 0).all(axis=1)] = 0
        if not g.any():
            raise ValueError("针织网格没有可抓握的自由节点")
        mesh.grip = g
    mesh.loops = Structure(above, right, np.repeat(area, tiles))
    mesh.rest, mesh.edges, mesh.pin, mesh.pins = pos, edges, pin, samples
    mesh.faces = np.empty((0, 3), np.int32)
    mesh.source_tri = np.empty(0, np.int32)
    mesh.bary = np.empty((0, 3, 3), np.float32)
    mesh.uv = np.empty((0, 3, 2), np.float32)


class Stitches(Net):
    """One node per path sample. Pair the shoulders and legs on both sides."""

    def __init__(self, mesh, settings):
        super().__init__(mesh, settings)
        self.cells = mesh.edges[:, 0] // SAMPLES
        self.loops = len(mesh.loops.above)
        # Distribute areal mass along the original yarn, conserving it on
        # a cut by giving both halves the same line density as their parent.
        per_loop = np.bincount(self.cells, self.pitch, minlength=self.loops)
        self.linear = (settings.density * mesh.loops.area / per_loop).astype(np.float32)[self.cells]
        self.cut_loop = np.zeros(self.loops, bool)
        self.lower = np.flatnonzero(mesh.loops.above >= 0)
        self.upper = mesh.loops.above[self.lower]
        self.released = np.full(len(self.lower), settings.start + settings.frames, np.int32)
        self.live = np.ones(len(self.lower), bool)
        self.links = np.stack((self.lower[:, None]*SAMPLES + [4, 5, 7, 8],
                               self.upper[:, None]*SAMPLES + [1, 2, 10, 11]), axis=2).astype(np.int32)
        # A two-hop distance spring encodes the rest angle. Never let a
        # bending spring survive either of its physical segments being cut.
        outgoing = np.full(len(self.rest), -1, np.int32)
        outgoing[self.bonds[:, 0]] = np.arange(len(self.bonds), dtype=np.int32)
        nxt = outgoing[self.bonds[:, 1]]
        ids = np.flatnonzero(nxt >= 0) if settings.stitch_bend else np.empty(0, np.int32)
        self.legs = np.column_stack((ids, nxt[ids]))
        bends = np.column_stack((self.bonds[ids, 0], self.bonds[nxt[ids], 1]))
        self.braces = np.concatenate((bends, self.links.reshape(-1, 2)))
        a, b = self.braces.T
        self.span = lengths(self.rest[b] - self.rest[a])
        self.contact_span = self.span[len(self.legs):].reshape(-1, self.links.shape[1])
        self.updated = np.zeros(self.loops, bool)

    def mass(self):
        a, b = self.edges.T
        density = self.linear
        if self.twins:
            density = np.concatenate((density, density[np.asarray(self.twins)[:, 0]]))
        half = lengths(self.rest[b] - self.rest[a]) * density * .5
        return (np.bincount(a, half, len(self.rest)) +
                np.bincount(b, half, len(self.rest))).astype(np.float32)

    def yarns(self):
        a, b = self.edges.T
        pitch = lengths(self.rest[b] - self.rest[a])
        k = np.empty(len(self.edges) + len(self.braces), np.float32)
        k[:len(a)] = np.clip(self.spacing / pitch, .2, 4.)
        k[len(a):len(a)+len(self.legs)] = self.cfg.stitch_bend * ~self.broken[self.legs].any(axis=1)
        k[len(a)+len(self.legs):] = self.cfg.stitch_lock * np.repeat(self.live, self.links.shape[1])
        return (np.concatenate((self.edges, self.braces)), np.concatenate((pitch, self.span)),
                self.cfg.stretch * k)

    def advance(self, x, seconds, budget, frame, strain=None):
        # A broken yarn unloads its own loop. Do not turn a single snapped
        # loop into a shower of disconnected fragments in the next check.
        ranked = self.choose(self.strain(x) if strain is None else strain, seconds, budget*4)
        unique = np.unique(self.cells[ranked], return_index=True)[1]
        chosen = ranked[np.sort(unique)[:budget]]
        return self.advance_selected(x, frame, chosen)

    def advance_selected(self, x, frame, chosen):
        cuts, changed = self._snap(chosen)
        if cuts:
            self.cut_loop[self.cells[chosen]] = True
            self.blocked |= self.cut_loop[self.cells]
        # Once a loop lacks support, adjoining rows may pull through one
        # link per check. No run advances without local opening stress.
        live = self.live
        snapped = self.cut_loop[self.lower] | self.cut_loop[self.upper]
        loose = self.updated[self.lower] | self.updated[self.upper]
        drop = live & snapped
        active = np.flatnonzero(live & ~snapped & loose)
        if len(active) and self.cfg.propagation:
            a, b = self.links[active].transpose(2, 0, 1)
            opening = (lengths(x[a] - x[b]) - self.contact_span[active]).max(axis=1)
            threshold = self.spacing * (1. - self.cfg.propagation) * self.cfg.stitch_lock
            drop[active] = opening > threshold
        if drop.any():
            self.live[drop] = False
            self.released[drop] = frame
            self.updated[self.lower[drop]] = True
            self.updated[self.upper[drop]] = True
            changed = True
        return cuts, changed

    def report(self):
        return dict(loops=self.loops, segments=len(self.bonds), interlocks=len(self.links),
                    released=int((~self.live).sum()))
