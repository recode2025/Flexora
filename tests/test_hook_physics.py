"""Load-driven hook, loop failure and spring reaction checks without Blender."""

import numpy as np
import pytest

from nedo_cloth import hook_physics as hp


def pull(z=24.0, offset=-7.0, fps=24):
    seconds = np.arange(2 * fps + 1) / fps
    path = np.empty((len(seconds), 3))
    path[:, 0] = offset
    path[:, 1] = 10.5
    path[:, 2] = np.interp(seconds, [0, 0.5, 0.625, 1.25], [0, z, z, 0])
    return 0.001 * path


def test_pad_force_applies_to_both_sides():
    # One relaxation substep with a sliding pad. Check force balance
    # directly on the contacted nodes before they can load their neighbors.
    loops = hp._Loops(hp._grid(0.036, 0.351), 0.036)
    start = loops.tip.copy()
    target = np.array([-0.005, 0.011, 0.004])
    handle, pressure = hp._pad(
        loops, target, target - [0.001, 0, 0], start, 0.007, 1, hp._HANDLE
    )
    force = (loops.tip - start) * hp._NODE
    reaction = (handle - target) * hp._HANDLE
    np.testing.assert_allclose(force.sum((0, 1)), -reaction, atol=1e-10)
    np.testing.assert_allclose(force[..., 2], pressure, atol=1e-10)
    assert np.all(
        np.linalg.norm(force[..., :2], axis=2) <= hp._FRICTION * pressure + 1e-10
    )
    assert reaction[0] < 0 and reaction[2] < 0
    assert 0 < handle[2] < target[2]


def test_soft_pull_deflects_intact_neighboring_loops_and_unloads():
    target = pull(8)
    original = target.copy()
    out = hp.simulate(target)
    assert out.positions.shape == (len(target), 17, 33, 3)
    np.testing.assert_array_equal(target, original)
    assert not out.broken.any()
    np.testing.assert_allclose(out.tip, target + out.force / hp._HANDLE)
    assert out.force[12, 2] < 0 and out.tip[12, 2] < target[12, 2]
    assert 0.005 < out.positions[12, ..., 2].max() < 0.008
    # Several yarns outside the contact radius carry part of the load.
    gap = np.linalg.norm(out.rest[..., :2] - target[12, :2], axis=2)
    assert np.any(out.positions[12, ..., 2][gap > 0.008] > 0.0001)
    assert out.positions[-1, ..., 2].max() < 0.0002
    np.testing.assert_allclose(out.force[-1], 0, atol=1e-10)


def test_broken_interlocks_propagate_only_from_exposed_edge():
    out = hp.simulate(pull())
    damaged = out.broken
    assert not np.any(damaged[:3])
    assert not np.any(damaged[:, 1:] & ~damaged[:, :-1])
    assert not np.any(damaged[:-1] & ~damaged[1:])
    assert not damaged[:, -1].any()
    assert not damaged[:, :, [0, -1]].any()
    assert len(np.unique(damaged.sum(axis=(1, 2)))) > 3
    assert damaged[-1].sum(axis=0).max() >= 3
    np.testing.assert_array_equal(damaged[31], damaged[-1])
    np.testing.assert_allclose(out.tip[-1], pull()[-1])
    assert np.all(np.isfinite(out.positions))


def test_second_pull_advances_the_same_torn_edge_after_release():
    first = pull(20)
    second = pull(25) + [0, 0.003, 0]
    out = hp.simulate(np.vstack((first, second)))
    before = out.broken[len(first) - 1].sum(axis=0)
    after = out.broken[-1].sum(axis=0)
    assert (before > 0).any()
    assert np.all(after[before > 0] > before[before > 0])
    np.testing.assert_allclose(out.force[len(first) - 1], 0, atol=1e-10)


def test_pad_position_and_compliance_change_the_tear():
    hard = hp.simulate(pull())
    soft = hp.simulate(pull(), stiffness=0.25)
    strong = hp.simulate(pull(), strength=3)
    right = hp.simulate(pull(offset=7))
    assert soft.positions[..., 2].max() < hard.positions[..., 2].max()
    assert soft.broken[-1].sum() < hard.broken[-1].sum()
    assert not strong.broken.any()
    assert hard.rest[hard.broken[-1], 0].mean() < -0.004
    assert right.rest[right.broken[-1], 0].mean() > 0.004
    # Dropped loops stop supporting the finger during the hold.
    assert -strong.force[15, 2] > -hard.force[15, 2]


def test_contact_is_required_and_moving_timebase_is_repeatable():
    target = pull()
    for path, engage in (
        (target, np.zeros(len(target))),
        (target + [0.045, 0, 0], None),
    ):
        out = hp.simulate(path, engage=engage)
        np.testing.assert_array_equal(out.tip, path)
        np.testing.assert_allclose(
            out.positions, np.broadcast_to(out.rest, out.positions.shape), atol=1.0e-12
        )
        assert not out.broken.any()

    # An identical piecewise-linear trajectory at twice the fps gives
    # the same physical substeps. Ignore roundoff at interpolation knots.
    a, b = hp.simulate(target), hp.simulate(pull(fps=48), fps=48)
    np.testing.assert_array_equal(a.broken, b.broken[::2])
    np.testing.assert_allclose(a.positions, b.positions[::2], atol=1e-10)
    np.testing.assert_allclose(a.force, b.force[::2], atol=1e-10)


@pytest.mark.parametrize(
    "params",
    [
        {"fps": 0},
        {"width": np.nan},
        {"height": 0},
        {"radius": -1},
        {"strength": 0},
        {"stiffness": np.inf},
        {"engage": [0, 1]},
        {"engage": [-1]},
        {"engage": [2]},
    ],
)
def test_invalid_controls(params):
    with pytest.raises(ValueError):
        hp.simulate([[0, 0, 0]], **params)


@pytest.mark.parametrize("path", [[], [1, 2, 3], [[1, np.inf, 2]], [[1, 2]]])
def test_invalid_path(path):
    with pytest.raises(ValueError):
        hp.simulate(path)
