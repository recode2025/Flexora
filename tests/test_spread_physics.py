"""Offline checks of the local, compliant two-grip stitch model."""

import numpy as np
import pytest

from nedo_cloth import arch
from nedo_cloth import spread_physics as sp


def pull(width=0.036, left=0.72, right=0.56):
    t = np.interp(np.arange(48), [0, 8, 23, 29, 36], [0, 0, 1, 1, 0])
    return (
        t[:, None, None] * width * np.array([[-left, -0.08, 0.18], [right, 0.13, 0.2]])
    )


def test_contact_balance_and_feedback_to_both_grips():
    path = pull()
    free = sp.solve(path, 0.036)
    held = sp.solve(path, 0.036, opened=np.zeros(len(path), bool))
    assert held.force[23, 0, 0] > 0 > held.force[23, 1, 0]
    assert not held.broken.any()
    # Identical commanded poses. Unlocking the crowns reduces load and
    # lets the two tips spread farther than when all stitches stay locked.
    assert np.all(np.abs(free.tips[23, :, 0]) > np.abs(held.tips[23, :, 0]))
    assert np.all(np.abs(free.force[23, :, 0]) < np.abs(held.force[23, :, 0]))
    # Independently sum the force transmitted along each pair of legs.
    a = sp._transmission(-0.265)
    stiffness, _ = sp._chains(free.rows)
    k = stiffness[np.arange(9), free.broken.sum(axis=2)]
    tension = np.maximum(0, free.tips.reshape(-1, 6) @ a.T) * k
    np.testing.assert_allclose(free.force.reshape(-1, 6), -tension @ a, atol=1e-10)
    np.testing.assert_allclose(free.force, sp._HANDLE * (free.tips - path), atol=1e-10)


def test_unlock_front_is_local_directional_and_irreversible():
    path = pull()
    full = sp.solve(path, 0.036)
    high = sp.solve(path, 0.036, strength=3)
    light = sp.solve(path * 0.32, 0.036)
    assert 0 < light.broken[-1].sum() < full.broken[-1].sum()
    assert 0 < high.broken[-1].sum() < full.broken[-1].sum()
    # Pull from opposite sides at equal spacing. A scalar extension curve
    # cannot reproduce these two materially different loading histories.
    left = sp.solve(pull(left=1.2, right=0.08), 0.036)
    right = sp.solve(pull(left=0.08, right=1.2), 0.036)
    assert left.broken[-1, 1].sum() > right.broken[-1, 1].sum()
    assert left.broken[-1, 3].sum() < right.broken[-1, 3].sum()
    assert np.all(full.broken[1:] >= full.broken[:-1])
    assert np.all(full.broken[:, :, :-1] >= full.broken[:, :, 1:])
    assert np.all(full.broken.sum(axis=2) <= full.rows)
    assert np.all(full.force[36:] == 0)
    assert np.all(full.progress[36:] == full.progress[-1])
    assert len(np.unique(full.broken[-1].sum(axis=1))) > 3


def test_grips_disengage_even_without_retracting():
    path = pull()
    path[22:] = path[21]
    hold = np.arange(len(path)) < 19
    out = sp.solve(path, 0.036, engaged=hold)
    np.testing.assert_array_equal(out.tips[19:], path[19:])
    assert not out.force[19:].any()
    assert not out.loads[19:].any()
    assert (out.progress[19:] == out.progress[-1]).all()
    assert out.broken[-1].sum() < sp.solve(path, 0.036).broken[-1].sum()
    assert not sp.solve(path, 0.036, engaged=hold * 0).broken.any()


def test_closed_or_rigid_motion_cannot_run_and_geometry_follows_unlocks():
    path = pull()
    assert not sp.solve(path[:, ::-1], 0.036).broken.any()
    assert not sp.solve(np.repeat(path[:, :1], 2, axis=1), 0.036).broken.any()
    out = sp.solve(path, 0.036)
    holes, yarn, active, sizes = arch.courses(out.progress[:, 0], 7, 14, spread=out)
    assert len(holes) == 10 and yarn.shape[:2] == active.shape
    assert np.isfinite(yarn).all() and all(np.isfinite(h).all() for h in holes)
    assert len(sizes) == yarn.shape[1]
    # A never-released side slit contributes no open area.
    for j, h in enumerate(holes[2:], start=1):
        before = out.progress[:, j] == 0
        a, b = np.split(h[before], 2, axis=1)
        np.testing.assert_array_equal(a, b[:, ::-1])


@pytest.mark.parametrize(
    "argument",
    [
        dict(fps=0),
        dict(strength=-1),
        dict(engaged=[1]),
        dict(opened=[]),
        dict(engaged=np.full(48, np.nan)),
        dict(length=99),
    ],
)
def test_invalid_controls(argument):
    with pytest.raises(ValueError):
        sp.solve(pull(), 0.036, **argument)
