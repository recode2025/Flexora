# SPDX-License-Identifier: GPL-3.0-or-later
"""A dropped stitch with a rolled lip and a trailing ladder for the MIZI close-up.

The baked lips set position, width and lift. Shape the knit in the developed
cylinder, then use the same yarn paths for the fitted material and the raised
fold. These are presentation curves, not extra constraints or break events.
"""

import numpy as np

from fit import cartesian, ease, polar

# Edit in fractions of the current opening width. Rebuild both the atlas
# and the raised yarn from the same settings. No new bake is required.
ARCH_HEIGHT = 0.351
LADDER_OFFSET = -0.265
LADDER_LENGTH = 1.425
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
    # The first snapped rungs open a clean window. As more stitches drop,
    # the narrow run unwinds down a single column on the left.
    snapped = (frames >= died).sum(axis=1, keepdims=True)
    breach = 0.10 + 0.90 * ease(snapped, 0, 7)
    trail = ease(frames, max(27, born.min() + 2), 41)
    trail *= snapped > 0
    reach = LADDER_LENGTH * trail * (1 - 0.23 * (1 - released))
    holes, yarn, active, sizes = [], [], [], []
    t = np.linspace(0, 1, 13)[None, :]
    wave = np.sin(t * np.pi)

    def point(x, y):
        # x and y are measured in fractions of the current opening width.
        # Positive y runs down the leg. Taper lifted detail into the calf.
        a = mid + width * x / scale
        z = center + (pitch * x - y) * width
        r = scale + (lift - scale) * np.exp(-((y / 0.52) ** 2))
        return cartesian(a, r, z)

    def strand(x, y, mm, when=live):
        yarn.append(point(x + 0 * t, y + 0 * t))
        active.append((live & when).ravel())
        sizes.append(mm)

    def arch(x, upper):
        half = np.sqrt(np.maximum(0, 1 - (2 * x) ** 2))
        if upper:
            return (
                -ARCH_HEIGHT * breach * half * (1 - 0.065 * x + 0.016 * np.sin(15 * x))
            )
        return 0.163 * half * (1 - 0.19 * x + 0.026 * np.sin(24 * x))

    a = np.linspace(-np.pi / 2, np.pi / 2, 121)[None, :]
    x = 0.5 * np.sin(a)
    holes.append(
        np.concatenate([point(x, arch(x, True)), point(-x, arch(-x, False))], axis=1)
    )
    # Form the rolled hem as a continuous curve at the moment of failure.
    # Sampling only part of the rim would leave a floating end in midair.
    intact = np.sum(opened & (frames < died), axis=1, keepdims=True)
    # Gather the upper courses into the arch instead of leaving a second fan.
    count = lines.shape[2]
    for i in range(6):
        for ply in range(count):
            u = -0.5 + (i + t) / 6
            x = 0.5 * np.sin(np.pi * u)
            gap = (ply - (count - 1) / 2) * 0.0032
            y = arch(x, True) + gap * np.cos(u * np.pi)
            strand(
                x,
                y + 0.0014 * wave * np.sin(18 * t + i),
                0.152 if ply == 0 else 0.082,
                snapped > 0,
            )
    # A few taut yarns hug the chord. The ends converge in small, uneven knots.
    for i in range(3):
        for ply in range(count):
            x = t - 0.5
            y = (0.008 + 0.040 * i + 0.004 * ply) * wave**0.58
            y += (0.007 * np.sin(7 * t + i * 5) + 0.003 * np.sin(11 * t + ply)) * wave
            strand(x, y, (0.189, 0.090, 0.075, 0.123)[ply % 4], intact > i)
    for i in range(13):
        x = t - 0.5
        y = arch(x, False) * (0.64 + 0.029 * i)
        strand(
            x,
            y + 0.003 * wave * np.sin(i * 4 + 10 * t),
            0.065 + 0.036 * (i % 3 == 0),
            snapped > 4,
        )
    for sign in (-1, 1):
        for k in range(6):
            x = sign * (0.501 - 0.041 * t + 0.005 * np.sin(t * 5 + k))
            y = (k - 2.55) * 0.009 * wave + 0.008 * t
            strand(x, y, 0.142, snapped > 0)

    # A stocking run occupies one group of wales. Width steps down just past
    # the two gathered courses, then the last dropped loops taper to two tips.
    def column(d):
        x = (
            LADDER_OFFSET
            + 0.030 * d
            + 0.009 * np.sin(5 * d)
            - 0.021 * ease(d, 0.54, 0.63)
        )
        half = (
            0.122
            - 0.019 * ease(d, 0.13, 0.19)
            + 0.017 * ease(d, 0.51, 0.56)
            - 0.026 * ease(d, 0.57, 0.60)
            - 0.054 * ease(d, 0.79, 1.47)
        )
        half *= 1 + 0.020 * np.sin(41 * d) + 0.013 * np.sin(113 * d)
        return x, half

    def strip(v, d):
        x, half = column(d)
        return x + v * half, 0.126 + d + 0.011 * v * (1 - ease(d, 0.0, 0.55))

    d = reach * np.linspace(0, 1, 111)[None, :]
    left, right = strip(-1, d), strip(1, d)
    holes.append(np.concatenate([point(*left), point(*right)[:, ::-1]], axis=1))
    for s in (-1, 1):
        for k in range(3):
            for m in range(3):
                d = reach * (t + m) / 3
                x, y = strip(s * (1 - k * 0.064), d)
                strand(
                    x + 0.0033 * np.sin(38 * d + k) * wave,
                    y,
                    (0.156, 0.092, 0.127)[k],
                    trail > 0,
                )
    # When the ladder arrests, the outer stitches remain loose for another
    # couple of millimetres. Finish the tips at different heights.
    for s in (-1, 1):
        d = reach + t * (0.049 - 0.012 * s)
        x, y = strip(s * (1 - 0.39 * t), d)
        for k in range(3):
            strand(
                x + 0.005 * k + 0.004 * wave * np.sin(9 * t + s),
                y + 0.008 * k * t,
                0.113,
                reach > 1.25,
            )
    for i in range(88):
        d = (i + 1.1 + 0.15 * np.sin(i * 4.75)) * 1.47 / 89
        x, y = strip(2 * t - 1, d)
        y += (0.0036 * np.cos(i * 3.51) + 0.0028 * np.sin(5 * t + 0.88 * i)) * wave
        strand(x, y, 0.110 + 0.034 * np.sin(i * 3.57) + 0.042 * (i % 5 == 1), reach > d)
    for i, (start, depth) in enumerate(BARS):
        for k in range(13):
            d = start + depth * (k / 12) + 0.009 * t
            x, y = strip(2.26 * t - 1.13, d)
            strand(
                x,
                y + 0.005 * wave * np.sin(t * 5 + i + k * 0.5),
                0.21 if k % 3 else 0.157,
                reach > start,
            )
    # Short, incomplete columns alongside the full ladder. These give way at
    # different heights. Do not mirror them on the opposite side of the run.
    for i, (start, extent, thick) in enumerate(
        (
            (-0.412, -1.02, 0.019),
            (-0.342, -1.07, 0.034),
            (0.237, -0.98, 0.021),
            (0.273, -0.66, 0.006),
            (0.065, 0.454, 0.009),
            (0.296, 0.693, 0.017),
            (0.374, 0.739, 0.013),
            (-0.048, 0.257, 0.005),
        )
    ):
        begin = arch(start, extent < 0)
        progress = ease(frames, 29 + i % 3, 38 + i % 4)
        progress *= snapped > 0
        y = begin + t * extent * progress
        x = start + 0.012 * np.sin(3 * t + i) * t + 0.012 * y
        half = 0.5 * thick * (0.96 + 0.11 * np.sin(11 * t + i)) * (1.0 - 0.80 * t**12)
        # A narrow column of slipped loops lets the base show through
        # between the paired vertical threads.
        holes.append(
            np.concatenate([point(x - half, y), point(x + half, y)[:, ::-1]], axis=1)
        )
        for k in range(2):
            f = 2 * k - 1
            strand(
                x + f * half + 0.0018 * wave * np.sin(9 * t + k),
                y,
                0.156 if k == 0 else 0.107,
                progress > 0,
            )
    return holes, np.stack(yarn, axis=1), np.column_stack(active), np.array(sizes)
