"""Reduced friction and native close-up playback. GPU tests use the real checkpoint."""
from dataclasses import replace
import gc
import os
from pathlib import Path

import numpy as np
import pytest

from nedo_cloth.runtime.cache import pc2_header
from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample

gpu = pytest.mark.skipif(os.getenv("NEDO_TEST_GPU") != "1", reason="Set NEDO_TEST_GPU=1 to use CUDA")


@pytest.mark.parametrize("bad", [dict(fiber_count=1), dict(fiber_count=9), dict(fiber_count=True),
                                 dict(fiber_friction=-.01), dict(fiber_friction=2.1),
                                 dict(fiber_twist=501), dict(fiber_twist=float("nan"))])
def test_microfiber_settings(bad):
    with pytest.raises(ValueError):
        Settings.preset("FISHNET", microfibers=True, **bad)


def test_old_jobs_are_single_strands():
    assert not Settings.preset("FISHNET").microfibers
    with pytest.raises(ValueError, match="逐针"):
        Settings.preset("STOCKING", microfibers=True)
    assert Settings.preset("STOCKING", stitch=True, microfibers=True).yarn


@pytest.fixture(scope="module")
def network():
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    from nedo_cloth.runtime.engine import load_network
    return load_network(Path(__file__).resolve().parents[1])


@pytest.fixture(autouse=True)
def release():
    yield
    gc.collect()


@gpu
@pytest.mark.parametrize("n", [2, 3, 4, 8])
def test_stick_slip_balance_and_return_mapping(network, n):
    import torch
    from nedo_cloth.runtime.engine import Simulation

    cfg = Settings.preset("FISHNET", microfibers=True, fiber_count=n, frames=3, gravity=0.,
                          knot_shear=.3, tearing=True, graph=False)
    sim = Simulation(surface_sample(cfg, 8, 10), cfg, network)
    f, top = sim.fibers, sim.topology
    x = sim.state.positions.clone()
    ties = f.energy.k[f.count:].clone()
    # A rigid 90 degree rotation cannot load a slider.
    y = torch.stack((x[:, 1], -x[:, 0], x[:, 2]), dim=1)
    f.advance(y)
    assert f.slip.abs().max() < 1.e-9
    assert f.report()["friction_work_j"] == 0.
    # Move only one adjacent leg. The selected segment keeps its length.
    candidates = np.flatnonzero(f.neighbors[:, 0] >= 0)
    a, b = top.edges[candidates].T
    c = top.edges[f.neighbors[candidates, 0]].sum(1) - a
    straight = np.linalg.norm(top.rest[c] + top.rest[b] - 2 * top.rest[a], axis=1).argmin()
    i, c = candidates[straight], c[straight]
    y = x.clone()
    y[c, 2] += .008
    # Coulomb sticking at sufficiently small changes.
    tiny = torch.lerp(x, y, .0001)
    f.advance(tiny)
    assert float(f.slip[:, i].abs().max()) < 1.e-9
    f.advance(y)
    slide = f.slip[:, i].clone()
    before = f.report()
    assert before["friction_work_j"] > 0 and before["sliding_segments"] > 0
    assert slide.abs().max() > 1.e-9
    assert f.slip.sum(dim=0).abs().max() < 1.e-9
    peak, stiffness = f.strain[i].item(), f.energy.k[i].item()
    assert peak > 0.
    # Repeated samples under the same load cannot keep sliding or dissipating.
    f.advance(y)
    torch.testing.assert_close(f.slip[:, i], slide, atol=1.e-9, rtol=1.e-4)
    # After unloading, dry friction supports a residual shear.
    f.advance(x)
    assert f.slip[:, i].abs().max() > 1.e-10
    assert f.report()["friction_work_j"] >= before["friction_work_j"]
    torch.testing.assert_close(f.energy.k[f.count:], ties)
    f.slip.zero_()
    f.stats.zero_()
    top.cfg = replace(cfg, fiber_friction=0.)
    f.advance(y)
    assert f.slip[:, i].norm() > slide.norm()
    assert f.report()["friction_work_j"] == 0
    assert f.strain[i] < peak and f.energy.k[i] < stiffness
    f.advance(x)
    assert f.slip.abs().max() < 1.e-9


@gpu
@pytest.mark.parametrize("stitch,graph", [(False, True), (True, False), (True, True)])
def test_slip_history_and_closeup_survive_a_simultaneous_cut(network, tmp_path, stitch, graph):
    from nedo_cloth.runtime.engine import Simulation
    from nedo_cloth.runtime.cache import FrameSpool
    from nedo_cloth.runtime.fracture import interpolate_new

    cfg = Settings.preset("STOCKING" if stitch else "FISHNET", stitch=stitch,
                          microfibers=True, fiber_geometry=True, fiber_twist=120.,
                          frames=4, substeps=2, iterations=4, graph=graph,
                          tear_ratio=20., gravity=0., unit=.01)
    sim = Simulation(surface_sample(cfg, 8, 10), cfg, network)
    top, f = sim.topology, sim.fibers
    spool = FrameSpool(tmp_path, f)
    try:
        old = sim.state.positions[:len(top.rest)].cpu().numpy().copy()
        spool.append(old)
        x = sim.frame(1).copy()
        spool.append(x)
        ids = np.flatnonzero((f.neighbors >= 0).all(1))[:6]
        # Force a cluster of adjacent fractures through a captured graph.
        assert len(ids) == 6
        f.slip[0, ids] = 1.e-5
        f.slip[1, ids] = -1.e-5
        prior = f.slip[:, ids].cpu().numpy()
        before = f.energy.k[:len(top.edges)].cpu().numpy().copy()
        top._snap(ids)
        sim._transfer(top.births)
        p, q = np.asarray(top.twins).T
        after = f.slip.cpu().numpy()
        np.testing.assert_allclose(after[:, p] + after[:, q], prior, atol=1.e-10)
        keep = np.flatnonzero(~top.broken)
        np.testing.assert_allclose(f.energy.k[keep].cpu(), before[keep], rtol=1.e-6)
        for side in (0, 1):
            other = f.neighbors[:, side]
            rows = np.flatnonzero(other >= 0)
            assert (top.edges[rows, side, None] == top.edges[other[rows]]).any(1).all()
        spool.append(interpolate_new(x, top.births))
        spool.append(sim.frame(2))
        spool.publish(top, cfg.unit)
    finally:
        spool.close()
    with np.load(tmp_path / "topology.npz") as data:
        edges = data["fiber_edges"]
        original = data["fiber_vertices"]
        assert edges.min() == 0 and edges.max() == len(original)-1
        assert 0 < float(data["fiber_radius"]) < cfg.radius / cfg.unit
        tips = data["fiber_tips"].reshape(-1, f.n)
    with (tmp_path / "fibers.pc2").open("rb") as handle:
        assert handle.read(32) == pc2_header(len(original), cfg.frames)
        frames = np.fromfile(handle, "<f4").reshape(cfg.frames, len(original), 3)
    assert np.isfinite(frames).all()
    np.testing.assert_array_equal(frames[0], original)
    # The two fractions of every original segment are coincident only
    # at their newborn tips until the NeDO graph evolves them separately.
    left, right = (tips[::2], tips[1::2]) if stitch else np.split(tips, 2)
    np.testing.assert_allclose(frames[:3, left], frames[:3, right], atol=5.e-6)
    assert np.max(abs(frames[-1, left] - frames[-1, right])) > 1.e-6
    assert not list(tmp_path.glob("*.part"))


@gpu
def test_no_tears_and_no_geometry_still_updates_slip(network, tmp_path):
    from nedo_cloth.runtime.engine import run
    cfg = Settings.preset("FISHNET", microfibers=True, frames=8, substeps=3,
                          iterations=4, tearing=False, checks=2)
    report = run(surface_sample(cfg, 8, 10), cfg, network, tmp_path, lambda *_: None)
    assert report["fibers"]["relative_travel_m"] > 0.
    assert report["cuts"] == 0 and not (tmp_path / "fibers.pc2").exists()
    assert (tmp_path / "cloth.pc2").exists()
