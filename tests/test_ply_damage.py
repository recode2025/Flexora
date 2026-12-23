"""Staggered fracture, load transfer, and physical PC2 tip identities."""
from dataclasses import replace
import os
from pathlib import Path

import numpy as np
import pytest

from nedo_cloth.runtime.cache import FrameSpool
from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample


def test_independent_fracture_requires_physical_plies():
    cfg = Settings.preset("FISHNET", microfibers=True, fiber_breaks=True, fiber_collision=True)
    for overrides in [dict(fiber_collision=False), dict(tearing=False), dict(fiber_variation=-.01),
                      dict(fiber_variation=1.)]:
        with pytest.raises(ValueError):
            replace(cfg, **overrides)


gpu = pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Requires CUDA")


def test_independent_tip_measurements_detect_future_or_duplicate_breaks():
    from scripts.check_spatial import trace_plies
    # Lane 2 goes first and slot order follows the event stream.
    points = np.zeros((3, 6, 3), np.float32)
    points[1, 3, 0] = .4
    points[2, 3:, 0] = [1., .8, .9]
    events = np.array([[10, 2, 9, 2], [11, 1, 9, 0], [11, 1, 9, 1]], np.int32)
    parents = np.array([2, 0, 1], np.int32)
    result = trace_plies(points, events, parents, 3, 3, 9, .01)
    assert result["bond"] == 9
    assert result["frames"] == [9, 10, 11]
    assert result["break_frames"] == [11, 11, 10]
    assert result["gaps_mm"] == [[0., 0., 0.], [0., 0., 4.], [8., 9., 10.]]
    with pytest.raises(ValueError, match="Invalid ply"):
        trace_plies(points, events[[0, 1, 1]], parents[[0, 1, 1]], 3, 3, 9, .01)
    points[0, 3, 2] = .1
    with pytest.raises(ValueError, match="before"):
        trace_plies(points, events, parents, 3, 3, 9, .01)


@pytest.fixture(scope="module")
def network():
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    from nedo_cloth.runtime.engine import load_network
    return load_network(Path(__file__).resolve().parents[1])


@gpu
@pytest.mark.parametrize("stitch", [True, False])
def test_staggered_release_and_cache(tmp_path, network, stitch):
    import torch
    from nedo_cloth.runtime.engine import Simulation

    cfg = Settings.preset("STOCKING" if stitch else "FISHNET", stitch=stitch, microfibers=True,
                          fiber_collision=True, fiber_breaks=True, fiber_geometry=True, fiber_count=4,
                          frames=4, gravity=0., substeps=2, iterations=3, fiber_variation=0.)
    sim = Simulation(surface_sample(cfg, 8, 10), cfg, network)
    f, top, bundle = sim.spatial, sim.topology, sim.fibers
    spool = FrameSpool(tmp_path, bundle, f)
    p = sim.state.positions
    e, other = map(int, np.flatnonzero(~top.blocked)[[0, -1]])
    mid = int(f.spans[e].sum())
    a = int(f.links[mid, 0])
    old_k = float(bundle.energy.k[e])
    old_mass = float(f.mass[:f.rings].sum())
    original = f.endpoints[mid*f.n:(mid+1)*f.n].clone()
    born = len(top.rest)
    try:
        spool.append(p[:born].cpu().numpy())
        # Bow one single ply at the material midpoint. Neither the other
        # lanes nor either endpoint of the yarn have changed.
        f.x[a*f.n+2, 2] += 3*float(top.pitch[e])
        v = f.velocity[a*f.n+2].fill_(.017)
        cuts, changed, spent = sim.damage.advance(None, .01, 2, 2, 1)
        assert (cuts, changed, spent) == (0, False, 1)
        assert f.masks == {e: 4} and len(top.rest) == born
        assert int(bundle.frayed[e]) == 4
        assert float(bundle.energy.k[e]) == pytest.approx(.75*old_k)
        assert not top.broken.any()
        if stitch:
            assert top.live.all()
        b = f.rows[e]
        assert torch.equal(v, f.velocity[b*f.n+2])
        assert int(f.endpoints[mid*f.n+2, 0]) == b*f.n+2
        for lane in (0, 1, 3):
            assert torch.equal(f.endpoints[mid*f.n+lane], original[lane])
        assert float(f.mass[:f.rings].sum()) == pytest.approx(old_mass)
        f.x[b*f.n+2, 0] += .001
        escaped = f.x[b*f.n+2].clone()
        spool.append(p[:born].cpu().numpy())
        # A second ring begins before the remaining three lanes of the
        # original fail. Its unused slots must never enter the PC2 cache.
        bundle.lane_strain[1, other] = 5.
        assert sim.damage.advance(None, .01, 1, 3, 1) == (0, False, 1)
        spool.append(p[:born].cpu().numpy())
        bundle.lane_strain[:, e] = 5.
        assert sim.damage.advance(None, .01, 1, 4, 1) == (1, True, 1)
        sim._transfer(top.births)
        assert f.completed == 1 and f.failures == 5
        assert f.report()['staggered_bundles'] == f.report()['partially_torn'] == 1
        assert top.broken[e] and not top.broken[other]
        assert torch.equal(escaped, f.x[b*f.n+2])
        assert float(f.mass[:f.rings].sum()) == pytest.approx(old_mass)
        assert all(int(f.adjacent[a*f.n+j, 1]) == -1 for j in range(4))
        assert all(int(f.adjacent[b*f.n+j, 0]) == -1 for j in range(4))
        if stitch:
            assert top.cut_loop[top.cells[e]]
        f.finish()
        spool.append(sim.state.positions[:len(top.rest)].cpu().numpy())
        spool.publish(top, 1.)
    finally:
        spool.close()
    with np.load(tmp_path/"topology.npz") as data:
        first, second = np.split(data["fiber_tips"], 2)
        assert data["fiber_births"][:, 0].tolist() == [2, 3, 4, 4, 4]
        assert data["fiber_births"][:, 3].tolist() == [2, 1, 0, 1, 3]
        size = f.base*f.n+5
        assert len(data["fiber_vertices"]) == size == f.report()["particles"]
        assert np.unique(data["fiber_edges"]).size == size
    cache = np.fromfile(tmp_path/"fibers.pc2", offset=32, dtype="<f4").reshape(4, size, 3)
    for i, n in enumerate((0, 1, 2)):
        np.testing.assert_array_equal(cache[i, first[n:]], cache[i, second[n:]])
    assert cache[1, second[0], 0] != cache[1, first[0], 0]
