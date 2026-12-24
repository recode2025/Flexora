# SPDX-License-Identifier: GPL-3.0-or-later
"""Map a force-coupled local knit onto the animated stocking's upper lip."""

import numpy as np

from fit import cartesian, ease, polar
from nedo_cloth.hook_physics import simulate

START, LAST = 49, 96
WIDTH = 0.0365
FRAMES = np.arange(START, LAST + 1)


def pull(delta=None):
    # x along the arch, y up from the chord, z out from the knit. The target
    # is the pad surface (mm). Keep the approach out of the solve until the
    # rod has passed through the opening. Only these controls are authored.
    poses = np.array(
        [
            (49, 1.1, 3, 15),
            (56, 0.6, 3.4, 15),
            (59, -3, 5, 14.5),
            (62, -7, 7.5, 14.0),
            (65, -9.8, 9.5, 15.5),
            (69, -10.1, 12.8, 19.5),
            (73, -9.0, 14.0, 23.5),
            (76, -7.0, 15.6, 25.0),
            (79, -5.5, 15.2, 22.0),
            (83, -3.8, 12, 17.0),
            (87, 0.3, 4, 15.0),
            (96, 1.1, 3, 15.0),
        ]
    )
    target = (
        np.array([np.interp(FRAMES, poses[:, 0], c) for c in poses[:, 1:].T]).T * 0.001
    )
    if delta is not None:
        target += delta
    engaged = ease(FRAMES, 58, 64) * (1 - ease(FRAMES, 80, 86))
    result = simulate(
        target, width=WIDTH, radius=0.0068, strength=1.55, fps=12, engage=engaged
    )
    return target, result


def slide(xyz, result, arc, lip, surface):
    """Move texture-bearing vertices and thread tubes to surviving stitches.

    Keep the original projection on the calf. Translate the edge in developed
    coordinates and sample a new radius on the posed leg at the destination.
    The rod's contact modifier adds the out-of-plane deflection afterwards.
    """
    a, r, h = polar(xyz)
    grid_a, grid_z, grid_r = surface
    arc_center = (arc[-1] + arc[0]) * 0.5
    x = (a - arc_center) / (arc[-1] - arc[0]) * WIDTH
    y = np.maximum(0.0, h - np.interp(a, arc, lip))
    cols = result.rest[0, :, 0]
    pitch = np.diff(result.rest[:2, 0, 1])[0]
    # Keep the far edge of this inset fixed, despite a moving tear front.
    weight = (1 - ease(y, 0.0, 0.026)) * (1 - ease(abs(x) / WIDTH, 0.38, 0.49))

    def radius(angle, level):
        i = np.clip(np.searchsorted(grid_a, angle) - 1, 0, len(grid_a) - 2)
        u = np.clip((angle - grid_a[i]) / (grid_a[i + 1] - grid_a[i]), 0, 1)
        low = (1 - u) * grid_z[0, i] + u * grid_z[0, i + 1]
        t = np.clip((level - low) / (grid_z[-1, 0] - low), 0.0, 1.0) * (len(grid_z) - 1)
        j = np.minimum(t.astype(int), len(grid_z) - 2)
        v = t - j
        return (1 - v) * ((1 - u) * grid_r[j, i] + u * grid_r[j, i + 1]) + v * (
            (1 - u) * grid_r[j + 1, i] + u * grid_r[j + 1, i + 1]
        )

    base = radius(a, h)
    for points, broken in zip(result.positions, result.broken):
        row = np.minimum(len(points) - 1, np.sum(broken, axis=0))
        ids = np.arange(len(cols))
        motion = points[row, ids] - result.rest[row, ids]
        # Smooth over adjacent yarns without averaging across the whole hole.
        depth = np.convolve(row * pitch, [0.09, 0.22, 0.38, 0.22, 0.09], mode="same")
        rise = depth + np.clip(motion[:, 1], -0.002, 0.004) * 0.52
        slip = np.clip(motion[:, 0], -0.004, 0.004) * 0.50
        moved_a = a + np.interp(x, cols, slip) * weight / 0.037
        moved_z = h + np.interp(x, cols, rise) * weight
        yield cartesian(moved_a, r + radius(moved_a, moved_z) - base, moved_z)


def fringe(path, count, result, frame, slots=None):
    """Leave open U-shaped loops at the released crowns on the rolled edge."""
    edge = path[: count * 6].reshape(count, 6, 3).mean(axis=1)
    a, r, h = polar(edge)
    cols = np.flatnonzero(result.broken[-1].any(axis=0))
    if slots is not None:
        # A saved shot has a fixed number of decorative tube rings. Keep
        # the physical stitch map at full resolution when the motion changes.
        if len(cols) > slots:
            cols = cols[np.round(np.linspace(0, len(cols) - 1, slots)).astype(int)]
        cols = np.pad(cols, (0, slots - len(cols)))
    row = result.broken[frame].sum(axis=0)[cols, None]
    u = np.linspace(0.0, 1.0, 17)
    phase = cols[:, None] * 2.17
    # Both ends stay on the current lip. The middle hangs into the opening
    # with a different length for each column and newly released course.
    free = np.sin(np.pi * u) ** 0.72
    x = (
        cols[:, None]
        + (0.76 + 0.25 * np.cos(phase)) * (u - 0.5)
        + (0.48 * np.sin(phase) - 0.32) * free
    ) / (result.rest.shape[1] - 1)
    angle = a[0] + (a[-1] - a[0]) * x
    sag = (
        0.34 + 0.34 * np.sin(phase) + 0.26 * np.cos(2.8 * phase) + 0.068 * row
    ) * 0.001
    length = np.minimum(row, 1.0) * sag
    z = np.interp(angle, a, h) - free * length
    rad = np.interp(angle, a, r) + free * length * 0.23
    line = cartesian(angle, rad, z)
    tangent = np.gradient(line, axis=1)
    side = np.cross(tangent, [0.0, 1.0, 0.0])
    side /= np.maximum(1.0e-12, np.linalg.norm(side, axis=-1, keepdims=True))
    normal = np.cross(side, tangent)
    normal /= np.maximum(1.0e-12, np.linalg.norm(normal, axis=-1, keepdims=True))
    theta = np.arange(5) * 2 * np.pi / 5
    ring = (
        side[:, :, None] * np.cos(theta)[:, None]
        + normal[:, :, None] * np.sin(theta)[:, None]
    )
    size = (row > 0) * (0.000039 + 0.000013 * np.sin(phase))
    tubes = line[:, :, None] + ring * size[:, :, None, None]
    return tubes
