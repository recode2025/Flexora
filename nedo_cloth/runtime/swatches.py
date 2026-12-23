"""Small reproducible tension tests for the Blender demo and solver tests."""
import numpy as np


def swatch(fabric, nx=24, ny=32):
    """Return Z-up rest vertices, edges, quads, corner source UVs, pins, weak spot and end pose."""
    net = fabric == "FISHNET"
    if net:
        nx += nx % 2
        ny += ny % 2
    r, c = np.indices((ny + 1, nx + 1))
    used = ((r + c) % 2 == 0) if net else np.ones_like(r, bool)
    ids = np.full(r.shape, -1, np.int32)
    ids[used] = np.arange(used.sum())
    u = (c[used] / nx).astype(np.float32)
    v = (r[used] / ny).astype(np.float32)
    x, z = (u - 0.5) * 0.30, (v - 0.5) * 0.40
    y = 0.002 * np.cos(6 * np.pi * u) * np.sin(2 * np.pi * v)
    rest = np.column_stack((x, y, z)).astype(np.float32)
    edges, faces = [], []
    if net:
        for j in range(ny):
            for i in range(j % 2, nx + 1, 2):
                for k in (i - 1, i + 1):
                    if 0 <= k <= nx:
                        edges.append((ids[j, i], ids[j + 1, k]))
    else:
        for j in range(ny):
            for i in range(nx):
                faces.append((ids[j, i], ids[j, i+1], ids[j+1, i+1], ids[j+1, i]))
    pin = (u == 0) | (u == 1)
    if net:
        # Side knots pull a diamond mesh. Keep its height at the clamps.
        weak = np.exp(-((x / .036)**2 + (z / .08)**2))
        shift = .071
    elif fabric == "STOCKING":
        weak = np.exp(-((x / .013)**2 + (z / .064)**2))
        shift = .040
    else:
        weak = np.exp(-(((x + .19 * z) / .028)**2 + (z / .075)**2))
        shift = .025
    weak[weak < .035] = 0
    pose = rest.copy()
    pose[:, 0] += shift * (2 * u - 1) * (1.0 - 0.16 * (2 * v - 1)**2)
    return (rest, np.asarray(edges, np.int32).reshape(-1, 2),
            np.asarray(faces, np.int32).reshape(-1, 4), np.column_stack((u, v)),
            pin, weak.astype(np.float32), pose)
