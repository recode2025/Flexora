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


class SpatialCache:
    """Write simulated particle samples verbatim, including split history.

    A cut duplicates one existing material ring. Before birth the duplicate
    reads that exact ring so a cut cannot affect the earlier helical path.
    """

    def __init__(self, spatial, meta, unit):
        self.unit = unit
        self.n = spatial.n
        self.base = spatial.base
        self.copies = spatial.copies[:spatial.cuts].cpu().numpy()
        self.out = np.empty((spatial.particles, 3), np.float32)
        lanes = np.arange(self.n, dtype=np.int32)
        links = spatial.links.cpu().numpy()
        edges = (links[:, None, :] * self.n + lanes[None, :, None]).reshape(-1, 2)
        originals = np.arange(self.base, spatial.rings, dtype=np.int32)
        tips = np.concatenate((self.copies, originals))
        meta.update(fiber_edges=edges, fiber_radius=np.float32(spatial.radius / unit),
                    fiber_tips=(tips[:, None]*self.n+lanes).ravel(),
                    fiber_copies=self.copies, fiber_base=np.int32(self.base),
                    fiber_owners=spatial.owner.cpu().numpy())

    def sample(self, positions, stream, cuts):
        count = (self.base + cuts) * self.n
        if stream.readinto(self.out[:count]) != count * 12:
            raise IOError("Truncated 3D filament samples")
        if cuts < len(self.copies):
            rings = self.out.reshape(-1, self.n, 3)
            rings[self.base + cuts:] = rings[self.copies[cuts:]]
        if not np.isfinite(self.out).all():
            raise FloatingPointError("Non-finite 3D filament position")
        return to_blender(self.out, self.unit)


class PlyCache:
    """Pack only real tips, in order of failure, even across a partial cut."""

    def __init__(self, spatial, meta, unit):
        self.unit = unit
        n = spatial.n
        self.base = spatial.base*n
        parents = spatial.copies[:spatial.cuts].cpu().numpy()
        # Newborn slots are not necessarily contiguous in the solver.
        # A later lane can fail on a ring allocated many frames earlier.
        slots, copies, events = [], [], []
        for frame, step, bond, row, mask in spatial.births:
            for lane in range(n):
                if mask & (1 << lane):
                    slots.append((row-spatial.base)*n+lane)
                    copies.append(parents[row-spatial.base]*n+lane)
                    events.append((frame, step, bond, lane))
        self.slots = np.asarray(slots, np.int32)
        self.copies = np.asarray(copies, np.int32)
        self.out = np.empty((self.base + len(slots), 3), np.float32)
        self.tails = np.empty((len(parents)*n, 3), np.float32)
        edges = spatial.endpoints.cpu().numpy().copy()
        ids = np.arange(self.base, len(self.out), dtype=np.int32)
        remap = np.full(len(self.tails), -1, np.int32)
        remap[self.slots] = ids
        tails = edges >= self.base
        edges[tails] = remap[edges[tails]-self.base]
        if (edges < 0).any():
            raise ValueError("Filament attached to an inactive tip")
        meta.update(fiber_edges=edges, fiber_radius=np.float32(spatial.radius / unit),
                    fiber_tips=np.concatenate((self.copies, ids)),
                    fiber_copies=self.copies, fiber_particle_base=np.int32(self.base),
                    fiber_births=np.asarray(events, np.int32).reshape(-1, 4),
                    fiber_owners=spatial.owner.cpu().numpy())

    def sample(self, positions, stream, sizes):
        width, born = sizes
        for dst in (self.out[:self.base], self.tails[:width-self.base]):
            if stream.readinto(dst) != dst.nbytes:
                raise IOError("Truncated filament tip samples")
        self.out[self.base:self.base+born] = self.tails[self.slots[:born]]
        self.out[self.base+born:] = self.out[self.copies[born:]]
        if not np.isfinite(self.out).all():
            raise FloatingPointError("Non-finite independent tip position")
        return to_blender(self.out, self.unit)


class FrameSpool:
    """The final vertex count is unknown while sampling.

    Store a single sequential stream on disk. Before each split, the new
    vertices follow their parents exactly, making the fixed PC2 layout valid
    for reverse scrubbing and subframe rendering without Python handlers.
    """

    def __init__(self, directory, fibers=None, spatial=None):
        self.directory = Path(directory)
        self.stream = tempfile.TemporaryFile(dir=self.directory)
        self.bundle = fibers
        self.damage = spatial if spatial is not None and spatial.top.cfg.fiber_breaks else None
        self.sizes = []
        self.spatial = spatial if fibers is not None else None
        if fibers is not None:
            self.sliders = tempfile.TemporaryFile(dir=self.directory)
        self.widths = []
        self.route_counts = []

    def close(self):
        self.stream.close()
        if self.bundle is not None:
            self.sliders.close()

    def append(self, x, routes=None):
        if not np.isfinite(x).all():
            raise FloatingPointError("Unstable solve. Increase substeps or reduce prescribed motion.")
        if self.spatial is not None:
            # Store the actual independent trajectories before the next
            # integration step. Never reconstruct them from a final helix.
            self.sliders.write(self.spatial.x[:self.spatial.particles].cpu().numpy())
            if self.damage is not None:
                self.sizes.append((self.spatial.particles, self.spatial.failures))
        elif self.bundle is not None:
            slip = self.bundle.slip[:, :self.bundle.count]
            self.sliders.write(slip.contiguous().cpu().numpy())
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
        if self.damage is not None:
            meta["ply_events"] = np.asarray(
                [(f, s, e, mask) for f, s, e, _, mask in self.damage.births],
                dtype=np.int32).reshape(-1, 4)
        rung_ids = None
        fans = None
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
            if topology.cfg.rung_fibers > 1:
                from .rung_detail import RungFans
                fans = RungFans(topology, meta, line, pairs, unit)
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
            if self.bundle is not None:
                if self.damage is not None:
                    fibers = PlyCache(self.spatial, meta, unit)
                elif self.spatial is not None:
                    fibers = SpatialCache(self.spatial, meta, unit)
                else:
                    from .fiber_cache import FiberCache
                    fibers = FiberCache(self.bundle, meta)
                self.sliders.seek(0)
                detail = handles.enter_context((path / "fibers.pc2.part").open("wb"))
                detail.write(pc2_header(len(fibers.out), len(self.widths)))
            if rung_ids is not None:
                threads = handles.enter_context((path / "rungs.pc2.part").open("wb"))
                threads.write(pc2_header(len(yarn), len(self.widths)))
                if fans is not None:
                    lanes = handles.enter_context((path / "rung_fibers.pc2.part").open("wb"))
                    lanes.write(pc2_header(fans.width, len(self.widths)))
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
                if self.bundle is not None:
                    fiber_size = self.sizes[i] if self.sizes else (width - len(mesh.rest)) // 2
                    points = fibers.sample(buf, self.sliders, fiber_size)
                    detail.write(points)
                    if i == 0:
                        meta["fiber_vertices"] = points.copy()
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
                    if fans is not None:
                        fans.write(lanes, i, z, points)
                    if i == 0:
                        meta["rung_vertices"] = points
        os.replace(path / "cloth.pc2.part", path / "cloth.pc2")
        if rung_ids is not None:
            os.replace(path / "rungs.pc2.part", path / "rungs.pc2")
        if fans is not None:
            os.replace(path / "rung_fibers.pc2.part", path / "rung_fibers.pc2")
        if self.bundle is not None:
            os.replace(path / "fibers.pc2.part", path / "fibers.pc2")
        np.savez(path / "topology.npz", **meta)
