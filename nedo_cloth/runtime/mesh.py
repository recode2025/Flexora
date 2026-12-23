"""Validated world-space input and conforming local subdivision, independent of bpy."""
from dataclasses import dataclass

import numpy as np


def unit_vectors(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)


def diamond_graph(loops, counts):
    """Medial graph of a garment. One knot per unique undirected mesh edge.

    Connect consecutive midpoints around each polygon. Quad grids produce two
    crossing families of diagonal yarns without triangulation or UV seams.
    Isolated triangles and n-gons keep the corresponding local valence.
    """
    if not len(counts) or (counts < 3).any() or counts.sum() != len(loops):
        raise ValueError("菱形网眼需要带面的网格，纯线请选用原始网格边")
    end = np.cumsum(counts) - 1
    nxt = np.arange(1, len(loops) + 1, dtype=np.int32)
    nxt[end] -= counts
    pairs = np.sort(np.column_stack((loops, loops[nxt])), axis=1)
    parents, knot, incident = np.unique(pairs, axis=0, return_inverse=True, return_counts=True)
    if incident.max() > 2 or (parents[:, 0] == parents[:, 1]).any():
        raise ValueError("菱形网眼需要流形边，请先清理重复边或共用同一边的多余面")
    knot = knot.reshape(-1).astype(np.int32)
    return parents, np.column_stack((knot, knot[nxt]))


def check_indices(rows, size, arity, name):
    if rows.ndim != 2 or rows.shape[1] != arity or not np.issubdtype(rows.dtype, np.integer):
        raise ValueError(f"Invalid {name} layout")
    if rows.size and (rows.min() < 0 or rows.max() >= size):
        raise ValueError(f"{name} refers to missing vertices")
    if np.any(np.diff(np.sort(rows, axis=1), axis=1) == 0):
        raise ValueError(f"Duplicate vertices in {name}")


def validate_motion(motion, frames, count, name):
    if motion.ndim != 3 or motion.shape[1:] != (count, 3) or len(motion) not in (1, frames):
        raise ValueError(f"Invalid {name} samples")
    if motion.dtype != np.float32:
        raise ValueError(f"Expected float32 {name} samples")
    # Bound temporary allocations for long, memory-mapped body sequences.
    chunk = max(1, 1048576 // max(1, count))
    for i in range(0, len(motion), chunk):
        if not np.isfinite(motion[i:i + chunk]).all():
            raise ValueError(f"Non-finite {name} samples")


@dataclass
class Mesh:
    rest: np.ndarray           # metres, NeDO Y up
    faces: np.ndarray          # source triangulation. Empty for a yarn graph
    edges: np.ndarray          # actual Blender edges for a net
    pin: np.ndarray
    weak: np.ndarray
    uv: np.ndarray             # [T, 3, 2] active loop UV, NaNs are never accepted
    axis: np.ndarray           # grain fallback in the same coordinate system as rest
    pins: np.ndarray           # [frames or 1, pinned vertices, 3]
    body_faces: np.ndarray
    body: np.ndarray
    # Each output corner is interpolated from a specific source triangle.
    source_tri: np.ndarray | None = None
    bary: np.ndarray | None = None
    grip: np.ndarray | None = None       # [V,2] left and right grip weights
    hands: np.ndarray | None = None      # [time,2,3,4] local metres to world metres
    fingers: np.ndarray | None = None    # [time,capsule,3,3] A, B, (radius, digit, 0)
    quads: np.ndarray | None = None
    quad_uv: np.ndarray | None = None
    loops: object | None = None

    @classmethod
    def load(cls, directory, settings):
        with np.load(directory / "mesh.npz", allow_pickle=False) as data:
            mesh = cls(**{k: data[k] for k in ("rest", "faces", "edges", "pin", "weak", "uv",
                                               "axis", "body_faces")},
                       pins=np.load(directory / "pins.npy", mmap_mode="r", allow_pickle=False),
                       body=np.load(directory / "body.npy", mmap_mode="r", allow_pickle=False))
            if settings.grip:
                mesh.grip = data["grip"]
                mesh.hands = np.load(directory / "hands.npy", mmap_mode="r", allow_pickle=False)
            if settings.finger_collision:
                mesh.fingers = np.load(directory / "fingers.npy", mmap_mode="r", allow_pickle=False)
            if settings.stitch:
                mesh.quads, mesh.quad_uv = data["quads"], data["quad_uv"]
        mesh.prepare(settings)
        return mesh

    def prepare(self, settings):
        n = len(self.rest)
        if not n or self.rest.shape != (n, 3) or self.axis.shape != (3,):
            raise ValueError("Missing garment geometry or grain axis")
        if self.pin.shape != (n,) or self.weak.shape != (n,):
            raise ValueError("Pin and weakness maps must match garment vertex count")
        for a in (self.rest, self.pin, self.weak, self.axis, self.uv):
            if not np.isfinite(a).all():
                raise ValueError("Non-finite mesh data")
        self.rest = np.ascontiguousarray(self.rest, np.float32)
        self.pin = self.pin.astype(bool)
        self.weak = np.clip(self.weak, 0, 1).astype(np.float32)
        if self.pin.all():
            raise ValueError("All vertices are pinned. Leave some free to simulate.")
        if self.body.ndim != 3:
            raise ValueError("Invalid body samples")
        check_indices(self.body_faces, self.body.shape[1], 3, "collider triangles")
        if bool(self.body.shape[1]) != bool(len(self.body_faces)):
            raise ValueError("Collider needs both vertices and triangles")
        validate_motion(self.body, settings.frames, self.body.shape[1], "collider")
        validate_motion(self.pins, settings.frames, int(self.pin.sum()), "pin")
        if settings.finger_collision:
            a = self.fingers
            if (a is None or a.ndim != 4 or len(a) != settings.frames
                    or a.shape[2:] != (3, 3) or not a.shape[1]):
                raise ValueError("Invalid finger samples")
            validate_motion(a.reshape(len(a), -1, 3), settings.frames, a.shape[1] * 3, "finger")
            ids = a[:, :, 2, 1]
            if (np.any(a[:, :, 2, 0] <= 0) or np.any(ids != ids[0])
                    or (ids[0] < 0).any() or (ids[0] >= 2**24).any() or np.any(ids[0] % 1)):
                raise ValueError("Invalid finger radii or unstable digit IDs")
        if settings.grip:
            g, h = self.grip, self.hands
            if (g is None or g.shape != (n, 2) or not np.isfinite(g).all() or
                    np.min(g) < 0 or np.max(g) > 1 or not g.any()):
                raise ValueError("需要有效的抓握顶点权重")
            if g[self.pin].any() or np.all(g > 0, axis=1).any():
                raise ValueError("抓握组与固定组、左右手抓握组不能重叠")
            if (h is None or h.shape != (settings.frames, 2, 3, 4) or
                    not np.isfinite(h).all() or
                    (np.abs(np.linalg.det(h[:, :, :, :3])) < 1e-10).any()):
                raise ValueError("检查抓握控制器帧数、位置和缩放，缩放不能为零")
            self.grip = self.grip.astype(np.float32)
        else:
            self.grip = self.hands = None
        if settings.net:
            self.faces = np.empty((0, 3), np.int32)
            check_indices(self.edges, n, 2, "yarn edges")
            if not len(self.edges):
                raise ValueError("Fishnet mode needs connected mesh edges")
            self.edges = np.sort(self.edges.astype(np.int32), axis=1)
            if len(np.unique(self.edges, axis=0)) != len(self.edges):
                raise ValueError("Duplicate fishnet yarns")
            a, b = self.rest[self.edges].transpose(1, 0, 2)
            if (np.linalg.norm(a - b, axis=1) < 1e-7).any():
                raise ValueError("Zero-length yarn. Merge coincident knots first.")
        else:
            check_indices(self.faces, n, 3, "cloth faces")
            if not len(self.faces):
                raise ValueError("Surface mode needs triangles. Use fishnet for loose edges.")
            self.faces = self.faces.astype(np.int32)
            if len(np.unique(np.sort(self.faces, axis=1), axis=0)) != len(self.faces):
                raise ValueError("Duplicate cloth triangles. Remove overlapping faces.")
            if self.uv.shape != (len(self.faces), 3, 2):
                raise ValueError("UVs must be stored per triangle corner")
            a, b, c = self.rest[self.faces].transpose(1, 0, 2)
            if (np.linalg.norm(np.cross(b - a, c - a), axis=1) <= 2e-12).any():
                raise ValueError("Zero-area cloth triangles. Clean up degenerate faces first.")
        cells = self.edges if settings.net else self.faces
        if np.any(np.bincount(cells.ravel(), minlength=n) == 0):
            raise ValueError("The simulation mesh has unused vertices. Remove loose geometry.")
        self.source_tri = np.arange(len(self.faces), dtype=np.int32)
        self.bary = np.broadcast_to(np.eye(3, dtype=np.float32), (len(self.faces), 3, 3))
        if settings.stitch:
            from .stitches import knit
            knit(self, settings)
        elif not settings.net:
            for _ in range(settings.refine):
                self._refine()

    def _refine(self):
        """Red-green refinement. A midpoint is shared even across UV seams.

        Each split edge is also split in the triangle on its other side, so the
        transition to the coarse mesh has no T junctions or pre-existing tears.
        """
        faces = self.faces
        directed = np.stack((faces, np.roll(faces, -1, axis=1)), axis=-1)
        edges, inv = np.unique(np.sort(directed.reshape(-1, 2), axis=1), axis=0, return_inverse=True)
        mark = np.ones(len(edges), bool)
        if np.any(self.weak > 0.0):
            mark = self.weak[edges].max(axis=1) > 0.0
        mids = np.full(len(edges), -1, dtype=np.int32)
        mids[mark] = np.arange(mark.sum(), dtype=np.int32) + len(self.rest)
        mids = mids[inv].reshape(-1, 3)
        new_edges = edges[mark]
        self.rest = np.concatenate((self.rest, self.rest[new_edges].mean(axis=1)))
        self.weak = np.concatenate((self.weak, self.weak[new_edges].mean(axis=1)))
        if self.grip is not None:
            mid = self.grip[new_edges].mean(axis=1)
            # An edge spanning both hands must stay free at the midpoint.
            mid[np.all(mid > 0, axis=1)] = 0
            self.grip = np.concatenate((self.grip, mid))
        pin_mid = self.pin[new_edges].all(axis=1)
        if pin_mid.any():
            ids = (np.cumsum(self.pin) - 1)[new_edges[pin_mid]]
            extra = (self.pins[:, ids[:, 0]] + self.pins[:, ids[:, 1]]) * 0.5
            self.pins = np.concatenate((self.pins, extra), axis=1)
        self.pin = np.concatenate((self.pin, pin_mid))

        code = ((mids >= 0) * np.array([1, 2, 4])).sum(axis=1)
        nodes = np.column_stack((faces, mids))
        bary = np.concatenate((self.bary, (self.bary + np.roll(self.bary, -1, axis=1)) * 0.5), axis=1)
        patterns = {
            0: [(0, 1, 2)],
            1: [(0, 3, 2), (3, 1, 2)],
            2: [(1, 4, 0), (4, 2, 0)],
            4: [(2, 5, 1), (5, 0, 1)],
            3: [(1, 4, 3), (0, 3, 4), (0, 4, 2)],
            6: [(2, 5, 4), (1, 4, 5), (1, 5, 0)],
            5: [(0, 3, 5), (2, 5, 3), (2, 3, 1)],
            7: [(0, 3, 5), (1, 4, 3), (2, 5, 4), (3, 4, 5)],
        }
        uv = np.concatenate((self.uv, (self.uv + np.roll(self.uv, -1, axis=1)) * 0.5), axis=1)
        tris, weights, maps, source = [], [], [], []
        for kind, pattern in patterns.items():
            ids = np.flatnonzero(code == kind)
            if len(ids):
                tris.append(nodes[ids][:, pattern].reshape(-1, 3))
                weights.append(bary[ids][:, pattern].reshape(-1, 3, 3))
                maps.append(uv[ids][:, pattern].reshape(-1, 3, 2))
                source.append(np.repeat(self.source_tri[ids], len(pattern)))
        self.faces = np.concatenate(tris)
        self.bary = np.concatenate(weights)
        self.uv = np.concatenate(maps)
        self.source_tri = np.concatenate(source)
