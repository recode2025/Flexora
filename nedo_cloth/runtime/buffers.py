"""Keep the official iteration graph resident across local topology changes.

Only used without DAT. Collision broad-phase tables depend on the precise
surface and are rebuilt by the standard ModelBuilder path when DAT is on.
"""
from dataclasses import replace
import numpy as np
import torch

from nedo.nn.network import MeshGraph
from .yarns import YarnEnergy


def capacity(top):
    count, base = len(top.rest), len(top.mesh.rest)
    # A modest growing reserve. Reallocate only when exhausted. The network
    # explicitly masks its spare rows from both free-gradient RMS and pooling.
    reserve = max(64, (count - base) * 2, min(1024, base // 6))
    possible = 2 * len(top.bonds) if top.cfg.yarn else top.faces.size - base
    return min(base + possible, base + 2 * top.cfg.limit * (top.cfg.frames - 1), count + reserve)


def reserve_model(model, top, size):
    """Create fixed-shape tensors shared by the native Warp views and PyTorch."""
    padded = size - len(model.rest)
    rest = torch.nn.functional.pad(model.rest, (0, 0, 0, padded))
    pinned = torch.nn.functional.pad(model.pinned, (0, padded), value=True)
    mass = torch.nn.functional.pad(model.vertex_mass, (0, padded))
    model = replace(model, rest=rest, pinned=pinned, vertex_mass=mass,
                    faces=model.faces.int().contiguous())
    if not top.cfg.yarn:
        model.bending_indices = torch.as_tensor(top.hinges(), device=rest.device, dtype=torch.int32)
        model.bending_weight = torch.as_tensor(top.pitch * top.cfg.bending * ~top.broken,
                                                device=rest.device, dtype=torch.float32)
    return model


class Buffers:
    """All writes into a captured kernel's arrays are in place."""

    def __init__(self, solver, top):
        self.size = len(solver.model.rest)
        model = solver.model
        device = model.rest.device
        self.fused = fused = solver.inference_network()
        self.fused.live_count = torch.tensor([len(top.rest)], dtype=torch.int32, device=device)
        self.loops = torch.arange(self.size, device=device)
        self.corner_ids = None
        # A split in a closed fan can add one neighbour at a crack tip.
        if not top.cfg.yarn:
            valence = int(np.bincount(top.mesh.faces.ravel()).max()) + 2
            rows = max(valence, len(fused.neighbors))
            fused.neighbors = torch.nn.functional.pad(
                fused.neighbors, (0, 0, 0, rows - len(fused.neighbors)), value=fused.padded)
            self.third_mass = model.face_area.cpu().numpy().repeat(3) * (top.cfg.density / 3.0)
            if self.size >= 4096:
                self.corner_ids = torch.as_tensor(top.hinge_corners, dtype=torch.int32, device=device)
                self.face_mass = model.face_area * (top.cfg.density / 3.0)
        if top.cfg.yarn or (top.cfg.knit and top.cfg.ladders > 0):
            extra = self.size - len(top.mesh.rest)
            yarn_capacity = len(top.bonds) + len(top.braces) + extra // 2 if top.cfg.yarn else extra
            if yarn_capacity:
                solver.energy = YarnEnergy(solver.energy, top.yarns(), capacity=yarn_capacity,
                                            bilateral=top.cfg.stitch,
                                            max_move=0.20 * top.spacing if top.cfg.yarn else 0.005)

    def _dense_neighbors(self, solver):
        """Sort on-device for large meshes. Vertex degree is bounded by the
        original incident face count plus one boundary edge and a self-loop.
        Splitting a yarn never increases the degree of either original knot.
        """
        f = self.fused
        a, b = solver.model.edges.T
        src = torch.cat((a, b, self.loops))
        dst = torch.cat((b, a, self.loops))
        rows, permutation = dst.sort(stable=True)
        sources = src[permutation]
        counts = dst.new_zeros(f.padded)
        counts.scatter_add_(0, dst, torch.ones_like(dst))
        ptr = torch.cat((counts.new_zeros(1), counts[:self.size].cumsum(0)))
        solver.graph = MeshGraph(sources, ptr)
        slots = torch.arange(len(src), device=rows.device) - ptr[rows]
        f.neighbors.fill_(f.padded)
        f.neighbors[slots, rows] = sources.int()
        f.block_degree.copy_(counts.view(-1, f.block).amax(dim=1))
        f.inverse_degree[:self.size].copy_(counts[:self.size].float().reciprocal())

    def _neighbors(self, solver, edges):
        # Build the same CSR order as MeshGraph.build, then the padded SoA
        # table consumed by FusedOptimizer. No device-to-host round trips.
        n = self.size
        ids = np.arange(n, dtype=np.int32)
        a, b = edges.T
        src = np.concatenate((a, b, ids))
        dst = np.concatenate((b, a, ids))
        order = np.argsort(dst, kind="stable")
        sources = src[order]
        counts = np.bincount(dst, minlength=n).astype(np.int32)
        ptr = np.zeros(n + 1, np.int64)
        np.cumsum(counts, out=ptr[1:])
        f = self.fused
        if counts.max() > len(f.neighbors):
            raise ValueError("Unexpected vertex degree after tearing")
        table = np.full(tuple(f.neighbors.shape), f.padded, np.int32)
        rows = dst[order]
        table[np.arange(len(src)) - ptr[rows], rows] = sources
        block_sizes = np.zeros(f.padded, np.int32)
        block_sizes[:n] = counts
        f.neighbors.copy_(torch.from_numpy(table))
        f.block_degree.copy_(torch.from_numpy(block_sizes.reshape(-1, f.block).max(axis=1)))
        f.inverse_degree[:n].copy_(torch.from_numpy(1.0 / counts.astype(np.float32)))
        device = f.neighbors.device
        solver.graph = MeshGraph(torch.as_tensor(sources, dtype=torch.long, device=device),
                                 torch.as_tensor(ptr, device=device))

    def refresh(self, solver, top, *, added=True):
        n = len(top.rest)
        model = solver.model
        if not top.cfg.yarn:
            if isinstance(solver.energy, YarnEnergy):
                solver.energy.refresh(top.yarns())
            model.faces.copy_(torch.from_numpy(top.faces))
            model.bending_weight.copy_(torch.from_numpy(top.pitch * top.cfg.bending * ~top.broken))
            if self.corner_ids is not None:
                model.bending_indices.copy_(model.faces.flatten()[self.corner_ids])
                model.bending_indices.masked_fill_((model.bending_weight == 0)[:, None], 0)
            else:
                model.bending_indices.copy_(torch.from_numpy(top.hinges()))
        if not added:
            # Only a hinge or residual filament was released. No connectivity,
            # mass or optimizer history changed.
            return
        model.rest[:n].copy_(torch.from_numpy(top.rest))
        model.pinned[:n].copy_(torch.from_numpy(top.pin))
        self.fused.live_count.fill_(n)
        if top.cfg.yarn:
            model.vertex_mass[:n].copy_(torch.from_numpy(top.mass()))
            edges = top.edges
            solver.energy.refresh(top.yarns())
        else:
            if self.corner_ids is not None:
                model.vertex_mass.zero_()
                for corner in model.faces.T:
                    model.vertex_mass.index_add_(0, corner, self.face_mass)
            else:
                mass = np.bincount(top.faces.ravel(), weights=self.third_mass, minlength=n).astype(np.float32)
                model.vertex_mass[:n].copy_(torch.from_numpy(mass))
            edges = top.graph_edges()
        # No contact kernel is active in this path. The edge tensor is used
        # for diagnostics and the graph, not as a captured collision pointer.
        model.edges = torch.as_tensor(edges, dtype=torch.long, device=model.rest.device)
        model.rest_edge_length = (model.rest[model.edges[:, 0]] - model.rest[model.edges[:, 1]]).norm(dim=1)
        if self.size >= 4096:
            self._dense_neighbors(solver)
        else:
            self._neighbors(solver, edges)
        if solver.iteration_graph is not None:
            # Reload split positions, velocities and history on the next step.
            solver.iteration_graph.resident = None
