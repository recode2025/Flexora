# SPDX-License-Identifier: GPL-3.0-or-later
"""Developed knit pattern shared by the Blender tool and animated shots.

Coordinate origin at the middle of the chord. X is right and Y is up.
All offsets are expressed in units of the current opening width. No file,
pose, unit scale, frame range or Blender dependency is required.
"""

import numpy as np

BARS = ((0.118, 0.049), (0.532, 0.066))


# Static cut envelope, in opening widths. Negative extent points up.
COLUMNS = (
    (-0.412, -1.02, 0.019),
    (-0.342, -1.07, 0.034),
    (0.237, -0.98, 0.021),
    (0.273, -0.66, 0.006),
    (0.065, 0.454, 0.009),
    (0.296, 0.693, 0.017),
    (0.374, 0.739, 0.013),
    (-0.048, 0.257, 0.005),
)


def ease(value, start, end):
    x = np.clip((value - start) / (end - start), 0, 1)
    return x * x * (3 - 2 * x)


def run_history(extension, broken, *, rate=0.14):
    """Approximate stitch release from relative opening, not a clock.

    A strip unravels progressively under sustained extension. Each gathered
    course resists until its threshold is crossed. A slackening pull stops
    propagation, without healing the stitches already released.
    """
    ext = np.asarray(extension, dtype=float).ravel()
    broken = np.asarray(broken).ravel()
    if len(ext) != len(broken) or not np.isfinite(ext).all() or rate <= 0:
        raise ValueError("Provide matching finite samples and a positive rate")
    demand = np.interp(
        ext, [0, 0.27, 0.42, 0.51, 0.65, 0.75, 0.96], [0, 0, 0.077, 0.18, 0.36, 0.54, 1]
    )
    progress = np.zeros(len(ext))
    front = peak = 0.0
    for i, (value, limit) in enumerate(zip(ext, demand)):
        if broken[i] > 0 and value >= peak - 0.008:
            front += min(rate, max(0.0, limit - front))
        peak = max(peak, value) if broken[i] > 0 else 0.0
        progress[i] = front
    return progress


def pattern(height=0.351, offset=-0.265, length=1.425, plies=4):
    """Return the mature openings, yarn paths and diameters in width units."""
    holes, threads, active, diameters = courses(
        [1.0], [7], [14], height=height, offset=offset, length=length, plies=plies
    )
    return ([h[0] for h in holes], threads[0, active[0]], diameters[active[0]] / 36.0)


def courses(
    progress,
    broken,
    intact,
    *,
    height=0.351,
    offset=-0.265,
    length=1.425,
    plies=4,
    bars=BARS,
    tension=0.0,
    shear=0.0,
    live=True,
    spread=None,
):
    """Return polygons, yarns, visibility and nominal diameters for each sample."""
    if not (
        0.05 <= height <= 1
        and -0.45 <= offset <= 0.45
        and 0.1 <= length <= 3
        and 1 <= plies <= 6
    ):
        raise ValueError("Invalid arch height, offset, length or ply count")
    trail, snapped, intact, tension, shear, live = (
        a.reshape(-1, 1)
        for a in np.broadcast_arrays(progress, broken, intact, tension, shear, live)
    )
    live = live.astype(bool)
    if spread is not None:
        if spread.progress.shape != (len(trail), 1 + len(COLUMNS)):
            raise ValueError("Expected one dual-grip solution per frame")
        trail = spread.progress[:, :1]
    count = int(plies)
    breach = 0.10 + 0.90 * ease(snapped, 0, 7)
    reach = length * trail
    holes, yarn, active, sizes = [], [], [], []
    t = np.linspace(0, 1, 13)[None, :]
    wave = np.sin(t * np.pi)

    def point(x, y):
        # Keep the distal loops anchored while the lip moves laterally.
        bend = shear * (1 - np.exp(-((y / 0.52) ** 2)))
        x, y = np.broadcast_arrays(x + bend, y + 0 * bend)
        return np.stack((x, -y), axis=-1)

    def strand(x, y, mm, when=live):
        yarn.append(point(x + 0 * t, y + 0 * t))
        active.append((live & when).ravel())
        sizes.append(mm)

    def arch(x, upper):
        half = np.sqrt(np.maximum(0, 1 - (2 * x) ** 2))
        if upper:
            return -height * breach * half * (1 - 0.065 * x + 0.016 * np.sin(15 * x))
        return 0.163 * half * (1 - 0.19 * x + 0.026 * np.sin(24 * x))

    a = np.linspace(-np.pi / 2, np.pi / 2, 121)[None, :]
    x = 0.5 * np.sin(a)
    holes.append(
        np.concatenate([point(x, arch(x, True)), point(-x, arch(-x, False))], axis=1)
    )
    # Form the rolled hem as a continuous curve at the moment of failure.
    # Sampling only part of the rim would leave a floating end in midair.

    # Gather the upper courses into the arch instead of leaving a second fan.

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
        x = offset + 0.030 * d + 0.009 * np.sin(5 * d) - 0.021 * ease(d, 0.54, 0.63)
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
        # Neighbouring columns ladder at different rates. Converge into
        # the still attached stitches at the advancing end of the run.
        tip = ease(d - reach, -0.17, 0)
        half = half * (1.0 - 0.85 * tip) * (1.0 + 0.12 * tension * np.exp(-d * 4))
        edge = 0.011 * v * (1 - ease(d, 0.0, 0.55)) + 0.012 * tip * v
        return x + v * half, 0.119 + d + edge

    d = reach * np.linspace(0, 1, 111)[None, :]
    left, right = strip(-1, d), strip(1, d)
    if spread is not None:
        right = tuple(np.where(trail > 0, b, a) for a, b in zip(left, right))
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
        d = reach + t * (0.042 - 0.018 * s)
        x, y = strip(s * (1 - 0.39 * t), d)
        for k in range(3):
            strand(
                x + 0.005 * k + 0.004 * wave * np.sin(9 * t + s),
                y + 0.008 * k * t,
                0.113,
                reach > 0.18,
            )
    for i in range(int(np.ceil(length * 61))):
        d = (i + 1.1 + 0.15 * np.sin(i * 4.75)) / 61
        x, y = strip(2 * t - 1, d)
        y += (
            0.005 * (1 - tension)
            + 0.0036 * np.cos(i * 3.51)
            + 0.0028 * np.sin(5 * t + 0.88 * i)
        ) * wave
        strand(x, y, 0.110 + 0.034 * np.sin(i * 3.57) + 0.042 * (i % 5 == 1), reach > d)
    for i, (start, depth) in enumerate(bars):
        for k in range(13):
            d = start + depth * (k / 12) + 0.009 * t
            x, y = strip(2.26 * t - 1.13, d)
            strand(
                x,
                y + 0.005 * wave * np.sin(t * 5 + i + k * 0.5),
                0.21 if k % 3 else 0.157,
                reach > start + depth * k / 12,
            )
    # Short, incomplete columns alongside the full ladder. These give way at
    # different heights. Do not mirror them on the opposite side of the run.
    for i, (start, extent, thick) in enumerate(COLUMNS):
        begin = arch(start, extent < 0)
        if spread is None:
            progress = ease(trail, (i % 4) * 0.056, 0.61 + (i % 3) * 0.14)
        else:
            progress = spread.progress[:, i + 1, None]
        y = begin + t * extent * progress
        x = (
            start
            + 0.012 * np.sin(3 * t + i) * t
            + 0.012 * y
            + 0.004 * wave * np.sin(t * 15 + i)
        )
        half = 0.5 * thick * (0.96 + 0.11 * np.sin(11 * t + i)) * (1.0 - 0.80 * t**12)
        if spread is not None:
            # The free rails fan towards the loaded grip but merge back
            # into unbroken knit at the instantaneously exposed stitch.
            loads = spread.loads[:, i + 1, None]
            pull = np.clip(loads / 0.038, 0, 1.2)
            direction = np.sign(start)
            rows = abs(extent) * progress * t * 32
            x = start + 0.012 * y + 0.005 * np.sin(3 * t + i) * progress
            arc = progress**0.75 * t * (1 - t)
            x += direction * arc * (0.075 + 0.120 * pull)
            x += wave * np.sin(rows * 1.71 + i) * 0.0018
            half = half * (progress > 0) * (0.62 + 0.62 * pull)
            half *= (1 - 0.90 * t**3) * (1 + 0.14 * np.sin(rows * 3.9 + i))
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
        if spread is not None and thick > 0.012:
            # Unlocked crowns leave small, slack bridges inside the wider
            # slits. Attach both ends to the very same deformed rails.
            for j in range(1, spread.rows[i + 1], 2):
                steps = progress * spread.rows[i + 1]
                index = (j - 0.35) / np.maximum(1, steps)
                u = np.minimum(index, 0.999) * 12
                a = u.astype(int)

                def at(values):
                    row = np.arange(len(values))[:, None]
                    return (a + 1 - u) * values[row, a] + (u - a) * values[row, a + 1]

                strand(
                    at(x) + at(half) * (2 * t - 1),
                    at(y) + 0.006 * wave * (1.1 - pull * 0.6),
                    0.069,
                    steps >= j,
                )
    return holes, np.stack(yarn, axis=1), np.column_stack(active), np.array(sizes)
