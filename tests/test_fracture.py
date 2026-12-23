"""Numerical regression tests. Run without Blender, Torch, or a GPU."""
from dataclasses import replace

import numpy as np
import pytest

from nedo_cloth.runtime.cache import FrameSpool, HEADER, to_blender
from nedo_cloth.runtime.fracture import Net, Surface, interpolate_new
from nedo_cloth.runtime.mesh import Mesh
from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample


def seam(cfg, uv=True):
    # One hinge along X, with a triangle on each side.
    rest = np.array([(0, 0, 0), (1, 0, 0), (.3, 1, 0), (.4, -1, 0)], np.float32)
    faces = np.array([[0, 1, 2], [1, 0, 3]], np.int32)
    pin = np.zeros(4, bool)
    blank = np.empty((1, 0, 3), np.float32)
    mesh = Mesh(rest, faces, np.empty((0, 2), np.int32), pin, np.zeros(4, np.float32),
                rest[faces, :2] * int(uv), np.array([1., 0., 0.], np.float32),
                blank, np.empty((0, 3), np.int32), blank.copy())
    mesh.prepare(cfg)
    return mesh


def edge_set(faces):
    cells = np.stack((faces, np.roll(faces, -1, axis=1)), axis=-1).reshape(-1, 2)
    rows, count = np.unique(np.sort(cells, axis=1), axis=0, return_counts=True)
    return rows, count


def test_mode_i_and_mode_ii_strain_ignore_fold_and_rigid_motion():
    cfg = Settings()
    s = Surface(seam(cfg), cfg)
    rest = s.rest
    rot = np.array(((0, -1, 0), (1, 0, 0), (0, 0, 1)))
    assert s.strain(rest @ rot + [7, 4, -2])[0] < 1e-6
    x = rest.copy()
    x[3, 1:] = (0, 1)
    assert s.strain(x)[0] < 1e-6
    x[:, 0] *= 2
    assert s.strain(x)[0] < 1e-6
    x = rest.copy()
    x[:, 1] *= 1.35
    assert s.strain(x)[0] == pytest.approx(.35, abs=1e-6)
    x[:, 1] *= .5
    assert s.strain(x)[0] < 1e-6
    x[2:, 0] += .3
    assert s.strain(x)[0] == pytest.approx(.3 * np.sqrt(.10), abs=1e-6)


def test_active_uv_and_axis_fallback_steer_knit_runs():
    cfg = Settings.preset("STOCKING", anisotropy=1., scatter=0, grain="U")
    s = Surface(seam(cfg), cfg)
    cross = Surface(seam(cfg), replace(cfg, grain="V"))
    fallback = Surface(seam(cfg, False), replace(cfg, grain="V"))
    assert s.alignment[0] == fallback.alignment[0] == 1
    assert cross.alignment[0] == 0
    assert cross.threshold[0] == pytest.approx(3.4 * s.threshold[0])
    x = s.rest.copy()
    x[:, 1] *= 1.75
    assert s.advance(x, .01, 1, 3) == (1, True)
    assert cross.advance(x, .01, 1, 3) == (0, False)


def test_fatigue_integrates_time_respects_budget_and_does_not_heal():
    cfg = Settings(fatigue=.25, scatter=0, anisotropy=0)
    a, b = [Surface(seam(cfg), cfg) for _ in range(2)]
    for s, n in ((a, 30), (b, 120)):
        for _ in range(n):
            s.choose(.86 * s.threshold, .95 / n, 0)
        assert s.fatigue[0] == pytest.approx(.95, abs=1e-5)
        assert not len(s.choose(.60 * s.threshold, 90, 1))
        assert s.fatigue[0] == pytest.approx(.95, abs=1e-5)
        assert not len(s.choose(.86 * s.threshold, .1, 0))
        assert list(s.choose(.86 * s.threshold, 0, 1)) == [0]
    assert a.fatigue[0] == pytest.approx(b.fatigue[0], abs=1e-5)


def test_pinned_protection_seed_and_stable_selection():
    cfg = Settings(fatigue=0)
    mesh = surface_sample(cfg, 10, 12)
    s = Surface(mesh, cfg)
    compare = Surface(mesh, cfg)
    different = Surface(mesh, replace(cfg, seed=41))
    np.testing.assert_array_equal(s.threshold, compare.threshold)
    assert np.any(s.threshold != different.threshold)
    assert s.blocked.any() and not s.blocked.all()
    touching = mesh.pin[s.faces.ravel()[s.corners]].any(axis=(1, 2))
    np.testing.assert_array_equal(s.blocked, touching)
    strain = 2 * s.threshold
    strain[s.blocked] *= 10
    chosen = s.choose(strain, 1, 3)
    np.testing.assert_array_equal(chosen, np.flatnonzero(~s.blocked)[:3])
    assert not len(s.choose(strain, 1, 0))
    assert s.peak < strain[s.blocked].max()


@pytest.mark.parametrize("flip", [False, True])
def test_cracks_preserve_each_triangle_and_separate_only_disconnected_fans(flip):
    cfg = Settings(scatter=0, protect_pins=False)
    mesh = surface_sample(cfg, 8, 9)
    if flip:
        mesh.faces[1::2] = mesh.faces[1::2, ::-1]
        mesh.uv[1::2] = mesh.uv[1::2, ::-1]
    s = Surface(mesh, cfg)
    sequence = np.random.default_rng(76).permutation(len(s.bonds))
    for ids in np.array_split(sequence, 17):
        strain = np.zeros_like(s.pitch)
        strain[ids] = 3
        old = len(s.births)
        x = s.rest
        assert s.advance(x, .02, len(ids), 5, strain) == (len(ids), True)
        np.testing.assert_array_equal(s.original[s.faces], mesh.faces)
        np.testing.assert_array_equal(s.rest[s.faces], mesh.rest[mesh.faces])
        np.testing.assert_array_equal(interpolate_new(x, s.births[old:]), s.rest)
        expected, counts = edge_set(s.faces)
        assert counts.max() <= 2
        got = np.sort(s.graph_edges(), axis=1)
        assert len(got) == len(expected)
        np.testing.assert_array_equal(np.unique(got, axis=0), expected)
        assert not s.hinges()[s.broken].any()
        c = s.corners[~s.broken]
        np.testing.assert_array_equal(s.faces.ravel()[c[:, 0, :2]], s.faces.ravel()[c[:, 1, :2]])
    assert len(s.rest) == s.faces.size
    assert s.broken.all()
    assert s.advance(s.rest, .1, 7, 10) == (0, False)


def test_knit_release_load_and_irreversible_rung_lifetime():
    cfg = Settings.preset("STOCKING", ladders=1, ladder_span=1.5, grain="U")
    s = Surface(seam(cfg), cfg)
    assert s.advance(s.rest, .01, 1, 7, np.array([2.0])) == (1, True)
    assert len(s.rungs) == 2 and s.rung_birth == [7, 7]
    edges, slack, stiffness = s.yarns()
    assert (slack > 0).all() and np.all(slack < s.rung_limit)
    assert (stiffness > 0).all()
    x = s.rest.copy()
    x[edges[0, 1], 2] += 3.0
    assert s.advance(x, .01, 0, 10) == (0, True)
    assert s.rung_death[0] == 10 and len(s.live_rungs) == 1
    assert s.advance(s.rest, .01, 0, 11) == (0, False)
    assert len(s.live_rungs) == 1


def test_projected_filaments_use_arc_length_and_replay_curved_paths(tmp_path):
    cfg = Settings.preset("STOCKING", grain="U", ladders=1., ladder_span=1., frames=4)
    mesh = seam(cfg)
    mesh.body = np.array([[[0, 0, -1], [1, 0, -1], [0, 1, -1]]], np.float32)
    mesh.body_faces = np.array([[0, 1, 2]], np.int32)
    top = Surface(mesh, cfg)
    spool = FrameSpool(tmp_path)
    try:
        spool.append(top.rest)
        top.advance(top.rest, .01, 1, 2, np.array([2.]))
        spool.append(top.rest)
        x = top.rest.copy()
        edges = np.asarray(top.rungs)
        x[edges[:, 1], 2] += .4
        top.rung_limit = [.53, .8]
        fractions = np.linspace(0., 1., top.rung_segments+1, dtype=np.float32)[1:-1]
        paths = x[edges[:, :1]] + fractions[None, :, None] * (x[edges[:, 1:]] - x[edges[:, :1]])
        paths[:, :, 1] += .12 * np.sin(np.pi * fractions)
        assert top.advance(x, .01, 0, 3, paths=paths) == (0, False)
        spool.append(x, top.routes)
        assert (top.route_scale > 1).all()
        # Arc exceeds the first limit while its straight chord stays at .4.
        longer = paths.copy()
        longer[:, :, 1] *= 1.7
        assert top.advance(x, .01, 0, 4, paths=longer) == (0, True)
        spool.append(x, top.routes)
        assert list(top.live_rungs) == [1]
        spool.publish(top, 1.)
    finally:
        spool.close()
    with np.load(tmp_path / "topology.npz") as meta:
        assert len(meta["rung_edges"]) == 2 * top.rung_segments
        assert (meta["died"] == 4).sum() == top.rung_segments
        middle = meta["rung_edges"].reshape(2, -1, 2)[:, :-1, 1]
        pos = np.fromfile(tmp_path / "rungs.pc2", dtype="<f4", offset=32).reshape(4, -1, 3)
        np.testing.assert_allclose(pos[2, middle, 2], paths[:, :, 1], atol=1e-6)
        np.testing.assert_allclose(pos[3, middle[1], 2], longer[1, :, 1], atol=1e-6)


def test_net_break_conserves_mass_rest_length_and_interpolated_momentum():
    cfg = Settings.preset("FISHNET", scatter=0)
    mesh = surface_sample(cfg, 12, 20)
    s = Net(mesh, cfg)
    velocity = np.random.default_rng(42).normal(size=mesh.rest.shape).astype(np.float32)
    old_mass = s.mass()
    momentum = old_mass @ velocity
    old_edges, length, _ = s.yarns()
    assert not len(s.faces) and len(old_edges) == 12 * 20
    assert s.advance(s.rest * 3, .03, 9, 7) == (9, True)
    edges, after, _ = s.yarns()
    np.testing.assert_allclose(after.sum(), length.sum(), rtol=1e-6)
    np.testing.assert_allclose(s.mass().sum(), old_mass.sum(), rtol=1e-6)
    vel = interpolate_new(velocity, s.births)
    np.testing.assert_allclose(s.mass() @ vel, momentum, atol=5e-10)
    assert len(edges) == len(old_edges) + 9 and len(s.births) == 18
    for left, right in s.twins:
        assert edges[left, 1] + 1 == edges[right, 0]
        np.testing.assert_array_equal([edges[left, 0], edges[right, 1]], mesh.edges[left])
    assert np.all(np.bincount(edges.ravel())[len(mesh.rest):] == 1)
    np.testing.assert_array_equal(vel[-18::2], vel[-17::2])
    np.testing.assert_array_equal(s.rest[-18::2], s.rest[-17::2])
    assert not s.pin[-18:].any()


@pytest.mark.parametrize("fabric", ["WOVEN", "STOCKING", "FISHNET"])
def test_pc2_reverse_scrubbing_and_future_vertices(fabric, tmp_path):
    cfg = Settings.preset(fabric, frames=5, unit=.01, ladders=1)
    mesh = surface_sample(cfg, 8, 10)
    s = (Net if cfg.net else Surface)(mesh, cfg)
    spool = FrameSpool(tmp_path)
    expected = []
    try:
        for i in range(5):
            if i:
                s.advance(s.rest * 6, .04, 15, i)
            x = s.rest + np.float32(i * .02)
            x[len(mesh.rest):, 2] += .001 * i
            expected.append((x.copy(), len(s.births)))
            spool.append(x)
        spool.publish(s, cfg.unit)
    finally:
        spool.close()
    assert not list(tmp_path.glob("*.part"))
    with (tmp_path / "cloth.pc2").open("rb") as stream:
        assert HEADER.unpack(stream.read(32)) == (b"POINTCACHE2\0", 1, len(s.rest), 0., 1., 5)
        coords = np.fromfile(stream, dtype="<f4").reshape(5, -1, 3)
    for i in [4, 1, 3, 0, 2]:
        x, offset = expected[i]
        expanded = interpolate_new(x, s.births[offset:])
        np.testing.assert_allclose(coords[i], to_blender(expanded, cfg.unit), atol=2e-6)
    with np.load(tmp_path / "topology.npz", allow_pickle=False) as data:
        np.testing.assert_array_equal(data["vertices"], coords[0])
        if cfg.knit:
            assert (tmp_path / "rungs.pc2").exists()
            assert len(data["rung_edges"]) == len(s.rungs)
