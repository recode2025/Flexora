# SPDX-License-Identifier: GPL-3.0-or-later
"""Export the dual-grip time series used by the live MIZI player."""

import json
from pathlib import Path
import sys

import numpy as np

from fit import take
from ladder import spread_load


# The Blender contour indices preserve existing projects. Sort the lower
# four only for display, so both groups read from left to right.
DISPLAY_ORDER = [0, 1, 2, 3, 4, 8, 5, 6, 7]


def report(folder):
    data, _, _ = take(folder)
    result = spread_load(data)
    reaction = np.linalg.norm(result.force, axis=-1)
    retreat = 1000 * np.linalg.norm(data["grips"] - result.tips, axis=-1)
    counts = result.broken.sum(axis=-1)[:, DISPLAY_ORDER]
    frames = [
        dict(
            frame=i + 1,
            left_N=round(float(left), 6),
            right_N=round(float(right), 6),
            counts=counts[i].tolist(),
            tip_deflection_mm=retreat[i].round(5).tolist(),
            lock_load_N=result.loads[i, DISPLAY_ORDER].round(6).tolist(),
        )
        for i, (left, right) in enumerate(reaction)
    ]
    response = []
    for gain in (0.0, 0.1, 0.3, 0.65, 1.0, 1.3):
        variant = result if gain == 1 else spread_load(data, gain)
        response.append(
            dict(
                displacement_scale=gain,
                peak_N=np.linalg.norm(variant.force, axis=-1)
                .max(axis=0)
                .round(6)
                .tolist(),
                counts=variant.broken[-1].sum(axis=-1)[DISPLAY_ORDER].tolist(),
            )
        )
    return dict(
        model="spread_physics.solve",
        note="Local spring reactions in N for an illustrative material. The two grips "
        "and the remaining loop chains equilibrate together. The NeDO proxy is "
        "fixed, not re-solved. The gain sweep scales the two displacements while "
        "keeping the first free loop and the grip schedule unchanged.",
        fps=24,
        preview_fps=12,
        width_mm=36,
        first_free_loop=int(np.min(data["died"])),
        column_order="Main ladder, four upper, four lower. Both groups left to right.",
        column_indices=DISPLAY_ORDER,
        available=result.rows[DISPLAY_ORDER].tolist(),
        displacement_sweep=response,
        frames=frames,
    )


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2, allow_nan=False))
