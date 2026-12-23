# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the opening and strand coverage from a Flexora sheet cache.
Usage: python cover.py FOLDER_WITH_MIZI_TAKE output.png
This operation reads only the physics cache. No model textures are exported.
"""

import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 960, 1200
A = 2


def project(points):
    x, y, z = points.T
    u = 0.5 + np.arctan2(0.095 - x, y - 0.228) / 2.5
    v = (0.29 - z) / 0.13
    return np.column_stack([u * W * A, v * H * A])


def pc2(file):
    data = np.fromfile(file, "<f4", offset=32).reshape(48, -1, 3)
    if not np.isfinite(data).all() or np.abs(data).max() > 1:
        raise ValueError("Expected a stable 48-frame MIZI cache in metres.")
    return data


def bake(folder, output):
    if output.exists():
        raise FileExistsError(output)
    if output.suffix.lower() != ".png":
        raise ValueError("Use a new .png file to store the coverage data.")
    if not (folder / "topology.npz").exists():
        takes = list((folder / "NeDO_Cache").glob("take_*/topology.npz"))
        if len(takes) != 1:
            raise ValueError(
                "Pass one NeDO_Cache/take_* directory with its topology and PC2 files."
            )
        folder = takes[0].parent
    data = np.load(folder / "topology.npz", allow_pickle=False)
    triangles = data["faces"]
    cloth = pc2(folder / "cloth.pc2")
    lines = pc2(folder / "rungs.pc2")
    atlas = Image.new("RGB", (W * 8, H * 6))
    for i in range(48):
        xy = project(cloth[i])
        tri = xy[triangles]
        lo, hi = tri.min(axis=1), tri.max(axis=1)
        visible = (
            (hi[:, 0] - lo[:, 0] < W * A)
            & (hi[:, 0] >= 0)
            & (hi[:, 1] >= 0)
            & (lo[:, 0] < W * A)
            & (lo[:, 1] < H * A)
        )
        gap = Image.new("L", (W * A, H * A), 255)
        raster = ImageDraw.Draw(gap)
        for polygon in tri[visible].reshape(-1, 6).tolist():
            raster.polygon(polygon, fill=0)
        box = gap.getbbox()
        if box and (min(box[:2]) < 16 or box[2] > W * A - 16 or box[3] > H * A - 16):
            raise ValueError(f"Opening at {i + 1} extends beyond mask border: {box}")
        if not box:
            continue
        plain = gap.resize((W, H), Image.Resampling.BOX)
        alive = (data["born"] <= i + 1) & (i + 1 < data["died"])
        active = project(lines[i])[data["rung_edges"][alive]]
        for segment in active.reshape(-1, 4).tolist():
            raster.line(segment, fill=0, width=round(0.00032 * H * A / 0.13))
        opening = gap.resize((W, H), Image.Resampling.BOX)
        area = np.asarray(opening)
        # Use the second channel to pick out the unraveled yarn and its narrow rim.
        # Approximate short-range contact inside the run at 0.18 and 0.48 mm.
        rim = np.asarray(plain.filter(ImageFilter.MaxFilter(5))) - area
        narrow = 255 - np.asarray(opening.filter(ImageFilter.GaussianBlur(1.7)))
        soft = 255 - np.asarray(opening.filter(ImageFilter.GaussianBlur(4.5)))
        shadow = area * (0.69 * narrow + 0.31 * soft) / 255
        edge = np.minimum(255, rim + 1.22 * shadow).astype("uint8")
        tile = Image.merge("RGB", (opening, Image.fromarray(edge), plain))
        atlas.paste(tile, (i % 8 * W, i // 8 * H))
        print(
            "GAP",
            i + 1,
            [int(t / A) for t in box],
            int(np.count_nonzero(area > 128)),
            flush=True,
        )
    atlas.save(output, compress_level=3)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python cover.py FOLDER_WITH_MIZI_TAKE output.png")
    bake(Path(sys.argv[1]), Path(sys.argv[2]))
