# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading the MIZI shot cache, shared by the atlas and the 3D insert."""

import numpy as np

# Art direction for this shot only. Both the solver cache and the rig stay intact.
HOLD_FRAME = 31
SET = 0.70
YARN_DIAMETERS_MM = (0.18, 0.26, 0.32, 0.21, 0.23)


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
    return data


def take(folder):
    if not (folder / "topology.npz").exists():
        takes = list((folder / "NeDO_Cache").glob("take_*/topology.npz"))
        if len(takes) != 1:
            raise ValueError("Pass a single NeDO_Cache/take_* directory.")
        folder = takes[0].parent
    with np.load(folder / "topology.npz", allow_pickle=False) as stored:
        data = dict(stored)
    cloth = read_cache(folder / "cloth.pc2")
    lines = read_cache(folder / "rungs.pc2")
    # This preset builds twelve connected edges per yarn, sharing end points.
    # Ease the interiors into shallow, uneven arcs as tension falls. The first
    # and last points always retain their positions on the two torn edges.
    edges = data["rung_edges"].reshape(-1, 12, 2)
    if not len(edges) or not np.array_equal(edges[:, :-1, 1], edges[:, 1:, 0]):
        raise ValueError("Expected 12-segment runs in this MIZI take.")
    t = np.linspace(0, 1, 13)[1:-1]
    phase = np.arange(len(edges))[:, None] * 2.4
    length = np.linalg.norm(
        lines[:, edges[:, 0, 0]] - lines[:, edges[:, -1, 1]], axis=-1
    )
    fall = ease(np.arange(1, 49), HOLD_FRAME, 39)[:, None, None]
    bow = np.sin(np.pi * t) * (
        0.078 + 0.071 * np.cos(phase) + 0.048 * np.sin(phase + 7 * t)
    )
    lines[:, edges[:, :-1, 1], 2] -= (
        np.minimum(0.029, length[:, :, None]) * (0.12 + fall) * bow
    )
    return data, cloth, lines
