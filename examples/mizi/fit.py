# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading the MIZI shot cache, shared by the atlas and the 3D insert."""

import numpy as np

# Art direction for this shot only. Both the solver cache and the rig stay intact.
HOLD_FRAME = 31
SET = 0.70


def ease(frame, start, end):
    x = np.clip((frame - start) / (end - start), 0, 1)
    return x * x * (3 - 2 * x)


def polar(points):
    x, y, z = np.moveaxis(points, -1, 0)
    return np.arctan2(0.095 - x, y - 0.228), np.hypot(0.095 - x, y - 0.228), z


def cartesian(theta, radius, z):
    return np.stack(
        (0.095 - radius * np.sin(theta), 0.228 + radius * np.cos(theta), z), axis=-1
    )


def read_cache(file):
    if not 0 <= SET <= 1 or not 1 <= HOLD_FRAME < 39:
        raise ValueError("Use SET between 0 and 1 and a hold frame before 39.")
    data = np.fromfile(file, "<f4", offset=32).reshape(48, -1, 3)
    if not np.isfinite(data).all() or np.abs(data).max() > 1:
        raise ValueError("Expected a stable 48-frame MIZI cache in metres.")
    # Leave the radius free to fall back against the calf. Keep part of the
    # circumferential and longitudinal extension after the hands let go.
    theta, radius, z = polar(data[HOLD_FRAME - 1 :])
    delta = theta - theta[0]
    theta -= SET * np.arctan2(np.sin(delta), np.cos(delta))
    z += SET * (z[0] - z)
    data[HOLD_FRAME - 1 :] = cartesian(theta, radius, z)
    return contour(data)


def contour(points):
    """Round out the mouth and neck down the run along the stocking.

    A local stretch in the circumferential coordinate only. Apply the same
    smooth map to the split sheet and the cached filaments, including anchors.
    It is an art control for this close-up, never a change to the solver.
    """
    theta, r, z = polar(points)
    f = np.arange(1, 49)[:, None]
    spread = ease(f, 18, 28)
    relax = ease(f, 31, 38)
    lateral = theta + 0.062 + 0.003 * np.sin((z - 0.224) * 200)
    dz = z - 0.2258 - lateral * 0.005
    mouth = np.exp(-((dz / 0.0108) ** 2))
    waist = ease(abs(dz), 0.006, 0.016) * (1 - ease(abs(dz), 0.034, 0.05))
    outer = 1 - ease(abs(lateral), 0.32, 0.94)
    # At the sides of the opening, let the intact knit take up the tension.
    correction = mouth * (0.15 + 0.21 * relax) - waist * (
        0.47 + 0.10 * relax + 0.10 * np.sign(dz)
    )
    theta += lateral * outer * spread * correction
    theta += (
        outer
        * spread
        * (
            0.024 * np.sin((z - 0.224) * 102)
            - 0.061 * np.exp(-(((z - 0.216) / 0.012) ** 2))
        )
    )
    return cartesian(theta, r, z).astype("f")


def take(folder):
    if not (folder / "topology.npz").exists():
        takes = list((folder / "NeDO_Cache").glob("take_*/topology.npz"))
        if len(takes) != 1:
            raise ValueError("Pass a single NeDO_Cache/take_* directory.")
        folder = takes[0].parent
    with np.load(folder / "topology.npz", allow_pickle=False) as stored:
        data = dict(stored)
    cloth = read_cache(folder / "cloth.pc2")
    count = int(data.get("rung_fiber_count", 1))
    if count > 1:
        lines = read_cache(folder / "rung_fibers.pc2").reshape(48, -1, count, 13, 3)
    else:
        edges = data["rung_edges"].reshape(-1, 12, 2)
        chain = np.column_stack((edges[:, 0, 0], edges[:, :, 1]))
        lines = read_cache(folder / "rungs.pc2")[:, chain, None, :].transpose(
            0, 1, 3, 2, 4
        )
    if lines.shape[1] * 12 != len(data["born"]):
        raise ValueError("Expected the MIZI preset with twelve segments per thread.")
    return data, cloth, lines


def fibers(data, lines):
    """Combine the cache's surviving fans with fine infill and released ends.

    Preserve the lifetime of each bridge. The fine infill exists only between
    two adjacent, still attached rows. Short curls are tied to individual ends.
    All paths have 13 samples for both the angular map and the 3D version.
    """
    _, n, count, _, _ = lines.shape
    f = np.arange(1, 49)[:, None]
    live = (data["born"][::12] <= f) & (f < data["died"][::12])
    z = lines[0, :, 0, 0, 2]
    order = np.argsort(z)
    # Align each row from one lip to the other, irrespective of bond order.
    descending = lines[30, :, 0, 0, 0] < lines[30, :, 0, -1, 0]
    lines = lines.copy()
    lines[:, descending] = lines[:, descending, :, ::-1]
    center = lines.mean(axis=2)
    t = np.linspace(0, 1, 13)
    phase = np.arange(n)[:, None] * 2.4
    length = np.linalg.norm(center[:, :, 0] - center[:, :, -1], axis=-1)
    fall = ease(f, HOLD_FRAME, 39)
    bow = np.sin(np.pi * t) * (
        0.026 + 0.021 * np.cos(phase) + 0.014 * np.sin(phase + 7 * t)
    )
    bend = length[:, :, None] * (0.12 + fall[:, :, None]) * bow
    lines[..., 2] -= bend[:, :, None]
    center[..., 2] -= bend
    a, b = order[:-1], order[1:]
    intact = live[:, a] & live[:, b] & (np.diff(z[order]) < 0.005)
    # A few finer loops resolve each coarse simulation interval.
    fine = np.array([0.21, 0.36, 0.52, 0.68, 0.81], dtype="f")[
        None, None, :, None, None
    ]
    mesh = center[:, a, None] * (1 - fine) + center[:, b, None] * fine
    mesh[..., 2] += (
        np.sin(np.pi * t) * 0.0001 * np.sin(phase[:-1, None] + 3 * t + fine[..., 0] * 7)
    )
    # Frayed ends curl back towards the lip. Do not connect across a broken row.
    tip = center[:, :, [0, -1]]
    ends = np.repeat(tip[:, :, :, None, :], 13, axis=3)
    radial = t[None, None, None, :]
    side = np.array([1, -1])[None, None, :, None]
    twist = (np.arange(n)[None, :, None, None] + side) * 2.37
    opened = ease(f - data["died"][::12], -1, 2)[:, :, None, None]
    size = (0.00107 + 0.00092 * np.sin(twist)) * opened
    ends[..., 0] -= side * size * (np.sin(radial * 2.4) + 0.22 * radial)
    ends[..., 2] += size * (radial * np.sin(twist * 2.2) + 0.46 * np.sin(radial * 5))
    broken = f >= data["died"][::12]
    widths = np.resize([0.152, 0.095, 0.068, 0.143], n * count)
    paths = np.concatenate(
        [ar.reshape(48, -1, 13, 3) for ar in (lines, mesh, ends)], axis=1
    )
    alive = np.column_stack(
        (live.repeat(count, 1), intact.repeat(mesh.shape[2], 1), broken.repeat(2, 1))
    )
    sizes = np.r_[
        widths, np.full((n - 1) * mesh.shape[2], 0.057), np.full(n * 2, 0.084)
    ]
    # Doubled borders where the last intact loops carry the released rows.
    # Sample the two lips separately so they can never bridge the open mouth.
    start = center[:, a][:, :, [0, -1]]
    end = center[:, b][:, :, [0, -1]]
    rim = (
        start[:, :, :, None, :] * (1 - t[None, :, None])
        + end[:, :, :, None, :] * t[None, :, None]
    )
    rim[..., 2] += 0.00009 * np.sin(np.pi * t) * np.sin(t * 18 + twist[:, :-1])
    rim_live = (
        (data["born"][a * 12] <= f)
        & (data["born"][b * 12] <= f)
        & (np.diff(z[order]) < 0.005)
    )
    paths = np.concatenate((paths, rim.reshape(48, -1, 13, 3)), axis=1)
    alive = np.column_stack((alive, rim_live.repeat(2, 1)))
    sizes = np.r_[sizes, np.resize([0.18, 0.135, 0.17, 0.21], len(a) * 2)]
    return paths, alive, sizes
