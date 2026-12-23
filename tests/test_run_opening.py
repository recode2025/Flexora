"""Material-distance and lifetime checks for sheet-mode stocking runs."""
from dataclasses import replace

import numpy as np
import pytest

from nedo_cloth.runtime.fracture import Surface
from nedo_cloth.runtime.settings import Settings
from tests.fixtures import surface_sample


@pytest.mark.parametrize("name,value", [
    ("rung_fibers", 0), ("rung_fibers", 7), ("rung_fibers", 2.5), ("rung_fibers", True),
    ("run_opening", -.1), ("run_opening", 1.1), ("run_opening", np.nan),
    ("run_opening", True), ("run_opening", "0.4"),
])
def test_run_settings_range(name, value):
    with pytest.raises(ValueError, match=name):
        Settings.preset("STOCKING", **{name: value})


def _tear(cfg, scale=1.0):
    mesh = surface_sample(cfg, nx=12, ny=32)
    mesh.rest *= scale
    top = Surface(mesh, cfg)
    # Start in the middle, then extend the slit nine edges in each direction.
    seam = np.flatnonzero((top.bonds % 13 == 6).all(axis=1))
    strain = np.zeros_like(top.pitch)
    strain[seam[15]] = 5
    assert top.advance(top.rest, .01, 1, 5, strain) == (1, True)
    strain[seam[6:25]] = 4
    assert top.advance(top.rest, .01, 19, 6, strain) == (18, True)
    assert len(top.rungs) == 18
    return top


def test_primary_hole_opens_only_under_tension_then_keeps_both_ladders():
    cfg = Settings.preset("STOCKING", ladder_span=28, ladders=1, scatter=0)
    plain = _tear(cfg)
    detail = _tear(replace(cfg, rung_fibers=6))
    narrow = _tear(replace(cfg, run_opening=.5))
    wide = _tear(replace(cfg, run_opening=.8))
    assert cfg.run_opening == 0 and cfg.rung_fibers == 1
    assert plain.opening is None and plain.rung_limit == detail.rung_limit
    assert plain.rungs == narrow.rungs == wide.rungs
    # Untouched outer rungs still consume exactly the same random samples.
    assert plain.rung_limit[-2:] == narrow.rung_limit[-2:] == wide.rung_limit[-2:]
    np.testing.assert_array_less(np.asarray(wide.rung_limit), np.asarray(narrow.rung_limit) + 1e-8)
    np.testing.assert_array_less(np.asarray(narrow.rung_limit), np.asarray(plain.rung_limit) + 1e-8)
    for top, count in ((plain, 0), (narrow, 6), (wide, 10)):
        endpoints = np.asarray(top.rungs)
        strain = np.zeros_like(top.pitch)
        x = top.rest.copy()
        x[endpoints[:, 1], 0] += .01
        assert top.advance(x, .01, 0, 7, strain) == (0, False)
        x[endpoints[:, 1], 0] += .03
        assert top.advance(x, .01, 0, 8, strain) == (0, bool(count))
        order = top.rest[endpoints[:, 0], 1].argsort()
        gap = np.flatnonzero(np.array(top.rung_death)[order] == 8)
        assert len(gap) == count
        if count:
            assert gap[0] > 0 and gap[-1] < len(order) - 1
            assert np.all(np.diff(gap) == 1)
        assert top.advance(top.rest, .01, 0, 9, strain) == (0, False)
        assert len(top.live_rungs) == len(order) - count


def test_run_size_is_in_local_pitches_and_never_extends_a_short_rung():
    cfg = Settings.preset("STOCKING", ladder_span=28, ladders=1, scatter=0, run_opening=.6)
    base = _tear(cfg)
    scaled = _tear(cfg, 10)
    np.testing.assert_allclose(np.asarray(base.rung_limit)*10, scaled.rung_limit, rtol=1e-5)
    short = replace(cfg, ladder_span=.5)
    assert _tear(short).rung_limit == _tear(replace(short, run_opening=0)).rung_limit


def test_contacting_layers_do_not_share_an_opening():
    cfg = Settings.preset("STOCKING", ladders=1, run_opening=.75)
    top = _tear(cfg)
    # The far end of the same strip folds back onto its first crack.
    seam = np.flatnonzero((top.bonds % 13 == 6).all(axis=1))
    center = top.bonds[seam[15]]
    other = top.bonds[seam[1]]
    top.mesh.rest[other] = top.mesh.rest[center]
    zone = top._opening(seam[15])
    assert all(i in zone for i in center)
    assert all(i not in zone for i in other)
