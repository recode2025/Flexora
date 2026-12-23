"""Regression cases for material topology, arbitrary 3-D contacts and split PC2 history."""
from dataclasses import replace
import gc
import os
from pathlib import Path

import numpy as np
import pytest

from nedo_cloth.runtime.cache import FrameSpool, pc2_header, to_blender
from nedo_cloth.runtime.settings import Settings
from nedo_cloth.runtime.yarn_paths import trace_paths
from tests.fixtures import surface_sample

gpu = pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")


def test_spatial_is_independent_of_display():
    old = Settings.preset("FISHNET", microfibers=True, fiber_geometry=True)
    assert not old.fiber_collision
    assert replace(old, fiber_geometry=False, fiber_collision=True).fiber_collision
    with pytest.raises(ValueError, match="微纤维"):
        Settings.preset("FISHNET", fiber_collision=True)
    for bad in (0, 17, 2.5, False):
        with pytest.raises(ValueError, match="fiber_iterations"):
            replace(old, fiber_iterations=bad)


def test_net_paths_cover_disconnected_loops_and_crossings():
    xyz = np.array([[0, 0, 0], [-1, 0, 0], [0, 1, 0], [1, 0, 0], [0, -1, 0],
                    [2, 2, 1], [4, 2, 1], [4, 4, 1], [2, 4, 1]], np.float32)
    edges = np.array([[1, 0], [2, 0], [3, 0], [0, 4], [6, 5], [6, 7], [7, 8], [5, 8]], np.int32)
    original = edges.copy()
    oriented, rings = trace_paths(xyz, edges)
    np.testing.assert_array_equal(edges, original)
    np.testing.assert_array_equal(np.sort(oriented, 1), np.sort(edges, 1))
    joints = rings[oriented == 0]
    assert joints[0] == joints[2] and joints[1] == joints[3] and joints[0] != joints[1]
    assert sorted(rings[4:, 0]) == sorted(rings[4:, 1])
    for column in rings.T:
        assert len(np.unique(column)) == len(edges)


@pytest.fixture(scope="module")
def network():
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    from nedo_cloth.runtime.engine import load_network
    return load_network(Path(__file__).resolve().parents[1])


@pytest.fixture
def contacts():
    import torch
    import warp as wp
    from nedo_cloth.runtime.filament_contact import FilamentContacts
    wp.init()

    def build(x, links, *, n=1, inv=None, owner=None, friction=0., graph=False, radius=.0005):
        x = torch.as_tensor(x, dtype=torch.float32, device="cuda").reshape(-1, 3).contiguous()
        links = torch.as_tensor(links, dtype=torch.int32, device="cuda")
        weight = torch.as_tensor(inv if inv is not None else np.ones(len(x)//n),
                                 dtype=torch.float32, device="cuda")
        owners = torch.as_tensor(owner if owner is not None else np.arange(len(links)),
                                 dtype=torch.int32, device="cuda")
        solver = FilamentContacts(x, links, owners, weight, n, radius, friction, graph=graph)
        return solver, x

    return build


@gpu
@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize("graph", [True, False])
def test_through_moving_interiors_and_momentum(contacts, fixed, graph):
    # Neither endpoint comes near the other edge. Opposite motion sweeps
    # through 40 diameters and ends fully separated on the wrong side.
    solver, old = contacts([[-.01, 0, .02], [.01, 0, .02], [0, -.01, 0], [0, .01, 0]],
                           [[0, 1], [2, 3]], inv=[1, 1, 0, 0] if fixed else [1, 1, .5, .5], graph=graph)
    x = old.clone()
    x[:2, 2] = -.012
    x[2:, 2] = .008
    predicted = x.clone()
    solver.solve(x, old, 4, 3)
    assert solver.report()["swept"] == solver.report()["cross_segment"] == 1
    assert float(x[:2, 2].min() - x[2:, 2].max()) >= .001
    if fixed:
        assert (x[2:] == predicted[2:]).all()
    else:
        delta = x-predicted
        assert (delta[:2].sum(0) + 2*delta[2:].sum(0)).norm() < 1.e-6
    # The second replay uses the same pointers but new spatial bounds.
    x.copy_(old)
    x[:, 2] += 1.
    predicted.copy_(x)
    solver.solve(x, old, 4, 3)
    assert (predicted == x).all() and solver.report()["contacts"] == 1


@gpu
@pytest.mark.parametrize("graph", [False, True])
def test_local_clearance_extends_once_then_stops(contacts, graph):
    q, old = contacts([[-.01, 0, .0003], [.01, 0, .0003], [0, -.01, 0], [0, .01, 0]],
                      [[0, 1], [2, 3]], graph=graph)
    q.clearance_reserve = 8
    x = old.clone()
    q.solve(x, x, len(x), 1, sweep=False, collect=False)
    record = q.report()
    assert record["clearance_extensions"] == 1
    assert record["clearance_budget_hits"] == 0
    assert 1 < record["clearance_sweeps"] < 9
    assert float(x[:2, 2].min()-x[2:, 2].max()) >= .001
    q.solve(x, x, len(x), 1, sweep=False, collect=False)
    assert q.report()["clearance_extensions"] == 1
    assert q.report()["clearance_sweeps"] == record["clearance_sweeps"]+1


@gpu
@pytest.mark.parametrize("graph", [True, False])
def test_deferred_queue_overflow_retries_without_dropping_contacts(contacts, graph):
    # Two disjoint high-speed crossings. Deliberately leave only one
    # deferred slot and check that neither the hit nor the retry is lost.
    pair = np.array([[-.01, 0, .02], [.01, 0, .02], [0, -.01, 0], [0, .01, 0]])
    q, old = contacts(np.vstack((pair, pair+[.1, 0., 0.])), np.arange(8).reshape(-1, 2), graph=graph)
    q.delayed = q.delayed[:1]
    x = old.clone()
    x.view(2, 4, 3)[:, :2, 2] = -.012
    q.solve(x, old, 8, 1)
    assert q.report()["swept"] == q.report()["contacts"] == 2
    assert not q.pushes.any()
    assert (x.view(2, 4, 3)[:, :2, 2].amin(1) - x.view(2, 4, 3)[:, 2:, 2].amax(1) >= .001).all()
    if graph:
        assert q.report()["streamed_passes"] == 1
        q.dirty.zero_()
        x.copy_(old)
        x.view(2, 4, 3)[:, :2, 2] = -.012
        q.solve(x, old, 8, 1, reuse=True)
        assert q.report()["contacts"] == 4


@gpu
def test_nonadjacent_lanes_can_hit_inside_one_bundle(contacts):
    # Rings are row-major. Only lanes 0 and 2 (opposite sides of a
    # four-ply yarn) touch. Two other strands must stay exactly still.
    a = [[-.02, 0, .0003], [0, 0, -.02], [0, -.02, 0], [0, 0, .02]]
    b = [[.02, 0, .0003], [.02, 0, -.02], [0, .02, 0], [.02, 0, .02]]
    solver, old = contacts(a+b, [[0, 1]], n=4)
    x = old.clone()
    solver.solve(x, old, len(x), 3)
    assert solver.report()["same_segment"] == 1
    assert solver.report()["cross_segment"] == 0
    assert float(x[0, 2]-x[2, 2]) >= .001
    assert (x[1::2] == old[1::2]).all()


@gpu
def test_only_shared_particle_is_excluded(contacts):
    # A folded strand doubles back onto a non-neighbour of the same owner.
    x = [[-.01, 0, 0], [.01, 0, 0], [0, -.01, .00025], [0, .01, .00025]]
    solver, old = contacts(x, [[0, 1], [1, 2], [2, 3]], owner=[0, 0, 0])
    new = old.clone()
    solver.solve(new, old, 4, 3)
    assert solver.report()["contacts"] == solver.report()["pairs_tested"] == 1
    assert float(new[2, 2] - new[0, 2]) >= .001


@gpu
@pytest.mark.parametrize("graph", [False, True])
def test_oblique_near_miss_does_not_snag(contacts, graph):
    # A common oblique plane separates these skew edges over the
    # entire trajectory, even though their swept boxes overlap.
    n = np.array([1., 2., 3.])/np.sqrt(14.)
    u = np.array([-2., 1., 0.])/np.sqrt(5.)
    v = np.cross(n, u)
    a = .00109*n-.023*u
    old_points = np.array([a-.007*u, a+.007*u, -.006*v, .006*v])
    solver, old = contacts(old_points, [[0, 1], [2, 3]], graph=graph, friction=1.)
    free = old_points.copy()
    free[:2] += .046*u + np.array([-.004*v, .004*v])
    x = old.new_tensor(free)
    expected = x.clone()
    solver.solve(x, old, len(x), 3)
    assert solver.report()["pairs_tested"] == 1
    assert solver.report()["contacts"] == 0
    assert (x == expected).all()


@gpu
def test_dynamic_friction_and_sticking(contacts):
    import torch
    deltas = []
    for mu in (0., .2, 1.):
        solver, old = contacts([[-.01, 0, .0012], [.01, 0, .0012], [0, -.01, 0], [0, .01, 0]],
                               [[0, 1], [2, 3]], inv=[1, 1, 0, 0], friction=mu)
        x = old.clone()
        x[:2] += torch.tensor([0., .0004, -.001], device=x.device)
        solver.solve(x, old, 4, 2)
        deltas.append(float(x[:2, 1].mean()))
    assert deltas[0] == pytest.approx(.0004, abs=1.e-8)
    assert 0. < deltas[1] < deltas[0]
    assert abs(deltas[2]) < 2.e-7


@gpu
@pytest.mark.parametrize("plies", range(2, 9))
def test_all_pairs_match_ungrouped_reference(contacts, plies):
    """Check every unordered material pair independent of BVH grouping."""
    from scripts.check_spatial import _separation

    # Three tangled, disconnected chains plus a remote one. Each link
    # includes strands that can collide both within it and with any other
    # link. Only a shared material endpoint invalidates a comparison.
    rng = np.random.default_rng(134+plies)
    rings = np.arange(24).reshape(4, 6)
    links = np.stack((rings[:, :-1], rings[:, 1:]), axis=-1).reshape(-1, 2)
    owners = np.repeat(np.arange(4), 5)
    pts = rng.uniform(-.003, .003, (len(rings.ravel()), plies, 3)).astype(np.float32)
    pts[-6:, :, 0] += .08
    xyz = pts.reshape(-1, 3)
    expanded = (links[:, None]*plies+np.arange(plies)[None, :, None]).reshape(-1, 2)
    i, j = np.triu_indices(len(expanded), 1)
    shared = (expanded[i, :, None] == expanded[j, None, :]).any((1, 2))
    ends = np.column_stack((expanded[i], expanded[j]))
    radius = .0003
    distance = _separation(xyz[ends].astype(float))
    allowed = ~shared & (distance < 2.16*radius)
    local = owners[i//plies] == owners[j//plies]
    expected = [np.count_nonzero(allowed & m) for m in (local, ~local)]
    assert min(expected) > 0
    solver, old = contacts(xyz, links, n=plies, owner=owners, graph=True, radius=radius)
    x = old.clone()
    solver.solve(x, old, len(x), 1)
    report = solver.report()
    assert [report["same_segment"], report["cross_segment"]] == expected
    assert report["contacts"] <= report["pairs_tested"] < len(i)
    assert report["swept"] == 0
    solver.solve(x, x, len(x), 3, sweep=False, collect=False)
    assert x.isfinite().all()
    assert not solver.pushes.any()
    assert int(solver.dirty.max()) <= 1


@gpu
@pytest.mark.parametrize("count", [10, 48])
def test_dense_all_pairs_no_truncation_or_stale_overflow(contacts, count):
    # All coincident, parallel rods. Start with far fewer queue slots than
    # contacts. Earlier fixed-neighbour implementations omit distant IDs.
    points = [[-.01, 0., 0.], [.01, 0., 0.]] * count
    solver, old = contacts(points, np.arange(2*count).reshape(-1, 2), graph=True)
    x = old.clone()
    solver.solve(x, old, len(x), 1)
    assert solver.report()["cross_segment"] == count*(count-1)//2
    assert (x != old).any() and x.isfinite().all()
    assert not solver.pushes.any()
    assert bool(solver.report()["streamed_passes"]) == (count == 48)


@gpu
@pytest.mark.parametrize("stitch, graph", [(True, True), (False, True), (False, False)])
def test_spatial_split_cache_and_momentum(tmp_path, network, stitch, graph):
    import torch
    from nedo_cloth.runtime.engine import Simulation
    from nedo_cloth.runtime.fracture import interpolate_new

    cfg = Settings.preset("STOCKING" if stitch else "FISHNET", stitch=stitch, microfibers=True,
                          fiber_collision=True, fiber_geometry=True, fiber_twist=32.,
                          frames=4, substeps=2, iterations=4, graph=graph, limit=10,
                          tear_ratio=100., gravity=0., unit=.01)
    sim = Simulation(surface_sample(cfg, 8, 10), cfg, network)
    top, f = sim.topology, sim.spatial
    spool = FrameSpool(tmp_path, sim.fibers, f)
    try:
        assert f.particles == f.base*cfg.fiber_count
        assert f.mass[:f.rings].sum().item() == pytest.approx(top.mass().sum(), rel=2.e-6)
        spool.append(sim.state.positions[:len(top.rest)].cpu().numpy())
        x = sim.frame(1).copy()
        spool.append(x)
        ids = np.flatnonzero((sim.fibers.neighbors >= 0).all(1))[:6]
        assert len(ids) == 6
        before = f.x[:f.particles].clone()
        speeds = f.velocity[:f.particles].clone()
        total_mass = f.mass[:f.rings].sum()
        top._snap(ids)
        sim._transfer(top.births)
        assert f.cuts == len(ids) and f.rings == f.base + len(ids)
        torch.testing.assert_close(total_mass, f.mass[:f.rings].sum(), atol=1.e-9, rtol=1.e-6)
        torch.testing.assert_close(before, f.x[:len(before)], rtol=0, atol=0)
        source = f.copies[:len(ids)].long()
        for data, prev in ((f.velocity, speeds), (f.x, before)):
            twin = data[len(before):f.particles].reshape(-1, f.n, 3)
            torch.testing.assert_close(prev.view(-1, f.n, 3)[source], twin, rtol=0, atol=0)
        a, b = f.links.long().T
        assert (f.neighbor[a, 1] == b).all() and (f.neighbor[b, 0] == a).all()
        assert (f.source[a, 1] == f.owner).all() and (f.source[b, 0] == f.owner).all()
        assert (f.owner.max() == len(top.edges)-1).item()
        spool.append(interpolate_new(x, top.births))
        spool.append(sim.frame(2))
        spool.publish(top, cfg.unit)
    finally:
        spool.close()
    with np.load(tmp_path / "topology.npz") as data:
        edges = data["fiber_edges"]
        assert edges.min() == 0 and edges.max() == f.particles - 1
        assert edges.shape == (len(f.links)*f.n, 2)
        assert data["fiber_radius"] == pytest.approx(f.radius/cfg.unit)
        np.testing.assert_array_equal(data["fiber_owners"], f.owner.cpu().numpy())
        original = data["fiber_vertices"]
        left, right = np.split(data["fiber_tips"], 2)
    with (tmp_path / "fibers.pc2").open("rb") as handle:
        assert handle.read(32) == pc2_header(f.particles, 4)
        frames = np.fromfile(handle, dtype="<f4").reshape(4, -1, 3)
    assert np.isfinite(frames).all()
    np.testing.assert_array_equal(frames[0], original)
    np.testing.assert_array_equal(frames[1, :len(before)], to_blender(before.cpu().numpy(), cfg.unit))
    np.testing.assert_array_equal(frames[:3, left], frames[:3, right])
    np.testing.assert_array_equal(frames[-1], to_blender(f.x[:f.particles].cpu().numpy(), cfg.unit))
    assert (np.linalg.norm(frames[-1, left]-frames[-1, right], axis=1) > 0.).all()
    assert not list(tmp_path.glob("*.part"))
    del sim, f
    gc.collect()


@gpu
@pytest.mark.parametrize("graph, dat", [(True, False), (False, True)])
def test_no_geometry_no_tears_still_solves(tmp_path, network, graph, dat):
    from nedo_cloth.runtime.engine import run
    cfg = Settings.preset("FISHNET", frames=4, substeps=2, iterations=4, graph=graph,
                          microfibers=True, fiber_count=8, fiber_collision=True, fiber_twist=42.,
                          self_collision=dat, tearing=False, fiber_geometry=False)
    result = run(surface_sample(cfg, 6, 8), cfg, network, tmp_path, lambda *_: None)
    c = result["fiber_collision"]
    assert c["particles"] > 8*result["initial_vertices"]
    assert c["pairs_tested"] >= c["contacts"] > 0
    assert c["same_segment"] and c["cross_segment"]
    assert not (tmp_path / "fibers.pc2").exists() and result["cuts"] == 0
    assert (tmp_path / "cloth.pc2").is_file()
    with np.load(tmp_path / "topology.npz") as data:
        assert "fiber_edges" not in data


@gpu
def test_tensile_measurement_includes_actual_fiber_deflection(network):
    from nedo_cloth.runtime.engine import Simulation

    cfg = Settings.preset("FISHNET", microfibers=True, fiber_collision=True, frames=3, graph=False)
    sim = Simulation(surface_sample(cfg, 8, 10), cfg, network)
    f = sim.spatial
    sim.fibers.strain.zero_()
    f.measure()
    assert sim.fibers.strain.max() < 1.e-5
    # Pull just one interior ply off its guide. No NeDO node has moved.
    section = f.spans[0, 0].long()
    interior = f.links[section, 1].item()
    f.x[interior*f.n, 2] += float(sim.topology.pitch[0])
    f.measure()
    assert sim.fibers.strain[0].item() > .1
    assert sim.fibers.strain[1:].max() < 1.e-5


@gpu
@pytest.mark.parametrize("kind", ["normal", "translating", "oblique", "rotating", "turning", "near_contact"])
def test_swept_contact_against_independent_cubic_roots(kind):
    from scripts.check_spatial import sweep
    result = sweep(kind, cases=256)
    assert result["uncorrected"] == result["detected"] == 256
    assert result["remaining"] == result["overlapping_endpoints"] == 0
