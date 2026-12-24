# Flexora user guide

[简体中文](Home-zh.md)

Start with the [two-dowel swatch for Flexora 1.9.0](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend). Open it in Blender 4.5 or 5.2 and press **Space**. Watch the narrow runs above and below the opening. Some stop after a few stitches. Others keep growing while the dowels hold still. When the dowels withdraw, the dropped stitches stay open. Playback works without the add-on.

[![Frame 28 of the MIZI shot. Two rounded beech dowels stretch the knit on either side of the opening.](../docs/media/mizi-spread.png)](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=28)

[Watch the full shot](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0) · [Download the MP4](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4) · [Watch the second pull](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0) · [Try a rim pull](Arch-tear.md) · [Recreate the MIZI shot](WhiteStocking-MIZI.md)

[Install Flexora 1.10.0](https://github.com/recode2025/Flexora/releases/tag/v1.10.0) · [Older samples and full toolkit](https://github.com/recode2025/Flexora/releases/tag/v1.5.0) · [Source code](https://github.com/recode2025/Flexora)

**First install.** On [Windows 10 or 11 x64](First-bake.md), install the matching ZIP. Press **N** in the 3D Viewport and click **Flexora → Install Runtime**. Flexora handles Python setup. Only full NeDO bakes require an NVIDIA GPU with compute capability 8.0 or higher and a driver supporting CUDA 13.0 or later.

## What would you like to do?

| Goal | Start here |
| --- | --- |
| Spread a tear with two grips and control the length of each run | [Two dowels and a rim pull](Arch-tear.md), section 6. Keyframe both grips, bake and read the reaction forces and the number of dropped stitches per column. |
| Hook a fingertip under the rim of a hole | [Practice on a plane](Arch-tear.md), sections 1–5. Place the opening, animate the fingertip and attach it to a finger bone. |
| Bake a knit for the first time | [Your first bake](First-bake.md) walks through installation, a 36 × 48 swatch with animated gloves and playback. |
| Make a hand pull a small patch of an animated garment | [Panel and shortcuts](Panel.md) covers pins, grip weights, keyframes and caches. |
| Pick a model for stretching, runs, broken plies or layers | [Simulation recipes](Recipes.md) explains which mesh to use, which settings to change and how to check the result. |
| Recreate the opening shot | [WhiteStocking_MIZI walkthrough](WhiteStocking-MIZI.md) covers the two-dowel spread in frames 1–48 and the rim pull in frames 49–96, including how to keep the original weave and the threads across the hole. |
| Find a missing button, fix intersections or move a cache | [Troubleshooting](Troubleshooting.md) starts with what you see in Blender. |

## Inspect a finished shot

Jump to five points in the MIZI player. Watch the knit [lift away from the leg](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=16), [open between the dowels](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=28) and [settle after release](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=48). Then inspect [the second pull](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=76) and [the final opening](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=96). Reproducing that shot requires your own copy of the same MIZI model. For a separate garment mesh, start with **Create Arch Tear**.

You can play a baked result without an NVIDIA GPU. Download the [two-layer scene from 1.5.0](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip) and extract the entire folder. Keep `NeDO_Cache` beside the `.blend` file. Open the file, go to frame **16** and zoom in on a broken end in the net. Press **Right Arrow** to compare the next frame.

To simulate forces, tears and collisions across a whole garment, follow [the runtime setup](First-bake.md). Change one setting per bake and keep each result. Switching between the objects lets you see whether the change affects when the tear starts, where it travels or how much yarn survives.
