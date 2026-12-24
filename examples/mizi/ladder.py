# SPDX-License-Identifier: GPL-3.0-or-later
"""A dropped stitch with a rolled lip and a trailing ladder for the MIZI close-up.

The baked lips set position, width and lift. Shape the knit in the developed
cylinder, then use the same yarn paths for the fitted material and the raised
fold. These are presentation curves, not extra constraints or break events.
"""

import sys
from pathlib import Path
import numpy as np

from fit import HOLD_FRAME, cartesian, ease, polar

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from nedo_cloth.arch import courses, run_history  # noqa: E402

# Edit in fractions of the current opening width. Rebuild both the atlas
# and the raised yarn from the same settings. No new bake is required.
ARCH_HEIGHT = 0.351
LADDER_OFFSET = -0.265
LADDER_LENGTH = 1.16
BARS = ((0.118, 0.049), (0.532, 0.066))  # (distance from lip, thickness)


def layout(data, lines):
    """Return closed apertures and individual yarns, all in world metres."""
    frames = np.arange(1, 49)[:, None]
    born, died = (data[key][::12] for key in ("born", "died"))
    if not len(born):
        raise ValueError("The MIZI close-up needs a bake with cross threads.")
    endpoints = lines[:, :, :, [0, -1]].mean(axis=2)
    theta, radius, height = polar(endpoints)
    spans = np.ptp(theta, axis=-1)
    opened = frames >= born
    # Weight the widest splits more heavily. A single slack edge cannot redirect the run.
    weights = np.where(opened, spans, 0) ** 4
    weights /= np.maximum(1e-15, weights.sum(axis=1, keepdims=True))

    def along(values):
        return (weights * values.mean(axis=-1)).sum(axis=1, keepdims=True)

    mid = along(theta)
    ground = along(height)
    lift = along(radius)
    split = np.where(opened, spans, 0).max(axis=1, keepdims=True)
    # Average over a few frames as the compressed knit relaxes. A raw cache
    # can go from taut to slack between two consecutive output frames.
    for series in (mid, ground, split):
        padded = np.pad(series[:, 0], 4, mode="edge")
        smooth = np.convolve(
            padded, np.array([1, 2, 3, 4, 5, 4, 3, 2, 1]) / 25, mode="valid"
        )
        series[29:, 0] = smooth[29:]

    # Approximate calf radius in metres.
    scale = 0.037
    width = scale * split * (1.00 + 0.12 * ease(frames, 31, 38))
    live = np.any(opened, axis=1, keepdims=True)
    released = ease(frames, 30, 39)
    pitch = 0.135 * (1 - released) - 0.024 * released
    center = ground + 0.061 * width
    snapped = (frames >= died).sum(axis=1)
    intact = (opened & (frames < died)).sum(axis=1)
    extension = (split[:, 0] * scale) / 0.036
    # Stop the drive when the two grips release. A jumping solver sample then
    # cannot advance the dropped stitch after the grip has opened.
    extension *= 1 - ease(frames[:, 0], HOLD_FRAME, HOLD_FRAME + 3)
    progress = run_history(extension, snapped)
    holes, yarn, active, sizes = courses(
        progress,
        snapped,
        intact,
        height=ARCH_HEIGHT,
        offset=LADDER_OFFSET,
        length=LADDER_LENGTH,
        plies=lines.shape[2],
        bars=BARS,
        live=live[:, 0],
        tension=np.minimum(1, extension),
        shear=0.064 * extension,
    )

    def point(p):
        shape = (-1,) + (1,) * (p.ndim - 2)
        x, y = p[..., 0], p[..., 1]
        # At depth, keep the free columns near the leg. Only the rim follows
        # the full sideways pull and the lift of the jaw.
        dist = np.exp(-((y / 0.37) ** 2))
        a = mid.reshape(shape) + width.reshape(shape) * x / scale
        z = center.reshape(shape) + (pitch.reshape(shape) * x + y) * width.reshape(
            shape
        )
        r = scale + (lift.reshape(shape) - scale) * dist
        return cartesian(a, r, z)

    return [point(h) for h in holes], point(yarn), active, sizes
