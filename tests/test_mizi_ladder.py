"""Test the MIZI shot's yarn layout with synthetic PC2 rows, without the model."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def sample(monkeypatch):
    # The same modules run from Blender's --python and the coverage CLI.
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "examples" / "mizi"))
    import fit
    import ladder

    n = 21
    data = {"born": np.full(n * 12, 18), "died": np.full(n * 12, 999)}
    data["died"][6 * 12 : 13 * 12] = 19
    # The grips load the still-locked loops before the central cross yarn
    # fails. A sustained large pull should reach both limits in this test.
    data["grips"] = np.zeros((48, 2, 3))
    data["grips"][17:, :, 0] = [-0.042, 0.041]
    a = np.linspace(-0.45, 0.45, 13)
    row = fit.cartesian(a, np.full_like(a, 0.039), np.full_like(a, 0.225))
    lines = np.tile(row, (48, n, 4, 1, 1))
    return fit, ladder, data, lines


def test_run_follows_the_fitted_opening(sample):
    fit, ladder, data, lines = sample
    original = lines.copy()
    holes, paths, active, sizes = ladder.layout(data, lines)
    assert paths.shape == (48, len(sizes), 13, 3)
    assert np.all(np.isfinite(paths)) and np.all(sizes > 0)
    assert active.shape == paths.shape[:2]
    assert not active[:17].any() and active[17].any()
    # Left-offset ladder, main arch taller than its lower lip, two broad bars.
    mouth, tail = holes[:2]
    a, _, z = fit.polar(mouth[-1])
    x, _, down = fit.polar(tail[-1])
    width = np.ptp(a)
    assert max(x) < a.mean()
    assert 0.18 < np.ptp(x) / width < 0.32
    assert np.ptp(down) > 2 * np.ptp(z)
    chord = 0.5 * (z[0] + z[120])
    assert z.max() - chord > 1.8 * (chord - z.min())
    assert len(ladder.BARS) == 2
    # The synthetic input jumps to full extension at frame 18. The first
    # gathered bar starts unravelling soon after the yarn fails.
    assert not active[17, sizes > 0.20].any()
    assert active[20, sizes > 0.20].any()
    assert active[-1, sizes > 0.20].any()
    np.testing.assert_array_equal(lines, original)


def test_art_controls_leave_the_baked_motion_intact(sample, monkeypatch):
    _, ladder, data, lines = sample
    holes = ladder.layout(data, lines)[0]
    monkeypatch.setattr(ladder, "LADDER_LENGTH", 1.05)
    shorter = ladder.layout(data, lines)[0]
    # Grip compliance during the pull can change with available rows.
    # Once unloaded the art control must leave the original mouth intact.
    np.testing.assert_array_equal(holes[0][32:], shorter[0][32:])
    assert np.ptp(shorter[1][-1, :, 2]) < np.ptp(holes[1][-1, :, 2])
    # No broken yarn means no running column, even after release.
    data["died"].fill(999)
    unbroken = ladder.layout(data, lines)[0]
    assert np.ptp(unbroken[1][-1, :, 2]) < 0.002
