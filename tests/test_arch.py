"""Shared geometry checks for interactive cuts and the fitted sleeve adapter."""

import numpy as np
import pytest

from nedo_cloth import arch


def test_unbroken_or_slack_knit_cannot_start_a_run():
    progress = arch.run_history([1, 1, 0, 0.22, 0.27, 0.42], [0, 0, 0, 1, 1, 1])
    np.testing.assert_allclose(progress, [0, 0, 0, 0, 0, 0.077])


def test_unloading_retains_rows_until_the_previous_pull_is_reached():
    pull = np.array([0, 1, 1, 0.68, 0.51, 0.33, 0.8, 1, 1, 1, 0])
    original = pull.copy()
    progress = arch.run_history(pull, np.ones_like(pull), rate=0.2)
    np.testing.assert_allclose(
        progress, [0, 0.2, 0.4, 0.4, 0.4, 0.4, 0.4, 0.6, 0.8, 1, 1]
    )
    np.testing.assert_array_equal(pull, original)


def test_holding_a_smaller_pull_releases_only_the_upper_courses():
    small = arch.run_history([0.51] * 20, [1] * 20)
    large = arch.run_history([1] * 20, [1] * 20)
    assert small[-1] == pytest.approx(0.18)
    assert large[-1] == 1
    assert np.all(np.diff(large) >= 0)
    holes, _, active, _ = arch.courses([0, small[-1], large[-1]], 7, 14)
    assert active[0].sum() < active[1].sum() < active[2].sum()
    # Both sides converge towards the attached stitches at the bottom.
    left, right = np.split(holes[1][-1], 2)
    widths = right[::-1, 0] - left[:, 0]
    assert 0 < widths[-1] < widths[0] / 5
    assert np.ptp(holes[1][1, :, 1]) < np.ptp(holes[1][2, :, 1]) / 3
    np.testing.assert_array_equal(holes[0][0], holes[0][-1])


@pytest.mark.parametrize("pull,broken", [([0], []), ([np.nan], [1])])
def test_reject_invalid_samples(pull, broken):
    with pytest.raises(ValueError):
        arch.run_history(pull, broken)
