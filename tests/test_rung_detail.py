"""Display-only stocking bundles preserve the solver samples and lifetimes."""
from dataclasses import replace

import numpy as np
import pytest

from nedo_cloth.runtime.cache import FrameSpool, pc2_header
from nedo_cloth.runtime.fracture import Surface
from nedo_cloth.runtime.rung_detail import fan_strands
from nedo_cloth.runtime.settings import Settings
from tests.test_fracture import seam


@pytest.mark.parametrize("segments", [1, 4, 8, 12])
def test_fans_follow_centerline_include_all_contacts_and_anchor_both_ends(segments):
    x = np.linspace(0, .025, segments+1, dtype=np.float32)
    curve = np.column_stack((x, .003*np.sin(x*125), np.zeros_like(x)))
    paths = np.stack([curve, curve[::-1], np.zeros_like(curve)])
    saved = paths.copy()
    np.testing.assert_array_equal(fan_strands(paths, 1, .0002)[:, 0], paths)
    normal = (0., 1., 0.)
    fans = fan_strands(paths, 5, .0002, normal=normal)
    assert fans.dtype == np.float32 and fans.shape == (3, 5, 13, 3)
    np.testing.assert_array_equal(paths, saved)
    for lane in range(5):
        np.testing.assert_array_equal(fans[:, lane, 0], paths[:, 0])
        np.testing.assert_array_equal(fans[:, lane, -1], paths[:, -1])
    assert not fans[2].any()
    knots = np.rint(np.linspace(0, 12, segments+1)).astype(int)
    np.testing.assert_allclose(fans.mean(axis=1)[:, knots], paths, atol=5e-9)
    assert (np.ptp(fans[:2, :, 6, 2], axis=1) > .0005).all()
    # Filtering out a dead rung and moving a path must not change its phase.
    shift = np.array([.003, .005, -.001], np.float32)
    moved = fan_strands(paths[1:]+shift, 5, .0002, normal=normal, ids=[1, 2])
    np.testing.assert_allclose(moved, fans[1:]+shift, atol=5e-9)


def test_zero_length_and_parallel_paths_stay_finite():
    paths = np.array([[[1., 0., 0.], [2., 0., 0.]], [[3., 0., 0.], [3., 0., 0.]]])
    fans = fan_strands(paths, 6, .0001, normal=[1, 0, 0])
    assert np.isfinite(fans).all() and np.ptp(fans, axis=1).max() == 0
    for count in (0, 7):
        with pytest.raises(ValueError):
            fan_strands(paths, count, .001)


def bake(path, cfg, collider):
    path.mkdir()
    mesh = seam(cfg)
    if collider:
        mesh.body_faces = np.array([[0, 1, 2]], np.int32)
        mesh.body = np.array([[[0, 0, -1], [1, 0, -1], [0, 1, -1]]], np.float32)
    top = Surface(mesh, cfg)
    spool = FrameSpool(path)
    try:
        spool.append(top.rest)
        top.advance(top.rest, .01, 1, cfg.start+1, np.array([2.]))
        spool.append(top.rest)
        x = top.rest.copy()
        pairs = np.asarray(top.rungs)
        x[pairs[:, 1], 1] += .01
        top.rung_limit = [.012, .03]
        for i in [2, 3]:
            points = x.copy()
            points[pairs[0, 1], 1] += .01*(i-2)
            routes = None
            if collider:
                a, b = points[pairs].transpose(1, 0, 2)
                t = np.linspace(0, 1, top.rung_segments+1, dtype=np.float32)[1:-1]
                routes = a[:, None]+(b-a)[:, None]*t[:, None]
                routes[:, :, 2] += .001*np.sin(t*np.pi)
            top.advance(points, .01, 0, cfg.start+i, paths=routes)
            spool.append(points, top.routes)
        assert top.rung_death[0] == cfg.start+3 and len(top.live_rungs) == 1
        spool.publish(top, cfg.unit)
    finally:
        spool.close()
    with np.load(path / "topology.npz", allow_pickle=False) as stuff:
        return dict(stuff)


@pytest.mark.parametrize("collider,checks", [(False, 1), (True, 2), (True, 4)])
def test_rung_detail_is_additive_and_keeps_lifetime_on_every_lane(tmp_path, collider, checks):
    cfg = Settings.preset("STOCKING", grain="U", ladders=1., ladder_span=1., frames=4,
                          start=31, unit=.01, checks=checks)
    a, b = tmp_path/"single", tmp_path/"bundle"
    single = bake(a, cfg, collider)
    detail = bake(b, replace(cfg, rung_fibers=3), collider)
    for name in ("cloth.pc2", "rungs.pc2"):
        assert (a/name).read_bytes() == (b/name).read_bytes()
    for key in single:
        np.testing.assert_array_equal(single[key], detail[key])
    assert not (a/"rung_fibers.pc2").exists()
    assert not list(b.glob("*.part"))
    assert int(detail["rung_fiber_count"]) == 3
    assert 0 < detail["rung_fiber_radius"] < cfg.radius / cfg.unit
    edges = detail["rung_fiber_edges"].reshape(2, 3, 12, 2)
    np.testing.assert_array_equal(edges[:, :, 1:, 0], edges[:, :, :-1, 1])
    assert (detail["rung_fiber_born"] == cfg.start+1).all()
    assert (detail["rung_fiber_died"][:36] == cfg.start+3).all()
    assert (detail["rung_fiber_died"][36:] > cfg.start+3).all()
    with (b/"rung_fibers.pc2").open("rb") as f:
        assert f.read(32) == pc2_header(2*3*13, 4)
        pts = np.fromfile(f, "<f4").reshape(4, 2, 3, 13, 3)
    np.testing.assert_array_equal(pts[0].reshape(-1, 3), detail["rung_fiber_vertices"])
    assert np.ptp(pts[2, 0, :, 6], axis=0).max() > 1e-3
    center = np.fromfile(b/"rungs.pc2", "<f4", offset=32).reshape(4, -1, 3)
    mid = single["rung_edges"].reshape(2, -1, 2)
    for s in [0, -1]:
        np.testing.assert_array_equal(
            pts[:, :, :, s], np.repeat(center[:, mid[:, s, s], None], 3, axis=2))
