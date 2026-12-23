"""Stream variable topology frames to native Blender point caches."""
import os
from pathlib import Path
import struct
import tempfile

import numpy as np

HEADER = struct.Struct("<12siiffi")


def pc2_header(points, samples):
    return HEADER.pack(b"POINTCACHE2\0", 1, points, 0.0, 1.0, samples)


def to_blender(positions, unit):
    result = np.empty_like(positions, dtype="<f4")
    result[:, 0] = positions[:, 0] / unit
    result[:, 1] = -positions[:, 2] / unit
    result[:, 2] = positions[:, 1] / unit
    return result


class FrameSpool:
    """The final vertex count is unknown while sampling.

    Store a single sequential stream on disk. Before each split, the new
    vertices follow their parents exactly, making the fixed PC2 layout valid
    for reverse scrubbing and subframe rendering without Python handlers.
    """

    def __init__(self, directory):
        self.directory = Path(directory)
        self.stream = tempfile.TemporaryFile(dir=self.directory)
        self.widths = []
        self.route_counts = []

    def close(self):
        self.stream.close()

    def append(self, x, routes=None):
        if not np.isfinite(x).all():
            raise FloatingPointError("Unstable solve. Increase substeps or reduce prescribed motion.")
        self.widths.append(len(x))
        self.stream.write(np.ascontiguousarray(x, dtype=np.float32))
        count = len(routes[0]) if routes is not None else 0
        self.route_counts.append(count)
        if count:
            ids, points = routes
            if not np.isfinite(points).all() or count != len(points):
                raise FloatingPointError("Invalid filament contact samples")
            self.stream.write(np.ascontiguousarray(ids, dtype=np.int32))
            self.stream.write(np.ascontiguousarray(points, dtype=np.float32))

    @staticmethod
    def _future(births, base_count, width):
        a, b, mix = [], [], []
        for p, q, alpha in births[width - base_count:]:
            # Only copied surface corners can be split again. The endpoints
            # of a new net tail always reference the two original knots.
            if p >= width:
                if p != q:
                    raise ValueError("Unexpected compound yarn interpolation")
                p = q = a[p - width]
            a.append(p)
            b.append(q)
            mix.append(alpha)
        return (np.asarray(a, dtype=np.int32), np.asarray(b, dtype=np.int32),
                np.asarray(mix, dtype=np.float32)[:, None])

    def publish(self, topology, unit):
        from contextlib import ExitStack
        if not self.widths or self.widths[-1] != len(topology.rest):
            raise ValueError("Incomplete point cache")
        mesh = topology.mesh
        count = len(topology.rest)
        meta = dict(faces=topology.faces, source_tri=mesh.source_tri, bary=mesh.bary,
                    original=topology.original, edges=topology.edges if topology.cfg.yarn
                    else np.empty((0, 2), np.int32))
        rung_ids = None
        if topology.cfg.stitch:
            meta.update(crossings=topology.links, released=topology.released,
                        above=mesh.loops.above, right=mesh.loops.right)
        if getattr(topology, "rungs", None):
            pairs = np.asarray(topology.rungs, dtype=np.int32)
            rung_ids, inverse = np.unique(pairs, return_inverse=True)
            ends = inverse.reshape(-1, 2).astype(np.int32)
            segments = topology.rung_segments
            extra = len(pairs) * (segments - 1)
            mid = np.arange(len(rung_ids), len(rung_ids) + extra, dtype=np.int32)
            line = np.column_stack((ends[:, 0], mid.reshape(len(pairs), -1), ends[:, 1]))
            edges = np.stack((line[:, :-1], line[:, 1:]), axis=-1).reshape(-1, 2)
            meta.update(rung_edges=edges,
                        born=np.repeat(np.asarray(topology.rung_birth, np.int32), segments),
                        died=np.repeat(np.asarray(topology.rung_death, np.int32), segments))
            yarn = np.empty((len(rung_ids) + extra, 3), np.float32)
            internal = yarn[len(rung_ids):].reshape(len(pairs), segments-1, 3)
            alpha = np.arange(1, segments, dtype=np.float32)[None, :, None] / segments

        self.stream.seek(0)
        path = self.directory
        buf = np.empty((count, 3), np.float32)
        previous = None
        with ExitStack() as handles:
            out = handles.enter_context((path / "cloth.pc2.part").open("wb"))
            out.write(pc2_header(count, len(self.widths)))
            if rung_ids is not None:
                threads = handles.enter_context((path / "rungs.pc2.part").open("wb"))
                threads.write(pc2_header(len(yarn), len(self.widths)))
            for i, width in enumerate(self.widths):
                if self.stream.readinto(buf[:width]) != width * 12:
                    raise IOError("Truncated NeDO position samples")
                if width < count:
                    if previous != width:
                        a, b, mix = self._future(topology.births, len(mesh.rest), width)
                    buf[width:] = buf[a] + mix * (buf[b] - buf[a])
                previous = width
                z = to_blender(buf, unit)
                out.write(z)
                if i == 0:
                    meta["vertices"] = z
                if rung_ids is not None:
                    yarn[:len(rung_ids)] = buf[rung_ids]
                    if segments > 1:
                        a0, b0 = buf[pairs[:, 0]], buf[pairs[:, 1]]
                        internal[:] = a0[:, None] + (b0-a0)[:, None] * alpha
                        active = self.route_counts[i]
                        if active:
                            ids = np.empty(active, np.int32)
                            paths = np.empty((active, segments-1, 3), np.float32)
                            if (self.stream.readinto(ids) != ids.nbytes or
                                    self.stream.readinto(paths) != paths.nbytes):
                                raise IOError("Truncated filament cache")
                            internal[ids] = paths
                    points = to_blender(yarn, unit)
                    threads.write(points)
                    if i == 0:
                        meta["rung_vertices"] = points
        os.replace(path / "cloth.pc2.part", path / "cloth.pc2")
        if rung_ids is not None:
            os.replace(path / "rungs.pc2.part", path / "rungs.pc2")
        np.savez(path / "topology.npz", **meta)
