"""Elastic strands and knit constraints added to NeDO's incremental potential."""
import math
import numpy as np
import torch
import warp as wp

from nedo import Solver
from nedo.energy.kernels import add_force, merge_forces
from nedo.warp_utils import KernelLauncher, warp_stream


@wp.kernel(enable_backward=False)
def _predict_yarn(z: wp.array[wp.vec3], free: wp.array[wp.vec3], pinned: wp.array[wp.bool],
                  incidence: wp.array2d[int], pairs: wp.array[wp.vec2i],
                  slack: wp.array[float], k: wp.array[float], inertia: wp.array[float],
                  bound: wp.array[float], beta: float, bilateral: bool,
                  u: wp.array[wp.vec3], out: wp.array[wp.vec3]):
    """Local accelerated gradient step on the strand potential."""
    i = wp.tid()
    if pinned[i] or bound[i] <= 0.0:
        u[i] = free[i]
        out[i] = free[i]
        return
    p = z[i]
    g = inertia[i] * (p - free[i])
    for slot in range(incidence.shape[0]):
        e = incidence[slot, i]
        if e < 0:
            break
        j = pairs[e][0] + pairs[e][1] - i
        delta = p - z[j]
        length = wp.length(delta)
        if (bilateral or length > slack[e]) and length > 1.0e-10:
            g += k[e] * ((length - slack[e]) / length) * delta
    new = p - g / bound[i]
    step = new
    if beta > 0.0:
        step += beta * (new - u[i])
    u[i] = new
    out[i] = step


@wp.kernel(enable_backward=False)
def _safeguard(x: wp.array[wp.vec3], gradient: wp.array[wp.vec3], bound: wp.array[float],
               proposal: wp.array[wp.vec3], planes: wp.array2d[wp.vec3],
               normals: wp.array2d[wp.vec3], radius: float, stiffness: float,
               max_move: float):
    i = wp.tid()
    if bound[i] <= 0.0:
        proposal[i] = x[i]
        return
    h = bound[i]
    if planes.shape[0] > 0:
        for j in range(planes.shape[1]):
            n = normals[i, j]
            if wp.dot(n, n) > 0.0 and wp.dot(x[i] - planes[i, j], n) <= radius:
                h += stiffness
    # For tension-only springs H <= diag(m/dt^2 + 2 sum k). Project the
    # learned displacement into a descent ball for that quadratic upper
    # bound. In particular, free ends with very small mass cannot explode.
    center = -gradient[i] / h
    offset = proposal[i] - x[i] - center
    scale = wp.min(1.0, 0.88 * wp.length(center) / wp.max(wp.length(offset), 1.0e-20))
    d = center + scale * offset
    proposal[i] = x[i] + d * wp.min(1.0, max_move / wp.max(wp.length(d), 1.0e-20))


class NetSolver(Solver):
    """Run the official optimizer and constrain its step for a 1D yarn network."""

    def step_fibers(self, state, control):
        """Keep NeDO's carrier and the filaments on the same CUDA stream.

        With DAT disabled there is no variable-sized NeDO pair list to
        overflow. Only this case can skip the per-step status read and
        hand the graph's buffers directly to the constitutive update.
        """
        graph = self.iteration_graph
        if graph is None or not graph.no_cloth_contact or not graph.is_resident(state, (None, None)):
            self.step(state, control, compute_energy=False)
            return
        from nedo.solver.graph import _reset_step_status
        graph.load_controls(control)
        with wp.ScopedStream(warp_stream(state.positions.device), sync_enter=False, sync_exit=False):
            self._launcher.launch(_reset_step_status, 1, [
                graph.status_wp, graph.prepare_pending_wp, graph.finish_flag_wp, graph.condition_wp,
                self.config.iterations, 1, 1])
        graph.graph.replay()
        current = graph.state
        state.positions, state.velocity = current.positions, current.velocity
        state.previous_velocity, state.history = current.previous_velocity, current.history
        state.collision_snapshot = None
        state.frame += 1
        graph.mark_resident(state)

    def detach_fibers(self, state):
        # A topology rebuild or ordinary solver.prepare() is allowed to
        # replace and extend tensors. Do not let it alias the graph's
        # previous-state storage during a subsequent velocity update.
        graph = self.iteration_graph
        if graph is not None and state.positions is graph.state.positions:
            state.positions = state.positions.clone()
            state.velocity = state.velocity.clone()
            state.previous_velocity = state.previous_velocity.clone()
            state.history = state.history.clone()

    def predict(self, state, control, *, inertial_out=None, target_out=None):
        inertia, target = super().predict(state, control, inertial_out=inertial_out, target_out=target_out)
        if target is inertia:
            if target_out is not None:
                # A DAT capture with zero gravity aliases both output arrays.
                return inertia, target
            target = target.clone()
        self.energy.warm_start(target)
        return inertia, target

    def constrain(self, positions, control):
        energy = self.energy
        if isinstance(energy, YarnEnergy) and energy.last is not None:
            x, grad, contact = energy.last
            points = normals = energy.empty
            if contact is not None:
                points = contact.collision_points
                normals = contact.collision_normals
            cfg = self.model.config
            with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
                energy.launcher.launch(_safeguard, len(x), [
                    (x, wp.vec3), (grad, wp.vec3), energy.bound, (positions, wp.vec3),
                    (points, wp.vec3), (normals, wp.vec3),
                    cfg.body_contact_radius, cfg.body_contact_stiffness, energy.max_move,
                ])
        return super().constrain(positions, control)


@wp.kernel(enable_backward=False)
def _diagonal(incidence: wp.array2d[int], inertia: wp.array[float], k: wp.array[float],
              bound: wp.array[float]):
    # The neighbour order is stable, even after a split. A scatter here
    # changes the step size by a few ULPs, enough to redirect a later tear.
    i = wp.tid()
    h = inertia[i]
    for slot in range(incidence.shape[0]):
        e = incidence[slot, i]
        if e < 0:
            break
        h += 2.0*k[e]
    bound[i] = h


@wp.kernel(enable_backward=False)
def _gather(x: wp.array[wp.vec3], pairs: wp.array[wp.vec2i], slack: wp.array[float],
            k: wp.array[float], gradient: wp.array[wp.vec3], bilateral: bool,
            incidence: wp.array2d[int]):
    # Reuse the warm start table. One writer per vertex, with no floating
    # point atomics or sort in the learned optimizer's inner loop.
    i = wp.tid()
    p = x[i]
    g = gradient[i]
    for slot in range(incidence.shape[0]):
        e = incidence[slot, i]
        if e < 0:
            break
        d = p - x[pairs[e][0] + pairs[e][1] - i]
        length = wp.length(d)
        if (bilateral or length > slack[e]) and length > 1.0e-10:
            g += k[e] * ((length - slack[e]) / length) * d
    gradient[i] = g


@wp.kernel(enable_backward=False)
def _tension(x: wp.array[wp.vec3], pairs: wp.array[wp.vec2i], slack: wp.array[float],
             k: wp.array[float], gradient: wp.array[wp.vec4l], bilateral: bool):
    i = wp.tid()
    a, b = pairs[i][0], pairs[i][1]
    d = x[a] - x[b]
    length = wp.length(d)
    if (bilateral or length > slack[i]) and length > 1.0e-10:
        g = k[i] * ((length - slack[i]) / length) * d
        add_force(gradient, a, g)
        add_force(gradient, b, -g)


class YarnEnergy:
    """Adds strand forces to each NeDO iteration, including CUDA graphs.

    Loose strands buckle freely. Explicit stitches also resist compression
    to maintain their length through bends and crossings. k is in N/m.
    """

    def __init__(self, base, yarns, *, capacity=0, max_move=0.005, bilateral=False):
        self.base = base
        self.model = base.model
        self.launcher = KernelLauncher()
        device = base.model.rest.device
        size = max(capacity, len(yarns[0]) if yarns is not None else 0)
        self.pairs = torch.zeros((size, 2), dtype=torch.int32, device=device)
        self.slack = torch.zeros(size, device=device)
        self.k = torch.zeros(size, device=device)
        self.bound = torch.empty_like(self.model.vertex_mass)
        self.empty = self.model.rest.new_empty((0, 0, 3))
        self.last = None
        self.max_move = float(max_move)
        self.bilateral = bilateral
        if not len(self.model.faces):
            # A fine net can transmit tension across many knots in one dt.
            # Warm start NeDO with inexpensive parallel spring sweeps, scaled
            # by the local frequency. No extra neural iterations or topology.
            # Auxiliary angle ties are not physical strand segments.
            physical = len(self.model.edges)
            pitch = float(np.median(yarns[1][:physical]))
            speed = math.sqrt(float(np.median(yarns[2][:physical])) / self.model.material.density)
            frequency_dt = speed * self.model.config.dt / pitch
            condition = math.sqrt(1 + 8 * frequency_dt**2)
            self.momentum = (condition - 1.0) / (condition + 1.0)
            self.sweeps = min(288, max(4, math.ceil(7.0 * frequency_dt)))
            if bilateral:
                self.sweeps = min(40, self.sweeps)
                self.momentum = min(.91, self.momentum)
            degree = int(np.bincount(yarns[0].ravel()).max())
            self.incidence = torch.empty((degree, len(self.bound)), dtype=torch.int32, device=device)
            self.inertia = torch.empty_like(self.bound)
            self.solution, self.even, self.odd = [torch.empty_like(self.model.rest) for _ in range(3)]
        self.refresh(yarns)

    def refresh(self, yarns):
        n = len(yarns[0]) if yarns is not None else 0
        self.count = n
        self.k[n:].zero_()
        if n:
            for dest, values in zip((self.pairs, self.slack, self.k), yarns):
                dest[:n].copy_(torch.as_tensor(values))
        if not len(self.model.faces):
            self.inertia.copy_(self.model.vertex_mass / self.model.config.dt**2)
            if self.bilateral and n >= 4096:
                # Use the resident endpoints. Sorting a large knit and
                # copying the entire incident-edge table after every cut
                # would otherwise stall the GPU between damage samples.
                flat = self.pairs[:n].reshape(-1)
                rows, order = flat.sort(stable=True)
                counts = flat.new_zeros(len(self.bound))
                counts.scatter_add_(0, rows.long(), torch.ones_like(rows))
                ends = counts.cumsum(0)
                slots = ends[rows] - 1 - torch.arange(len(rows), device=rows.device)
                self.incidence.fill_(-1)
                self.incidence[slots, rows] = (order // 2).int()
            else:
                flat = yarns[0].ravel()
                order = np.argsort(flat, kind="stable")
                row = flat[order]
                start = np.cumsum(np.bincount(row, minlength=len(self.bound)))
                table = np.full(tuple(self.incidence.shape), -1, np.int32)
                table[start[row]-1-np.arange(len(row)), row] = order//2
                self.incidence.copy_(torch.from_numpy(table))
            with wp.ScopedStream(warp_stream(self.k.device), sync_enter=False, sync_exit=False):
                self.launcher.launch(_diagonal, len(self.bound), [
                    self.incidence, self.inertia, self.k, self.bound])

    def release(self, released):
        # Only contact stiffness changed. The previous diagonal remains
        # a conservative upper bound, and the incidence table is reusable.
        ids = torch.as_tensor(released, device=self.k.device)
        self.k[self.count-len(ids):self.count].masked_fill_(ids, 0.)

    def warm_start(self, target, pinned=None):
        """Precondition NeDO's prediction, keeping its inertial objective intact."""
        inputs = [None, (target, wp.vec3), self.model.pinned if pinned is None else pinned, self.incidence,
                  (self.pairs, wp.vec2i), self.slack, self.k, self.inertia, self.bound,
                  0., self.bilateral, (self.solution, wp.vec3), None]
        z = target
        with wp.ScopedStream(warp_stream(target.device), sync_enter=False, sync_exit=False):
            for i in range(self.sweeps):
                dest = self.odd if i % 2 else self.even
                inputs[0] = (z, wp.vec3)
                inputs[9] = self.momentum if i else 0.
                inputs[-1] = (dest, wp.vec3)
                self.launcher.launch(_predict_yarn, len(target), inputs)
                z = dest
        target.copy_(self.solution)

    @torch.no_grad()
    def gradient(self, x, *args, **kwargs):
        result = self.base.gradient(x, *args, **kwargs)
        with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
            params = [(x, wp.vec3), (self.pairs, wp.vec2i), self.slack, self.k, (result, wp.vec3), self.bilateral]
            if not len(self.model.faces):
                self.launcher.launch(_gather, len(x), [*params, self.incidence])
            else:
                fixed = (self.base.fixed_forces, wp.vec4l)
                self.launcher.launch(_tension, len(self.pairs), [*params[:4], fixed, self.bilateral])
                self.launcher.launch(merge_forces, len(x), [(result, wp.vec3), fixed])
        if not len(self.model.faces):
            self.last = (x, result, args[2] if len(args) > 2 else kwargs.get("body_contact"))
        return result

    def evaluate(self, x, *args, **kwargs):
        energy, terms = self.base.evaluate(x, *args, **kwargs)
        a, b = self.pairs.T
        extension = (x[a] - x[b]).norm(dim=-1) - self.slack
        if not self.bilateral:
            extension = extension.clamp_min(0)
        terms["yarns"] = 0.5 * (self.k * extension.square()).sum()
        return energy + terms["yarns"], terms
