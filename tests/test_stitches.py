"""Topology, animation, fracture and cache invariants for actual knitted yarns."""
from dataclasses import replace

import numpy as np
import pytest

from nedo_cloth.runtime.cache import FrameSpool, HEADER
from nedo_cloth.runtime.fracture import lengths
from nedo_cloth.runtime.settings import Settings
from nedo_cloth.runtime.stitches import SAMPLES, Stitches
from tests.fixtures import surface_sample


def settings(**opts):
    return Settings.preset("STOCKING", stitch=True, **opts)


@pytest.mark.parametrize("detail", [1, 2, 3])
def test_weft_orientation_and_mass(detail):
    cfg = settings(stitch_detail=detail)
    mesh = surface_sample(cfg, 8, 12)
    top = Stitches(mesh, cfg)
    ny, nx = 12*detail, 8*detail
    assert len(mesh.rest) == SAMPLES * nx * ny
    assert len(top.bonds) == len(mesh.rest) - ny
    assert len(top.links) == (ny-1)*nx
    assert (np.bincount(top.edges.ravel()) == 1).sum() == 2 * ny
    assert len(mesh.faces) == 0 and len(top.edges) == len(top.bonds)
    assert top.strain(top.rest).max() == 0.
    assert top.mass().min() > 0
    np.testing.assert_allclose(top.mass().sum(), mesh.loops.area.sum()*cfg.density, rtol=1.e-6)
    np.testing.assert_allclose(mesh.pins[0], mesh.rest[mesh.pin], atol=1.e-7)
    assert np.all(np.abs(mesh.pins[-1, :, 0] - mesh.pins[0, :, 0]) >= .033)
    # Rotating the UV grain exchanges the courses and wales.
    alt = surface_sample(replace(cfg, grain="U"), 8, 12)
    assert len(alt.edges) == len(alt.rest) - nx
    assert (alt.loops.above >= 0).sum() == (nx-1)*ny


def test_winding_uv_seam_and_closed_stocking():
    nx, ny = 16, 8
    cfg = settings()
    panel = surface_sample(replace(cfg, stitch=False), nx, ny)
    # Weld the UV seam topologically but leave discontinuous UV corners.
    q = panel.quads.copy()
    src = np.indices((ny+1, nx+1))[1].ravel() < nx
    mapping = np.arange((ny+1)*nx).reshape(-1, nx)
    ids = np.column_stack((mapping, mapping[:, 0])).ravel()[q]
    uv = panel.quad_uv.copy()
    ids[1::3] = np.roll(ids[1::3], 1, axis=1)
    uv[1::3] = np.roll(uv[1::3], 1, axis=1)
    x, y, _ = panel.rest[src].T
    angle = x * (2*np.pi/.30)
    rest = np.column_stack((.05*np.sin(angle), y, .05*np.cos(angle)))
    tube = replace(panel, quads=ids, quad_uv=uv, rest=rest, weak=panel.weak[src],
                   pin=np.zeros(len(rest), bool), pins=np.empty((1, 0, 3), np.float32),
                   faces=ids[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3))
    tube.prepare(cfg)
    assert (tube.loops.right >= 0).all()
    assert (tube.loops.above < 0).sum() == nx
    assert (np.bincount(tube.edges.ravel()) == 2).all()
    assert lengths(tube.rest[tube.edges[:, 0]] - tube.rest[tube.edges[:, 1]]).max() < .04


def test_one_break_per_loop_then_loaded_runs_and_mass_conservation(tmp_path):
    cfg = settings(start=-10, frames=12)
    top = Stitches(surface_sample(cfg, 8, 8), cfg)
    mass = top.mass().sum()
    cell = 3*8 + 4
    strain = np.zeros_like(top.pitch)
    strain[top.cells == cell] = 2.
    spool = FrameSpool(tmp_path)
    try:
        spool.append(top.rest)
        assert top.advance(top.rest, .01, 12, -9, strain) == (1, True)
        assert len(top.births) == 2 and top.broken.sum() == 1
        assert np.sum(top.released == -9) == 2
        assert top.report()["released"] == 2
        assert np.allclose(top.mass().sum(), mass, rtol=1.e-6)
        k = top.yarns()[-1][len(top.edges):]
        assert (k[:len(top.legs)][top.broken[top.legs].any(axis=1)] == 0).all()
        assert (k[len(top.legs):].reshape(len(top.links), -1)[~top.live] == 0).all()
        assert top.advance(top.rest, .01, 12, -8, strain) == (0, False)
        moved = top.rest.copy()
        link = np.flatnonzero(top.lower == cell+8)[0]
        moved[top.links[link, :, 1], 1] += .04
        assert top.advance(moved, .01, 0, -7, strain) == (0, True)
        assert top.released[link] == -7 and top.report()["released"] == 3
        assert len(top.births) == 2
        spool.append(moved)
        spool.publish(top, cfg.unit)
    finally:
        spool.close()
    with np.load(tmp_path / "topology.npz") as info:
        np.testing.assert_array_equal(info["released"], top.released)
        np.testing.assert_array_equal(info["crossings"], top.links)
        np.testing.assert_array_equal(info["edges"], top.edges)
        assert not len(info["faces"])
    x = np.fromfile(tmp_path / "cloth.pc2", offset=HEADER.size, dtype=np.float32).reshape(2, -1, 3)
    assert len(x[0]) == len(top.rest)
    np.testing.assert_allclose(x[0, -2], x[0, -1])


@pytest.mark.parametrize("options", [
    {"stitch_detail": 0}, {"stitch_detail": 4}, {"stitch_bend": 1.01}, {"stitch_lock": 0}])
def test_settings_reject_out_of_range(options):
    with pytest.raises(ValueError):
        settings(**options)


def test_invalid_knitting_inputs():
    with pytest.raises(ValueError):
        Settings.preset("FISHNET", stitch=True)
    cfg = settings()
    patch = surface_sample(replace(cfg, stitch=False), 4, 4)
    for field, value in (("quads", None), ("quad_uv", None), ("quads", patch.quads[:-1])):
        with pytest.raises(ValueError):
            replace(patch, **{field: value}).prepare(cfg)
    patch.quads[2] = patch.quads[2, ::-1]
    with pytest.raises(ValueError, match="法线"):
        patch.prepare(cfg)
