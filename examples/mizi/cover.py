# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the opening and strand coverage from a Flexora sheet cache.
Usage: python cover.py FOLDER_WITH_MIZI_TAKE output.png
This operation reads only the physics cache. No model textures are exported.
"""

import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from fit import take
from ladder import layout

W, H = 960, 1200
A = 2


def project(points):
    x, y, z = points.T
    u = 0.5 + np.arctan2(0.095 - x, y - 0.228) / 2.5
    v = (0.29 - z) / 0.13
    return np.column_stack([u * W * A, v * H * A])


def aperture_area(boundary):
    """Projected area of just the arch, excluding dropped columns and yarn."""
    angles = np.arctan2(0.095 - boundary[..., 0], boundary[..., 1] - 0.228)
    u = (angles - angles[:, :1]) * (W / 2.5)
    v = (boundary[..., 2] - boundary[:, :1, 2]) * (H / 0.13)
    return 0.5 * abs(
        np.sum(u * np.roll(v, 1, axis=1) - v * np.roll(u, 1, axis=1), axis=1)
    )


def bake(folder, output):
    if output.exists():
        raise FileExistsError(output)
    if output.suffix.lower() != ".png":
        raise ValueError("Use a new .png file to store the coverage data.")
    data, _, lines = take(folder)
    holes, curves, active, widths = layout(data, lines)
    areas = aperture_area(holes[0])
    atlas = Image.new("RGB", (W * 8, H * 6))
    for i in range(48):
        if i + 1 < min(data["born"]):
            continue
        gap = Image.new("L", (W * A, H * A), 0)
        raster = ImageDraw.Draw(gap)
        for curve in holes:
            pts = project(curve[i])
            if np.ptp(pts[:, 0]) > 0.1:
                raster.polygon(pts.ravel().tolist(), fill=255)
        box = gap.getbbox()
        if box and (min(box[:2]) < 16 or box[2] > W * A - 16 or box[3] > H * A - 16):
            raise ValueError(f"Opening at {i + 1} extends beyond mask border: {box}")
        if not box:
            continue
        plain = gap.resize((W, H), Image.Resampling.BOX)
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
        # Cast a soft shadow a few tenths of a millimetre inside the cut.
        # The heavier rolled lip sits farther from the skin than the wisps.
        cast = np.roll(
            255 - np.asarray(plain.filter(ImageFilter.GaussianBlur(3.1))),
            (4, 2),
            (0, 1),
        )
        shade = 0.75 * shadow + 0.84 * cast * (area / 255.0)
        edge = np.minimum(255, rim + shade).astype("uint8")
        # Longitudinal runs outside the opening compact the source knit.
        rib = Image.new("L", (W * A, H * A), 0)
        draw = ImageDraw.Draw(rib)
        for j in visible:
            pts = project(curves[i, j])
            draw.line(
                pts.ravel().tolist(),
                fill=min(255, round(2000 * widths[j])),
                width=max(1, round(widths[j] * 2.2 * 0.001 * H * A / 0.13)),
                joint="curve",
            )
        rib = rib.resize((W, H), Image.Resampling.BOX)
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
            f"Main aperture peak at frame {areas.argmax() + 1}, last six frames retain {retained:.1%}."
        )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python cover.py FOLDER_WITH_MIZI_TAKE output.png")
    bake(Path(sys.argv[1]), Path(sys.argv[2]))
