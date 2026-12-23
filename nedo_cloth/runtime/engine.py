"""Blender-independent integration with the official zhojyu/nedo solver."""
from dataclasses import replace
from hashlib import sha256
import math
from time import perf_counter

import numpy as np
import torch
import warp as wp

from nedo import Control, LearnedOptimizer, Material, ModelBuilder, PhysicsConfig, Solver, State
from nedo.collision.topology import contact_filter_keys
from nedo.config import SolverConfig, inference_weights, load_checkpoint, resolve_device

from .buffers import Buffers, capacity, reserve_model
from .cache import FrameSpool
from .fibers import FiberBundle
from .fingers import Fingers
from .fracture import Net, Surface, interpolate_new
from .grasp import Grasp, GripNetSolver, GripSurfaceSolver
from .settings import CHECKPOINT, ENGINE_REVISION, WEIGHT_SHA256
from .strain import Strain
from .stitches import Stitches
from .yarns import NetSolver, YarnEnergy


def load_network(root):
    wp.init()
    device = resolve_device()
    path = root / "checkpoints" / CHECKPOINT
    if sha256(path.read_bytes()).hexdigest() != WEIGHT_SHA256:
        raise RuntimeError("Unexpected NeDO weight checksum. Restore the bundled checkpoint.")
    data = inference_weights(load_checkpoint(path))
    network = LearnedOptimizer(**data["config"]["network"]).to(device).eval()
    network.load_state_dict(data["network"], strict=True)
    return network


def initial_guess(top, cfg):
    """Select among NeDO's native predictors, leaving its energy unchanged."""
    if cfg.net or not top.pin.any():
        return "gravity"
    if len(top.pitch):
        # A pinned fine mesh transmits tension over many vertices in one dt.
        # Extrapolating gravitational acceleration from the previous solve
        # here can amplify sag near fixed corners. Let the incremental
        # potential apply gravity directly in this regime.
        wave = math.sqrt(cfg.stretch / cfg.density) * cfg.dt / float(np.median(top.pitch))
        if wave > 6:
            return "inertial"
    return "adaptive"


class Simulation:
    def __init__(self, mesh, cfg, network, *, coupled=False):
        self.cfg = cfg
        self.mesh = mesh
        self.device = next(network.parameters()).device
        self.network = network
        topology = Stitches if cfg.stitch else Net if cfg.net else Surface
        self.topology = topology(mesh, cfg)
        self.grasp = (Grasp(mesh, cfg, self.device)
                      if cfg.grip and cfg.grip_strength and cfg.grip_friction else None)
        self.digits = Fingers(mesh, cfg, self.device) if cfg.finger_collision else None
        self.strain = None
        if not cfg.microfibers and cfg.tearing and len(self.topology.bonds) >= (4096 if cfg.yarn else 1536):
            self.strain = Strain(self.topology, self.device)
        self.body_faces = self.tensor(mesh.body_faces, torch.long)
        self.physics = PhysicsConfig(
            dt=cfg.dt, gravity=cfg.gravity, damping_rate=cfg.damping,
            body_contact_radius=cfg.clearance, cloth_contact_radius=cfg.clearance,
            body_contact_stiffness=1000.0, cloth_contact_stiffness=1000.0 if cfg.self_collision else 0.0,
        )
        self.material = Material(density=cfg.density, tri_ke=cfg.stretch, tri_ka=cfg.area,
                                 edge_ke=cfg.bending, friction=cfg.friction)
        self.options = SolverConfig(
            iterations=cfg.iterations, cuda_graph=cfg.graph, dat=cfg.self_collision,
            filter_rings=2 if cfg.self_collision else 1, reuse_contacts=True,
            query_radius=max(4 * cfg.clearance, 0.012),
            collision_backend="grid" if cfg.yarn else "counting",
            initialization=initial_guess(self.topology, cfg),
        )
        self.solver = None
        self.buffers = None
        self.rebuilds = 0
        self.changes = []
        self.timers = dict(solve=0.0, fracture=0.0, rebuild=0.0)
        self._build()
        self.fibers = FiberBundle(self.topology, self.solver.energy) if cfg.microfibers else None
        rest = self.solver.model.rest.clone()
        self.previous_body = self.sample(mesh.body, 0)
        self.previous_pins = self.sample(mesh.pins, 0)
        if self.solver.has_pins:
            rest[self.solver.pin_indices] = self.previous_pins
        self.state = State(rest, torch.zeros_like(rest))
        self.spatial = None
        if cfg.fiber_collision:
            from .spatial_fibers import SpatialFibers
            self.spatial = SpatialFibers(self.fibers, rest, self.digits if cfg.swept_contact else None,
                                         coupled=coupled)
        self.damage = None
        if cfg.fiber_breaks:
            from .ply_damage import PlyDamage
            self.damage = PlyDamage(self.spatial)
        self.alpha = torch.arange(1, cfg.substeps + 1, device=self.device,
                                  dtype=torch.float32)[:, None, None] / cfg.substeps
        self.thread_samples = None
        segments = getattr(self.topology, "rung_segments", 1)
        if segments > 1:
            self.thread_samples = torch.arange(1, segments, device=self.device,
                                               dtype=torch.float32)[None, :, None] / segments

    def tensor(self, a, dtype=torch.float32):
        return torch.as_tensor(a, dtype=dtype, device=self.device).contiguous()

    def sample(self, values, frame):
        # A read-only memory map must not be handed to a mutable tensor.
        return self.tensor(np.array(values[min(frame, len(values) - 1)], copy=True))

    def _route_threads(self, body):
        """Project only live knit filaments, reusing NeDO's current body BVH."""
        top = self.topology
        if self.thread_samples is None or not len(top.live_rungs):
            return None
        query = self.solver.body_query
        links = np.asarray(top.rungs, np.int32)[top.live_rungs]
        a, b = self.state.positions[self.tensor(links, torch.long)].unbind(1)
        sample = torch.lerp(a[:, None], b[:, None], self.thread_samples)
        flat = sample.reshape(-1, 3)
        contact = query.allocate_planes(len(flat), self.device)
        query.query_into(flat, body, body, contact, refit=False)
        normal = contact.collision_normals
        distance = ((flat[:, None] - contact.collision_points) * normal).sum(-1)
        clearance = max(self.cfg.clearance, self.cfg.radius)
        if distance.shape[1] == 1:
            closest, outward = distance[:, 0], normal[:, 0]
        else:
            closest, ids = distance.min(dim=1)
            outward = normal[torch.arange(len(flat), device=self.device), ids]
        correction = (clearance - closest).clamp_min(0.)
        # A newborn or slack link must not kink because of submillimetre
        # differences between the two contact evaluations.
        limit = .5 * (b - a).norm(dim=1, keepdim=True)
        corrected = torch.minimum(correction.view(len(links), -1), limit)
        return (sample + outward.view_as(sample) * corrected[..., None]).cpu().numpy()

    def _build(self):
        """Invalidate all face/hinge/contact and learned graph caches on a split."""
        top, cfg = self.topology, self.cfg
        rest = self.tensor(top.rest)
        faces = self.tensor(top.faces, torch.long)
        pinned = self.tensor(top.pin, torch.bool)
        stitches = None
        if cfg.self_collision and not cfg.yarn and top.births:
            # A newborn pair occupies exactly the same position. Exclude the
            # immediate original fan from DAT so a cut cannot lock itself shut.
            # These are filter aliases only. They exert no stitch forces.
            children = np.arange(len(top.mesh.rest), len(top.rest))
            src = top.original[children]
            ids = self.tensor(np.column_stack((children, src, src)), torch.long)
            stitches = (ids, rest.new_zeros(len(ids)))
        model = ModelBuilder(rest, faces, pinned=pinned, stitches=stitches).build(
            self.material, self.physics, filter_rings=self.options.filter_rings)
        if cfg.yarn:
            edges = self.tensor(top.edges, torch.long)
            vt, ee = contact_filter_keys(faces, edges, len(rest), self.options.filter_rings)
            if cfg.self_collision and top.twins:
                # Two halves start exactly coincident at the freshly cut tip.
                # Exclude only this pair. Other strands can still self-collide.
                left, right = self.tensor(top.twins, torch.long).T
                ee = torch.cat((ee, left * len(edges) + right,
                                right * len(edges) + left)).unique(sorted=True)
            model = replace(model, edges=edges, vertex_mass=self.tensor(top.mass()),
                            rest_edge_length=(rest[edges[:, 0]] - rest[edges[:, 1]]).norm(dim=1),
                            vertex_triangle_filter=vt, edge_edge_filter=ee)
        elif np.any(top.broken) and len(model.bending_indices):
            # A first cut in a closed fan can release a hinge before any
            # endpoint disconnects. Later cuts split the two independent fans.
            shared = top.original[model.bending_indices[:, 2:].cpu().numpy()]
            a, b = np.sort(shared, axis=1).T
            u, v = top.bonds[top.broken].T
            n = np.int64(len(top.mesh.rest))
            cut = np.isin(a.astype(np.int64) * n + b, u.astype(np.int64) * n + v)
            model.bending_weight[self.tensor(cut, torch.bool)] = 0

        if not cfg.yarn:
            # Sum triangle masses in a fixed order just like later tears.
            thirds = model.face_area.cpu().numpy().astype(np.float64) * (cfg.density / 3.)
            masses = np.bincount(top.faces.ravel(), weights=thirds.repeat(3), minlength=len(rest))
            model.vertex_mass.copy_(torch.from_numpy(masses.astype(np.float32)))

        body_query = self.solver.body_query if self.solver is not None else None
        solver_cls = NetSolver if cfg.yarn else Solver
        if self.grasp is not None or self.digits is not None:
            solver_cls = GripNetSolver if cfg.yarn else GripSurfaceSolver
        reusable = cfg.tearing and cfg.graph and not cfg.self_collision and cfg.protect_pins
        real_pins = None
        if reusable:
            real_pins = model.pinned.nonzero().flatten()
            model = reserve_model(model, top, capacity(top))
        self.solver = solver_cls(model, self.network, self.body_faces, config=self.options,
                                 body_query=body_query, pin_indices=real_pins)
        # Use a fixed launch plan, never timing-dependent selection
        # during a bake. Keep upstream defaults on unmeasured devices.
        fused = self.solver.inference_network()
        if getattr(fused, "block", 0) == 64 and torch.cuda.get_device_capability(self.device) == (12, 0):
            if fused.vertices >= 65536:
                fused.encode_warps = 2
            fused.update_stages = 3
        if len(model.faces) or cfg.self_collision:
            self.solver.energy.fixed_forces = torch.zeros(
                (len(model.rest), 4), device=self.device, dtype=torch.int64)
        if self.grasp is not None or self.digits is not None:
            self.solver.fingers = (self.grasp.ids_gpu if self.grasp is not None
                                   else torch.empty(0, device=self.device, dtype=torch.int32))
            self.solver.digits = self.digits
            if self.digits is not None:
                self.digits.reserve(len(model.rest), top.edges if cfg.yarn else None)
        # Limit the step controller on the non-DAT path as well. The initial
        # update uses the official learned scale. The cap prevents feedback
        # blow-up when a high-strain region suddenly loses its neighbours.
        if self.solver.max_log_scale is None:
            pitch = float(np.median(top.pitch)) if len(top.pitch) else 0.01
            limit = max(0.0002, 0.5 * pitch)
            if not cfg.yarn:
                # On dense membranes the hinge contribution grows as h^-2
                # relative to stretch. A half-edge step can then invert a
                # single triangle, creating a false tensile spike. Reduce
                # the step smoothly in this regime without extra iterations.
                relative = cfg.bending / (cfg.stretch * pitch**2)
                if relative > 1.:
                    # The hinge gradient itself grows as the mesh is
                    # refined. In the bending-dominated regime taper the
                    # displacement cap again, keeping the usual limit on
                    # coarse panels. This does not affect the yarn solver.
                    taper = min(1., 5. / relative)
                    limit = pitch * max(.008, .5 * taper / (2.*relative - 1.))
            self.solver.max_log_scale = math.log(limit)
        if reusable:
            self.buffers = Buffers(self.solver, top)
        elif (yarns := top.yarns()) is not None:
            self.solver.energy = YarnEnergy(self.solver.energy, yarns, bilateral=cfg.stitch,
                                            max_move=0.2 * top.spacing if cfg.yarn else 0.005)
        self.pin_ids = None
        if not cfg.yarn and top.births and self.solver.has_pins:
            remap = (np.cumsum(top.mesh.pin) - 1)[top.original[top.pin]]
            self.pin_ids = self.tensor(remap, torch.long)
        self.rebuilds += 1

    def _transfer(self, born):
        state = self.state
        state.collision_snapshot = None
        state.body_contact = None
        n = len(self.topology.rest)
        old = n - len(born)
        reuse = self.buffers is not None and n <= self.buffers.size
        graph = self.solver.iteration_graph
        resident = (reuse and self.spatial is not None and graph is not None
                    and graph.no_cloth_contact and graph.is_resident(state, (None, None))
                    and state.positions is graph.state.positions)
        if reuse:
            self.buffers.refresh(self.solver, self.topology, added=bool(born))
            if self.digits is not None and self.cfg.yarn:
                self.digits.update_edges(self.topology.edges)
        else:
            if self.spatial is not None:
                self.solver.detach_fibers(state)
                self.spatial.stages.clear()
            self._build()
        if self.fibers is not None:
            self.fibers.bind(self.solver.energy)
            if self.spatial is not None:
                self.spatial.split()
        capacity_now = len(self.solver.model.rest)
        if not born:
            return
        # All net tail parents are original knots. For cloth, follow a chain
        # of copies within this same event back to its current source.
        left, right, alpha = [], [], []
        for p, q, weight in born:
            left.append(p if p < old else left[p-old])
            right.append(q if q < old else right[q-old])
            alpha.append(weight)
        a, b = self.tensor(left, torch.long), self.tensor(right, torch.long)
        mix = self.tensor(alpha)[:, None]

        def extend(tensor):
            if len(tensor) != capacity_now:
                tensor = torch.nn.functional.pad(tensor[:old], (0, 0, 0, capacity_now-old))
            tensor[old:n] = torch.lerp(tensor[a], tensor[b], mix)
            return tensor

        state.positions = extend(state.positions)
        state.velocity = extend(state.velocity)
        if state.previous_velocity is not None:
            state.previous_velocity = extend(state.previous_velocity)
        if state.history is not None:
            state.history.last_gradient = extend(state.history.last_gradient[0])[None]
            state.history.last_update = extend(state.history.last_update[0])[None]
        if resident:
            # No pointer changed. The new rows already live inside the
            # captured graph, including their velocity and learned history.
            graph.mark_resident(state)

    def _begin_frame(self, index):
        pins = self.sample(self.mesh.pins, index) if len(self.mesh.pins) > 1 else self.previous_pins
        body = self.sample(self.mesh.body, index) if len(self.mesh.body) > 1 else self.previous_body
        p = torch.lerp(self.previous_pins[None], pins[None], self.alpha)
        contact = self.grasp.controls(index, self.state.positions) if self.grasp is not None else None
        if self.digits is not None:
            fingers = self.digits.controls(index)
            contact = fingers if contact is None else torch.cat((contact, fingers), dim=1)
        if contact is not None and self.pin_ids is None:
            p = torch.cat((p, contact), dim=1)
        b = torch.lerp(self.previous_body[None], body[None], self.alpha)
        self.next_pins, self.next_body = pins, body
        self.contact, self.targets = contact, p
        self.packets = fingers if self.digits is not None else None
        self.body_steps = b
        self.budget = self.cfg.limit

    def _control(self, j):
        targets = None
        if self.solver.has_pins or self.contact is not None:
            targets = self.targets[j] if self.pin_ids is None else self.targets[j, self.pin_ids]
            if self.pin_ids is not None and self.contact is not None:
                targets = torch.cat((targets, self.contact[j]))
        body = self.body_steps
        return Control(self.previous_body if j == 0 else body[j-1], body[j], targets)

    def _carrier(self, j):
        self.solver.step_fibers(self.state, self._control(j))
        self.fibers.advance(self.state.positions, read=False)
        packet = self.packets[j] if self.digits is not None else None
        return self.state, self.solver, packet

    def _damage(self, index, start, stop, last):
        cfg, top = self.cfg, self.topology
        t0 = perf_counter()
        # GPU strain does not need a second full position transfer for
        # intermediate damage samples. Live knit links still use x for
        # their arc lengths. Always validate the output cache frame.
        strain = None
        if self.spatial is not None:
            if cfg.tearing and self.damage is None:
                self.spatial.measure()
                strain = self.fibers.host.copy_(self.fibers.strain[:len(top.bonds)]).numpy()
        elif self.fibers is not None:
            strain = self.fibers.advance(self.state.positions)
        x = None
        runs = cfg.stitch and top.updated.any()
        if (last or (self.strain is None and strain is None and cfg.tearing and self.damage is None)
                or runs or len(getattr(top, "live_rungs", ()))):
            x = self.state.positions[:len(top.rest)].cpu().numpy()
            if not np.isfinite(x).all():
                raise FloatingPointError(f"Unstable solve at frame {cfg.start + index}. Increase substeps.")
        self.timers["solve"] += perf_counter() - t0
        if cfg.tearing:
            t0 = perf_counter()
            initial = len(top.births)
            if self.strain is not None:
                strain = self.strain.measure(self.state.positions, self.solver.model.faces)
            paths = self._route_threads(self.body_steps[stop - 1])
            args = ((stop - start) * cfg.dt, self.budget, cfg.start + index, strain)
            if self.damage is not None:
                n, changed, spent = self.damage.advance(x, *args[:3], stop)
                self.budget -= spent
            elif paths is not None:
                n, changed = top.advance(x, *args, paths=paths)
                if not changed:
                    self.solver.energy.refresh(top.yarns())
            else:
                n, changed = top.advance(x, *args)
            if self.damage is None:
                self.budget -= n
            self.timers["fracture"] += perf_counter() - t0
            if changed:
                born = top.births[initial:]
                self.changes.append(dict(frame=cfg.start + index, substep=stop,
                                         cuts=n, new_vertices=len(born)))
                t0 = perf_counter()
                if cfg.stitch and not born:
                    self.solver.energy.release(np.repeat(~top.live, top.links.shape[1]))
                else:
                    self._transfer(born)
                if born and x is not None:
                    x = interpolate_new(x, born)
                self.timers["rebuild"] += perf_counter() - t0
        return x

    def frame(self, index):
        return advance_frame([self], index)[0]


@torch.no_grad()
def advance_frame(simulations, index):
    """Predict every object, resolve contacts simultaneously, then feed
    the impulses to all carriers before advancing any of them again.
    """
    first = simulations[0]
    cfg = first.cfg
    scene = first.spatial.scene if first.spatial is not None else None
    if scene is not None and len(scene.members) != len(simulations):
        raise ValueError("A coupled scene must advance all of its objects together")
    for sim in simulations:
        sim._begin_frame(index)
    checks = min(cfg.substeps, cfg.checks) if cfg.tearing or cfg.microfibers else 1
    start = 0
    for i in range(1, checks+1):
        stop = i*cfg.substeps//checks
        t0 = perf_counter()
        if scene is None:
            controls = [first._control(j) for j in range(start, stop)]
            first.solver.step_many(first.state, controls, compute_last_energy=False)
        else:
            for j in range(start, stop):
                scene.step([sim._carrier(j) for sim in simulations])
        elapsed = perf_counter()-t0
        results = []
        for sim in simulations:
            sim.timers["solve"] += elapsed
            results.append(sim._damage(index, start, stop, i == checks))
        start = stop
    if scene is not None:
        t0 = perf_counter()
        scene.finish()
        elapsed = perf_counter()-t0
        for sim in simulations:
            sim.timers["solve"] += elapsed
    for sim, x in zip(simulations, results):
        sim.previous_pins, sim.previous_body = sim.next_pins, sim.next_body
        if sim.grasp is not None:
            sim.grasp.feedback(index, x)
    return results


def make_scene(inputs, network):
    coupled = len(inputs) > 1
    if coupled:
        from .fiber_scene import FiberScene
        times = {(cfg.unit, cfg.start, cfg.frames, cfg.fps, cfg.substeps, cfg.checks)
                 for _, cfg, _ in inputs}
        if len(times) != 1 or any(not cfg.fiber_collision for _, cfg, _ in inputs):
            raise ValueError("联合烘焙需要所有物体启用全空间独立碰撞，并共用时间范围、子步、检测频率和单位")
    simulations = [Simulation(mesh, cfg, network, coupled=coupled) for mesh, cfg, _ in inputs]
    if coupled:
        FiberScene([s.spatial for s in simulations])
    return simulations


def run(mesh, settings, network, directory, progress):
    return run_group([(mesh, settings, directory)], network, progress)[0]


def run_group(inputs, network, progress):
    from contextlib import ExitStack
    started = perf_counter()
    simulations = make_scene(inputs, network)
    timings = []
    with ExitStack() as stack:
        spools = []
        for sim, (mesh, cfg, directory) in zip(simulations, inputs):
            spool = FrameSpool(directory, sim.fibers if cfg.fiber_geometry else None, sim.spatial)
            stack.callback(spool.close)
            spool.append(sim.state.positions[:len(mesh.rest)].cpu().numpy())
            spools.append(spool)
        progress(1, 0, sum(len(sim.mesh.rest) for sim in simulations))
        for i in range(1, simulations[0].cfg.frames):
            frame_start = perf_counter()
            frames = advance_frame(simulations, i)
            # Include all GPU work for the frame, including the last
            # clearance pass when the user has disabled detail geometry.
            if simulations[0].spatial is not None:
                torch.cuda.current_stream(simulations[0].device).synchronize()
            timings.append(1000.0*(perf_counter()-frame_start))
            for spool, sim, x in zip(spools, simulations, frames):
                spool.append(x, getattr(sim.topology, "routes", None))
            progress(i+1, sum(int(s.topology.broken.sum()) for s in simulations), sum(map(len, frames)))
        for spool, sim in zip(spools, simulations):
            spool.publish(sim.topology, sim.cfg.unit)
    return [_report(sim, timings, started) for sim in simulations]


def _report(simulation, timings, started):
    topology, settings, mesh = simulation.topology, simulation.cfg, simulation.mesh
    steady = timings[1:] or timings
    return dict(
        engine="zhojyu/nedo", revision=ENGINE_REVISION, gpu=torch.cuda.get_device_name(simulation.device),
        torch=str(torch.__version__), warp=wp.__version__, graph=settings.graph,
        predictor=simulation.options.initialization,
        strand_sweeps=getattr(simulation.solver.energy, "sweeps", 0),
        frames=settings.frames, start=settings.start, fabric=settings.fabric,
        initial_vertices=len(mesh.rest), final_vertices=len(topology.rest), triangles=len(topology.faces),
        cuts=int(topology.broken.sum()), ladder_count=len(getattr(topology, "rungs", [])),
        grip=simulation.grasp.report() if simulation.grasp is not None else None,
        fingers=simulation.digits.report() if simulation.digits is not None else None,
        fiber_collision=simulation.spatial.report() if simulation.spatial is not None else None,
        fibers=simulation.fibers.report() if simulation.fibers is not None else None,
        stitches=topology.report() if settings.stitch else None,
        peak_strain=topology.peak, rebuilds=simulation.rebuilds, events=simulation.changes,
        first_frame_ms=timings[0], mean_ms=float(np.mean(steady)), p95_ms=float(np.percentile(steady, 95)),
        totals_s=simulation.timers, runtime_s=perf_counter() - started,
        peak_allocated_mib=torch.cuda.max_memory_allocated(simulation.device) / 1048576,
    )
