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
    # circumferential and longitudinal extension after the spreaders withdraw.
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
    # Track material, not the moving silhouette or the art-directed fold.
    # A positive chart X points to screen right in this shot.
    raw = np.fromfile(folder / "cloth.pc2", "<f4", offset=32).reshape(48, -1, 3)
    x, y, z = raw[0].T
    tracks = []
    for side in (1, -1):
        core = (np.hypot(x - 0.095 - side * 0.010, z - 0.224) < 0.0045) & (y > 0.234)
        if not core.any():
            raise ValueError("Expected both MIZI grip patches in the NeDO bake.")
        path = raw[:, core].mean(axis=1)
        tracks.append((path - path[8])[:, [0, 2, 1]] * [-1, 1, 1])
    data["grips"] = np.stack(tracks, axis=1)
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
