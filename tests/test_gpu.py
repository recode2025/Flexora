"""Optional CUDA tests of the pinned NeDO checkpoint and dynamic topology.

Run with NEDO_TEST_GPU=1 inside the solver virtual environment.
"""
import gc
import math
import os
from pathlib import Path

import numpy as np
import pytest

from tests.fixtures import grip_sample, surface_sample
from nedo_cloth.runtime.settings import QUALITY, Settings

pytestmark = pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def network():
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    from nedo_cloth.runtime.engine import load_network
    return load_network(ROOT)


@pytest.fixture(autouse=True)
def release_graphs():
    yield
    gc.collect()


@pytest.mark.parametrize("fabric", ["STOCKING", "WOVEN", "FISHNET"])
@pytest.mark.parametrize("dense", [False, True])
def test_gpu_strain_and_split_buffers_match_reference(fabric, dense, network):
    import torch
    from nedo import ModelBuilder
    from nedo.nn.network import MeshGraph
    from nedo_cloth.runtime.engine import Simulation
    from nedo_cloth.runtime.strain import Strain
    from nedo_cloth.runtime.fracture import interpolate_new
    cfg = Settings.preset(fabric, tear_ratio=5, gravity=.1, frames=12, substeps=4,
                          iterations=6, checks=1, limit=20)
    mesh = surface_sample(cfg, 96, 96) if dense else surface_sample(cfg, 10, 14)
    sim = Simulation(mesh, cfg, network)
    top = sim.topology
    assert sim.buffers is not None
    sim.frame(1)
    assert not top.broken.any()
    device = sim.device
    native = Strain(top, device)
    rng = np.random.default_rng(271)
    for i in range(4):
        x = top.rest.copy()
        x += .003 * rng.standard_normal(x.shape).astype(np.float32)
        got = native.measure(sim.tensor(x), sim.solver.model.faces)
        np.testing.assert_allclose(got, top.strain(x), rtol=2e-5, atol=2e-6)
        before = len(top.births)
        v = sim.state.velocity[:len(x)].cpu().numpy()
        old = sim.state.positions[:len(x)].cpu().numpy()
        strain = np.zeros_like(top.pitch)
        valid = np.flatnonzero(~top.blocked & ~top.broken)
        chosen = valid[np.argsort(np.abs(mesh.rest[top.bonds[valid, 0], 0]))[:12]]
        # Force exactly these bonds, including the stronger transverse knit.
        strain[chosen] = 2 * top.threshold[chosen]
        assert top.advance(x, .01, 12, i+2, strain)[0] == 12
        children = top.births[before:]
        sim._transfer(children)
        n = len(top.rest)
        np.testing.assert_allclose(sim.state.positions[:n].cpu(), interpolate_new(old, children), atol=2e-7)
        np.testing.assert_allclose(sim.state.velocity[:n].cpu(), interpolate_new(v, children), atol=2e-7)
        model = sim.solver.model
        assert sim.buffers.fused.live_count.item() == n
        assert model.pinned[n:].all() and not model.vertex_mass[n:].any()
        if cfg.net:
            np.testing.assert_allclose(model.vertex_mass[:n].cpu(), top.mass(), rtol=1e-6)
            np.testing.assert_array_equal(model.edges.cpu(), top.edges)
        else:
            reference = ModelBuilder(sim.tensor(top.rest), sim.tensor(top.faces, torch.long)).build(
                sim.material, sim.physics, filter_rings=1)
            torch.testing.assert_close(model.vertex_mass[:n], reference.vertex_mass,
                                       rtol=2e-6, atol=1e-11)
            torch.testing.assert_close(model.face_area, reference.face_area)
            np.testing.assert_array_equal(model.faces.cpu(), top.faces)
            np.testing.assert_array_equal(model.bending_indices.cpu(), top.hinges())
            np.testing.assert_allclose(model.bending_weight.cpu(), top.pitch * cfg.bending * ~top.broken)
        loops = torch.arange(len(model.rest), device=device).expand(2, -1)
        graph = MeshGraph.build(torch.cat((model.edges.T, model.edges.T.flip(0), loops), dim=1),
                                len(model.rest))
        torch.testing.assert_close(sim.solver.graph.row_ptr, graph.row_ptr)
        torch.testing.assert_close(sim.solver.graph.neighbors, graph.neighbors)
        counts = graph.row_ptr[1:] - graph.row_ptr[:-1]
        rows = torch.repeat_interleave(torch.arange(len(model.rest), device=device), counts)
        slots = torch.arange(len(rows), device=device) - graph.row_ptr[rows]
        f = sim.buffers.fused
        torch.testing.assert_close(f.neighbors[slots, rows].long(), graph.neighbors)
        torch.testing.assert_close(f.inverse_degree[:len(model.rest)], 1 / counts)
    # A second solve must actually consume the refreshed tensors.
    positions = sim.frame(2)
    assert np.isfinite(positions).all() and np.abs(positions).max() < .5


def test_yarn_gradient_matches_energy_and_has_no_compression(network):
    import torch
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("FISHNET", frames=3, tearing=False, graph=False, gravity=0)
    sim = Simulation(surface_sample(cfg, 6, 8), cfg, network)
    solver = sim.solver
    x = sim.state.positions
    kw = dict(cloth_pairs=solver._empty_pairs)
    energy = solver.energy
    for factor in (.55, 1.2):
        p = (x * factor).contiguous()
        force = energy.gradient(p, p, p, **kw)
        value, terms = energy.evaluate(p, p, p, **kw)
        assert torch.isfinite(force).all()
        torch.testing.assert_close(force.sum(dim=0), torch.zeros_like(p[0]), atol=2e-6, rtol=0)
        if factor < 1:
            assert terms["yarns"].item() == 0
            assert torch.count_nonzero(force).item() == 0
        else:
            assert terms["yarns"].item() > .001
            index = force.abs().argmax().item()
            delta = torch.zeros_like(p)
            eps = 1e-4
            delta.reshape(-1)[index] = eps
            plus = energy.evaluate(p+delta, p, p, **kw)[0]
            minus = energy.evaluate(p-delta, p, p, **kw)[0]
            numerical = (plus - minus) / (2 * eps)
            torch.testing.assert_close(force.flatten()[index], numerical, rtol=.003, atol=.0001)


def test_inactive_graph_rows_cannot_affect_the_learned_step(network):
    import torch
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings(frames=24)
    mesh = surface_sample(cfg, 18, 22)
    sim = Simulation(mesh, cfg, network)
    model = sim.solver.model
    n = len(mesh.rest)
    assert n < len(model.rest)
    fused = sim.solver.inference_network()
    history = network.initial_history(model.rest[None])
    gradient = torch.randn_like(model.rest)[None]
    inputs = dict(pinned=model.pinned, graph=sim.solver.graph)
    with torch.no_grad():
        update, next_history = fused(gradient=gradient, history=history, **inputs)
        baseline = update[:, :n].clone()
        scale = next_history.log_scale.clone()
        gradient[:, n:] = 1e6
        history.last_gradient[:, n:] = 10.
        history.last_update[:, n:] = -1.
        update, next_history = fused(gradient=gradient, history=history, **inputs)
        torch.testing.assert_close(update[:, :n], baseline, rtol=1e-6, atol=1e-7)
        torch.testing.assert_close(next_history.log_scale, scale, rtol=1e-6, atol=1e-7)


def test_ladder_routes_over_convex_collider(network):
    import trimesh
    import torch
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("STOCKING", frames=4, clearance=.002)
    mesh = surface_sample(cfg, 8, 12)
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=.085)
    mesh.body = np.asarray(sphere.vertices[None], np.float32)
    mesh.body_faces = np.asarray(sphere.faces, np.int32)
    sim = Simulation(mesh, cfg, network)
    body = sim.previous_body
    sim.solver.body_query.refit(body)
    top = sim.topology
    top.rungs = [(0, 1)]
    top.live_rungs = np.array([0], dtype=np.int32)
    sim.state.positions[:2] = torch.tensor([[-.06, 0, .064], [.06, 0, .064]], device=sim.device)
    curve = sim._route_threads(body)[0]
    radius = np.linalg.norm(curve, axis=1)
    # A straight chord would pass 21 mm inside the sphere at the midpoint.
    assert radius.min() > .086 and radius.max() < .088
    assert curve[len(curve)//2, 2] > .086


@pytest.mark.parametrize("nx,expected,spread", [(24, 31, 10), (120, 24, 45)])
def test_net_onset_converges_and_gravity_alone_does_not_shred_clamps(nx, expected, spread, network):
    from nedo_cloth.runtime.engine import Simulation
    onsets, cuts = [], []
    for substeps, iterations, checks in QUALITY.values():
        cfg = Settings.preset("FISHNET", substeps=substeps, iterations=iterations, checks=checks)
        mesh = surface_sample(cfg, nx, nx*4//3)
        sim = Simulation(mesh, cfg, network)
        for i in range(1, cfg.frames):
            sim.frame(i)
        onsets.append(sim.changes[0]["frame"])
        cuts.append(int(sim.topology.broken.sum()))
        assert sim.topology.peak < 1.5
        del sim
        gc.collect()
    assert all(abs(t - expected) <= 2 for t in onsets), onsets
    assert max(cuts) - min(cuts) <= spread, cuts


def test_unpinned_net_falls_as_one_without_artificial_damping(network):
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("FISHNET", substeps=4, iterations=6, checks=1, frames=8, damping=0)
    mesh = surface_sample(cfg, 18, 24)
    mesh.pin[:] = False
    mesh.pins = np.empty((1, 0, 3), np.float32)
    sim = Simulation(mesh, cfg, network)
    for i in range(1, cfg.frames):
        x = sim.frame(i)
        n = i * cfg.substeps
        travel = cfg.gravity * cfg.dt**2 * n * (n + 1) / 2
        np.testing.assert_allclose(x, mesh.rest - [0, travel, 0], atol=3e-5)
    assert not sim.topology.broken.any()


@pytest.mark.parametrize("kind", ["WOVEN", "STOCKING", "FISHNET"])
def test_same_two_second_pull_is_consistent_across_frame_rates(kind, network):
    """Measure onset in seconds under the same motion at 24, 30 and 60 fps."""
    from nedo_cloth.runtime.engine import Simulation
    onsets = []
    base, iterations, checks = QUALITY["BALANCED"]
    for fps in (24, 30, 60):
        steps = math.ceil(base * 24 / fps)
        cfg = Settings.preset(kind, fps=fps, frames=2*fps + 1,
                              substeps=steps, iterations=iterations, checks=min(steps, checks))
        mesh = surface_sample(cfg)
        sim = Simulation(mesh, cfg, network)
        for index in range(1, cfg.frames):
            sim.frame(index)
            if sim.changes:
                event = sim.changes[0]
                assert event["cuts"] > 0
                onsets.append((index - 1 + event["substep"] / steps) / fps)
                break
        del sim
        gc.collect()
    assert len(onsets) == 3 and max(onsets) - min(onsets) <= 1/24, (kind, onsets)
    print("ONSET_SECONDS", kind, onsets)


@pytest.mark.parametrize("kind,nx", [("STOCKING", 144), ("WOVEN", 120), ("WOVEN", 144), ("WOVEN", 168)])
def test_dense_surface_fracture_begins_in_weak_zone_not_at_the_clamp(kind, nx, network):
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset(kind)
    mesh = surface_sample(cfg, nx, 4*nx//3)
    sim = Simulation(mesh, cfg, network)
    for i in range(1, 30):
        sim.frame(i)
        if sim.changes:
            break
    assert sim.changes and 18 <= sim.changes[0]["frame"] <= 28
    first_bonds = sim.topology.bonds[sim.topology.broken]
    assert (mesh.weak[first_bonds].mean(axis=1) > .65).all()


@pytest.mark.parametrize("fabric", ["STOCKING", "FISHNET", "WOVEN"])
def test_pull_test_produces_physical_cracks_and_preserves_clamps(fabric, network, tmp_path):
    from nedo_cloth.runtime.engine import run
    from nedo_cloth.runtime.cache import to_blender
    cfg = Settings.preset(fabric, refine=int(fabric == "STOCKING"))
    mesh = surface_sample(cfg)
    report = run(mesh, cfg, network, tmp_path, lambda *_: None)
    assert report["engine"] == "zhojyu/nedo" and report["cuts"] > 0
    assert report["rebuilds"] <= 3
    assert report["peak_strain"] < 5
    assert report["events"][0]["frame"] > 8
    counts = np.bincount([e["frame"] for e in report["events"]], [e["cuts"] for e in report["events"]])
    assert counts.max() <= cfg.limit
    x = np.fromfile(tmp_path / "cloth.pc2", dtype="<f4", offset=32).reshape(cfg.frames, -1, 3)
    assert np.isfinite(x).all() and np.abs(x).max() < 9
    expected = np.stack([to_blender(pins, cfg.unit) for pins in mesh.pins])
    np.testing.assert_allclose(x[:, :len(mesh.pin)][:, mesh.pin], expected, atol=3e-6)
    extra = x[:, len(mesh.rest):]
    with np.load(tmp_path / "topology.npz") as meta:
        if cfg.net:
            assert extra.shape[1] == 2 * report["cuts"]
            gaps = extra[:, ::2] - extra[:, 1::2]
        else:
            gaps = extra - x[:, meta["original"][len(mesh.rest):]]
        assert not np.any(gaps[0])
        assert np.linalg.norm(gaps[-1], axis=1).max() > .002
        if cfg.knit:
            assert len(meta["died"]) > 2
            assert (meta["died"] < cfg.frames).any()
            assert (meta["born"] <= meta["died"]).all()


@pytest.mark.parametrize("net,dat,graph", [(False, True, True), (True, True, True),
                                           (False, False, False), (True, False, False)])
def test_collision_and_rebuild_paths(net, dat, graph, network, tmp_path):
    from nedo_cloth.runtime.engine import run
    cfg = Settings.preset("FISHNET" if net else "WOVEN", self_collision=dat, graph=graph,
                          frames=12, gravity=1, substeps=4, iterations=7, checks=1,
                          protect_pins=False, limit=2, tear_ratio=1.08)
    mesh = surface_sample(cfg, 10, 12, body=True)
    mesh.body = np.repeat(mesh.body, cfg.frames, axis=0)
    mesh.body[:, :, 2] += np.linspace(0, .025, cfg.frames)[:, None]
    report = run(mesh, cfg, network, tmp_path, lambda *_: None)
    assert report["cuts"] and report["rebuilds"] > 1
    x = np.fromfile(tmp_path / "cloth.pc2", dtype="<f4", offset=32)
    assert np.isfinite(x).all() and np.abs(x).max() < 1


@pytest.mark.parametrize("kind,dat,graph", [
    ("STOCKING", False, True), ("WOVEN", True, True), ("FISHNET", True, False)])
def test_repeated_bake_produces_same_cracks_and_trajectories(kind, dat, graph, network, tmp_path):
    from nedo_cloth.runtime.engine import run
    cfg = Settings.preset(kind, self_collision=dat, graph=graph, frames=16,
                          gravity=1, substeps=4, iterations=7, checks=2,
                          limit=4, tear_ratio=1.08)

    def bake():
        mesh = surface_sample(cfg, 12, 16, body=True)
        mesh.body = np.repeat(mesh.body, cfg.frames, axis=0)
        mesh.body[:, :, 2] += np.linspace(0, .025, cfg.frames)[:, None]
        report = run(mesh, cfg, network, tmp_path, lambda *_: None)
        assert report["cuts"]
        with np.load(tmp_path/"topology.npz") as topology:
            values = {k: topology[k].tobytes() for k in topology.files}
        return (report["events"], values,
                {f.name: f.read_bytes() for f in tmp_path.glob("*.pc2")})

    assert bake() == bake()


def test_stable_elasticity_preserves_official_gradient(network):
    import torch
    from nedo.energy import Energy
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("WOVEN", graph=False, tearing=False)
    sim = Simulation(surface_sample(cfg, 8, 10), cfg, network)
    x = sim.state.positions.clone()
    x[:, 0] *= 1.03
    x[:, 2] += .01*torch.sin(27*x[:, 1])
    stable = sim.solver.energy
    original = Energy(sim.solver.model, sim.options)
    expected = original.gradient(x, x, x, cloth_pairs=None)
    actual = stable.gradient(x, x, x, cloth_pairs=None)
    assert not stable.fixed_forces.any()
    torch.testing.assert_close(actual, expected, rtol=5e-5, atol=1e-6)
    assert torch.equal(actual, stable.gradient(x, x, x, cloth_pairs=None))


@pytest.mark.parametrize("fabric", ["STOCKING", "FISHNET"])
def test_grips_open_a_central_tear_and_release_without_a_graph_rebuild(fabric, network):
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset(fabric, gravity=1.5, damping=4., grip=True,
                          limit=5 if fabric == "FISHNET" else 12, knot_shear=.025,
                          refine=int(fabric == "STOCKING"), ladders=.92, ladder_span=12.)
    mesh = grip_sample(cfg)
    mesh.pin |= mesh.rest[:, 1] < -.1999
    mesh.pins = mesh.rest[None, mesh.pin]
    sim = Simulation(mesh, cfg, network)
    gap, events = [], []
    for i in range(1, cfg.frames):
        x = sim.frame(i)
        assert np.max(np.abs(x)) < 1.
        knots = x[:len(mesh.rest)]
        np.testing.assert_allclose(knots[mesh.pin], mesh.pins[0], atol=1e-6)
        centers = [np.average(knots[:, 0], weights=w) for w in mesh.grip.T]
        gap.append(centers[1] - centers[0])
        events.append(sim.topology.broken.sum())
    assert sim.rebuilds == 1
    assert events[10] == 0 and events[20] > 5
    assert max(gap) > .195 and gap[-1] < max(gap) - .06
    assert np.count_nonzero(np.diff(events)) >= 3 and np.min(np.diff(events)) >= 0
    top = sim.topology
    cuts = mesh.rest[top.bonds[top.broken], 0].mean(axis=1)
    assert np.mean(np.abs(cuts) < .03) > .5
    if cfg.knit:
        assert len(top.rungs) > len(top.live_rungs) > 0
    else:
        assert len(top.edges) - len(mesh.edges) == events[-1]


@pytest.mark.parametrize("graph,dat,net", [(True, False, True), (True, True, False),
                                           (False, False, True), (False, False, False)])
def test_single_hand_binds_in_flight_without_native_pins(graph, dat, net, network):
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("FISHNET" if net else "STOCKING", frames=11, grip_start=4,
                          grip_close=6, grip_release=0, grip=True, tearing=False,
                          substeps=3, iterations=5, graph=graph, gravity=0., self_collision=dat)
    mesh = grip_sample(cfg, 12, 16)
    mesh.grip[:, 0] = 0
    mesh.pin[:] = False
    mesh.pins = mesh.rest[None, mesh.pin]
    # Translate the controller well before the grab, then drive a pure
    # 12 mm stroke. Do not rotate/scale about the displaced origin.
    mesh.hands[:, 1] = np.eye(3, 4, dtype=np.float32)
    mesh.hands[:4, 1, 0, 3] = np.linspace(0., .12, 4)
    mesh.hands[4:, 1, 0, 3] = np.linspace(.12, .132, 7)
    sim = Simulation(mesh, cfg, network)
    right = mesh.grip[:, 1].argmax()
    for i in range(1, cfg.frames):
        x = sim.frame(i)
        if i < cfg.grip_start:
            # A curved unpinned patch can relax even in zero gravity.
            anchor = x[right].copy()
            assert sim.grasp.local is None
        elif i == cfg.grip_start:
            np.testing.assert_allclose(sim.grasp.packet[-1, 0], anchor, atol=1e-6)
        assert np.isfinite(x).all()
    assert sim.grasp.active and sim.grasp.local is not None
    assert .007 < x[right, 0] - anchor[0] < .017


@pytest.mark.parametrize("friction", [0., .06])
def test_frictionless_or_slipping_grips_do_not_carry_the_cloth_away(friction, network):
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("STOCKING", grip=True, grip_friction=friction, gravity=0.,
                          damping=3., frames=27)
    mesh = grip_sample(cfg)
    # Remove the swatch's authored 2 mm ripple. A flat zero-gravity sheet
    # has no stored bending load to release while the hands pass over it.
    mesh.rest[:, 2] = 0.
    mesh.pins = mesh.rest[None, mesh.pin]
    sim = Simulation(mesh, cfg, network)
    for i in range(1, cfg.frames):
        x = sim.frame(i)
    if friction == 0:
        assert sim.grasp is None and not sim.changes
        from dataclasses import replace
        control = Simulation(mesh, replace(cfg, grip=False), network)
        for i in range(1, cfg.frames):
            baseline = control.frame(i)
        pads = mesh.grip.any(axis=1)
        np.testing.assert_allclose(x[pads, 0], baseline[pads, 0], atol=5e-4)
        assert np.abs(x[pads, 0] - mesh.rest[pads, 0]).max() < .002
    else:
        assert sim.grasp.lost.mean() >= .5
        assert sim.grasp.slide.mean() > .005


@pytest.mark.parametrize("level", (1, 2))
def test_stitch_support_and_resident_constraints(level, network):
    from nedo_cloth.runtime.engine import Simulation
    cfg = Settings.preset("STOCKING", stitch=True, stitch_detail=level, radius=.0003,
                          grip=True, gravity=1.5, damping=4., tear_ratio=1.49, stitch_bend=.22,
                          frames=23, substeps=4, iterations=6, checks=1)
    mesh = grip_sample(cfg, 36, 48)
    mesh.pin |= mesh.rest[:, 1] < -.198
    mesh.pins = mesh.rest[None, mesh.pin]
    sim = Simulation(mesh, cfg, network)
    top = sim.topology
    assert not len(top.faces) and sim.buffers is not None
    initial = top.mass().sum()
    for i in range(1, cfg.frames):
        x = sim.frame(i)
        np.testing.assert_allclose(x[top.pin], mesh.pins[0], atol=1.e-6)
        assert np.abs(x).max() < .4
        if i <= 10:
            assert not top.broken.any()
    assert sim.rebuilds == 1 and top.broken.any()
    assert top.report()["released"] >= int(top.broken.sum())
    assert np.isclose(top.mass().sum(), initial, rtol=1.e-6)
    energy = sim.solver.energy
    a, rest, k = top.yarns()
    np.testing.assert_array_equal(energy.pairs[:len(a)].cpu(), a)
    np.testing.assert_allclose(energy.slack[:len(rest)].cpu(), rest)
    np.testing.assert_allclose(energy.k[:len(k)].cpu(), k)
    ids = energy.incidence.cpu().numpy()
    _, columns = np.nonzero(ids >= 0)
    assert len(columns) == a.size
    assert (a[ids[ids >= 0]] == columns[:, None]).any(axis=1).all()
