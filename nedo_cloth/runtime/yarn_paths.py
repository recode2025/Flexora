"""Trace material paths through a net without changing its mechanical knots."""
import numpy as np

from .mesh import unit_vectors


def trace_paths(rest, edges):
    """Return oriented links and endpoint ring IDs in original edge order.

    At each knot match nearly opposite legs first. Unpaired ends terminate
    there. A ring joins two halves of *one* strand, never two crossing yarns.
    All other legs at this knot remain eligible for spatial contact.
    """
    nodes = edges.ravel()
    order = np.argsort(nodes, kind="stable")
    degree = np.bincount(nodes, minlength=len(rest))
    start = np.cumsum(degree) - degree
    mate = np.full(len(nodes), -1, np.int32)
    idx = np.arange(len(nodes), dtype=np.int32)
    dirs = unit_vectors(rest[nodes[idx ^ 1]] - rest[nodes])
    for d in np.unique(degree):
        if d < 2:
            continue
        starts = start[degree == d]
        if d > 12:
            # Bound *path construction* at high valence. Pair consecutive
            # legs in input order, with the odd leg terminating at the knot.
            group = order[starts[:, None] + np.arange(d - d % 2)].reshape(-1, 2)
            mate[group[:, 0]], mate[group[:, 1]] = group[:, 1], group[:, 0]
            continue
        group = order[starts[:, None] + np.arange(d)]
        lo, hi = np.triu_indices(d, 1)
        cost = np.einsum("ijk,ijk->ij", dirs[group[:, lo]], dirs[group[:, hi]])
        rows = np.arange(len(starts))
        for _ in range(d // 2):
            best = cost.argmin(1)
            a, b = lo[best], hi[best]
            u, v = group[rows, a], group[rows, b]
            mate[u], mate[v] = v, u
            used = (lo == a[:, None]) | (hi == a[:, None]) | (lo == b[:, None]) | (hi == b[:, None])
            cost[used] = np.inf

    # Orient whole paths (including periodic ones). This also fixes
    # the material winding direction through arbitrary Blender edge order.
    visits = bytearray(len(edges))
    following = mate[idx ^ 1].tolist()
    begins = np.flatnonzero(mate == -1).tolist()
    reverse = np.zeros(len(edges), bool)
    for p in begins + list(range(0, len(nodes), 2)):
        while p >= 0 and not visits[p//2]:
            visits[p//2] = 1
            reverse[p//2] = p % 2
            p = following[p]
    representative = np.where(mate < 0, idx, np.minimum(mate, idx))
    rings = np.unique(representative, return_inverse=True)[1].reshape(-1, 2).astype(np.int32)
    oriented = edges.copy()
    oriented[reverse] = oriented[reverse, ::-1]
    rings[reverse] = rings[reverse, ::-1]
    return oriented, rings


def knot_frames(centers, tangents, radius):
    """Separate through-paths at a net knot on opposite sides of its plane."""
    order = centers.argsort(kind="stable")
    degree = np.bincount(centers)
    start = (np.cumsum(degree) - degree)[centers]
    axis = np.zeros_like(tangents)
    axis[:, 2] = 1.
    multi = np.flatnonzero(degree[centers] > 1)
    at = start[multi]
    n = np.cross(tangents[order[at]], tangents[order[at+1]])
    w = np.linalg.norm(n, axis=1)
    bad = w < 1.e-5
    if np.any(bad):
        v = tangents[order[at[bad]]]
        ref = np.eye(3, dtype=np.float32)[np.argmin(np.abs(v), axis=1)]
        n[bad] = np.cross(v, ref)
    n = unit_vectors(n)
    # Prevent arbitrary leg direction reversals from reversing the offset.
    sign = np.sign(n[np.arange(len(n)), np.abs(n).argmax(1)])
    axis[multi] = sign[:, None] * n
    within = np.empty(len(centers), np.int32)
    within[order] = np.arange(len(centers)) - start[order]
    level = 2 * within + 1 - degree[centers]
    offset = axis * (1.13 * radius * level[:, None])
    return axis, offset.astype(np.float32)
