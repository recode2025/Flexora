"""Contact schedules, paint maps and knot elasticity without Blender or CUDA."""
from dataclasses import replace

import numpy as np
import pytest

from tests.fixtures import grip_sample
from nedo_cloth.runtime.fracture import Net
from nedo_cloth.runtime.grip_motion import pose, pressure
from nedo_cloth.runtime.settings import Settings


def test_absolute_timing_and_no_release():
    args = (5, 7, 27, 31)
    assert [pressure(t, *args) for t in (4, 5, 6, 7, 27, 29, 31, 39)] == [0, 0, .5, 1, 1, .5, 0, 0]
    assert pressure(999, -1, -1, 0, -1) == 1
    assert pressure(19, 1, 1, 19, 19) == 0
    for overrides in (dict(grip_start=9, grip_close=7), dict(grip_release=6),
                      dict(grip_end=26), dict(grip_strength=-.1), dict(grip_friction=2.1)):
        with pytest.raises(ValueError):
            Settings(grip=True, **overrides)
    with pytest.raises(ValueError):
        Settings(knot_shear=-.1)


@pytest.mark.parametrize("fabric", ["STOCKING", "FISHNET", "WOVEN"])
def test_yank_accelerates_and_lifts_before_it_pulls(fabric):
    def path(side):
        return np.array([pose(i, 1, 7, 27, 31, side, fabric)[0] for i in range(1, 49)])
    a, b = path(-1), path(1)
    assert a[10, 1] < -.01 and b[10, 1] < -.01
    d = np.diff(b[:, 0] - a[:, 0])
    assert d[13:17].max() > 4 * d[:12].max()
    assert d[17:21].min() < 0
    assert b[17, 2] - a[17, 2] > .02


def test_grip_refinement_and_rejection():
    cfg = Settings.preset("STOCKING", grip=True)
    m = grip_sample(cfg, 24, 32)
    m.weak.fill(0)
    n = np.count_nonzero(m.grip)
    m.prepare(replace(cfg, refine=1))
    assert len(m.grip) == len(m.rest) and np.count_nonzero(m.grip) > n
    assert not m.grip[m.pin].any() and not (m.grip > 0).all(axis=1).any()
    for error in ("overlap", "fixed", "nan", "flat", "empty", "count"):
        mesh = grip_sample(cfg, 24, 32)
        if error == "overlap":
            mesh.grip[mesh.grip[:, 0].argmax(), 1] = .3
        if error == "fixed":
            mesh.grip[mesh.pin, 0] = 1.
        if error == "nan":
            mesh.hands[4, 0, 0, 1] = np.nan
        if error == "flat":
            mesh.hands[0, 1, :, 0] = 0
        if error == "empty":
            mesh.grip[:] = 0
        if error == "count":
            mesh.hands = mesh.hands[:-1]
        with pytest.raises(ValueError):
            mesh.prepare(cfg)


def test_auxiliary_knot_ties_do_not_add_mass_or_hold_broken_legs():
    cfg = Settings.preset("FISHNET", grip=True, knot_shear=.025)
    mesh = grip_sample(cfg, 24, 32)
    net = Net(mesh, cfg)
    baseline = Net(mesh, replace(cfg, knot_shear=0))
    assert len(net.braces) and len(net.edges) == len(net.bonds)
    np.testing.assert_allclose(net.mass(), baseline.mass())
    assert (net.yarns()[2][len(net.edges):] > 0).all()
    leg = net.legs[len(net.legs)//2, 0]
    affected = net.tie_ids[net.legs[:, 0] == leg]
    net.broken[leg] = True
    after = net.yarns()[2][len(net.edges):]
    assert (after[affected] <= .5 * cfg.knot_shear * cfg.stretch + 1e-6).all()
    assert after.max() > 0
    net.broken[:] = True
    assert not net.yarns()[2][len(net.edges):].any()
