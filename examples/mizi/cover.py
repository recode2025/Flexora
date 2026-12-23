# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the opening and strand coverage from a Flexora sheet cache.
Usage: python cover.py FOLDER_WITH_MIZI_TAKE output.png
This operation reads only the physics cache. No model textures are exported.
"""

import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from fit import fibers, take

W, H = 960, 1200
A = 2


def project(points):
    x, y, z = points.T
    u = 0.5 + np.arctan2(0.095 - x, y - 0.228) / 2.5
    v = (0.29 - z) / 0.13
    return np.column_stack([u * W * A, v * H * A])


def bake(folder, output):
    if output.exists():
        raise FileExistsError(output)
    if output.suffix.lower() != ".png":
        raise ValueError("Use a new .png file to store the coverage data.")
    data, cloth, lines = take(folder)
    triangles = data["faces"]
    curves, active, widths = fibers(data, lines)
    areas = np.zeros(48)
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
        areas[i] = np.asarray(plain).sum() / 255.0
        # Draw the smallest loops first, then the thicker strands on top.
        visible = np.flatnonzero(active[i])
        for j in visible[np.argsort(widths[visible])]:
            pts = project(curves[i, j])
            strength = min(1.0, widths[j] / 0.075)
            raster.line(
                pts.ravel().tolist(),
                fill=round(255 * (1 - strength)),
                width=max(1, round(widths[j] * 0.001 * H * A / 0.13)),
                joint="curve",
            )
        opening = gap.resize((W, H), Image.Resampling.BOX)
        area = np.minimum(np.asarray(plain), np.asarray(opening))
        opening = Image.fromarray(area)
        # Use the second channel to pick out the unraveled yarn and its narrow rim.
        # Approximate short-range contact inside the run at 0.18 and 0.48 mm.
        rim = np.asarray(plain.filter(ImageFilter.MaxFilter(5))) - area
        narrow = 255 - np.asarray(opening.filter(ImageFilter.GaussianBlur(1.7)))
        soft = 255 - np.asarray(opening.filter(ImageFilter.GaussianBlur(4.5)))
        shadow = area * (0.69 * narrow + 0.31 * soft) / 255
        edge = np.minimum(255, rim + 1.22 * shadow).astype("uint8")
        # Fine longitudinal runs follow the loaded sides of the split.
        # Interpolate on *current* edge positions so the wales move with it.
        rib = Image.new("L", (W, H), 0)
        draw = ImageDraw.Draw(rib)
        born = data["born"][::12] <= i + 1
        points = lines[i, born, 0][:, [0, -1]].reshape(-1, 3)
        xy = project(points).reshape(-1, 2, 2) / A
        if len(xy) > 2:
            xy = xy[np.argsort(xy[:, :, 1].mean(axis=1))]
            for side in (-1, 1):
                indices = np.argmax(side * xy[:, :, 0], axis=1)
                arc = xy[np.arange(len(xy)), indices]
                center = xy.mean(axis=1)
                for _ in range(3):
                    arc[1:-1] = 0.25 * arc[:-2] + 0.5 * arc[1:-1] + 0.25 * arc[2:]
                steps = np.linspace(0, len(arc) - 1, len(arc) * 8)
                t = steps / (len(arc) - 1)
                knots = np.arange(len(arc))
                base = np.interp(steps, knots, arc[:, 0])
                heights = np.interp(steps, knots, arc[:, 1])
                for k, off in enumerate((1.5, 3, 7, 13, 29, 32, 55, 67, 71, 102, 105)):
                    # The tracks immediately at the edge are packed. Those
                    # farther out are stretched over separate stitch columns.
                    bias = side * (off + 1.6 * np.sin(k + t * 11))
                    drift = (np.interp(steps, knots, center[:, 0]) - base) * min(
                        0.42, off * 0.003
                    )
                    path = np.c_[base + bias + drift, heights]
                    sel = (t > 0.017 * k * (1.1 + 0.75 * np.sin(k + side))) & (
                        t < 1 - 0.011 * k * (1 + np.cos(k - side))
                    )
                    if sel.sum() > 1:
                        draw.line(
                            path[sel].ravel().tolist(),
                            fill=(
                                255,
                                184,
                                194,
                                242,
                                214,
                                152,
                                192,
                                122,
                                172,
                                140,
                                112,
                            )[k],
                            width=3 if k in (0, 3, 4, 6) else 2,
                            joint="curve",
                        )
        edge = np.maximum(edge, np.minimum(255 - np.asarray(plain), np.asarray(rib)))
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
    if areas.max():
        retained = areas[-6:].mean() / areas.max()
        print(
            f"Projected opening peak at frame {areas.argmax() + 1}, last six frames retain {retained:.1%}."
        )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python cover.py FOLDER_WITH_MIZI_TAKE output.png")
    bake(Path(sys.argv[1]), Path(sys.argv[2]))
