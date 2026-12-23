# Flexora

**[Try the interactive demo](https://recode2025.github.io/Flexora/)** · [Download v1.2.0](https://github.com/recode2025/Flexora/releases/tag/v1.2.0) · [中文安装与使用指南](README_zh.md)

**Flexora is an open-source Blender add-on for cloth tearing.** Paint where a tear should start, animate a grip and pull the fabric apart. Flexora simulates the motion with [NeDO](https://github.com/zhojyu/nedo) and bakes the result into your scene. You can scrub, reverse and render the animation without the add-on or CUDA.

[![Gloved hands pulling apart knitted loops on the left and diamond mesh on the right](assets/flexora.gif)](https://recode2025.github.io/Flexora/)

*Which breaks first, the knit or the net? [Pause at frame 15](https://recode2025.github.io/Flexora/?scene=knit&lang=en&frame=15) and step forward one frame to compare. [Download the slow-motion clip](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Stitches.mp4).*

## Features

Flexora uses the solver and original `2026-12-05.pt` weights from [NeDO at `7fdfb8c`](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933). As NeDO moves the fabric, Flexora uses local strain and material settings to decide where it breaks and updates the mesh as the tear spreads.

| Task | NeDO already provides | Flexora adds |
| --- | --- | --- |
| Work in Blender | Run a scene from a configuration file and [export the simulation to Blender](render_blender.py). | Select an animated mesh, set up grips and colliders, then bake to a new object. Keep the source mesh for another take. |
| Tear woven fabric | Triangles stretch and bend under load. | Paint a weak region and tune the stretch threshold, fatigue and grain direction. [Cracks split shared edges](nedo_cloth/runtime/fracture.py) and preserve the faces on both sides. |
| Unravel knitwear | [Seam constraints](nedo/energy/stitch.py) join garment panels. | Turn a regular quad mesh into [interlocking yarn loops](nedo_cloth/runtime/stitches.py). A yarn can break and neighboring loops can slip free. A lighter surface mode leaves cross threads across a run. |
| Break a net | Mesh edges connect the triangles of a cloth surface. | Use an edge-only mesh or generate a diamond net from quads. Each [strand](nedo_cloth/runtime/yarns.py) can snap into two free ends that move independently. |
| Animate hands | Pins, moving attachment targets, friction and collision handling. | [One or two grips](nedo_cloth/runtime/grasp.py) can tighten, slip and release. [Finger capsules](nedo_cloth/runtime/fingers.py) follow bones or animated objects and work independently of the grips. |
| Replay a tear | The Blender exporter writes fixed-size PC2 point caches. | The [cache writer](nedo_cloth/runtime/cache.py) fills in earlier positions for vertices created by a tear. Scrub backward through a split or render between frames. |

## Try the baked scenes

Download the [five sample projects](https://github.com/recode2025/Flexora/releases/download/v1.2.0/Flexora-1.2.0-Samples.zip) and extract the whole archive. Open `NeDO_Stitches/NeDO_Stitches.blend` and play frames 1–48. Keep each `NeDO_Cache` folder beside its `.blend` file.

| Frame 1 · Interlocked loops | Frame 18 · Broken yarn near the fingertips |
| --- | --- |
| ![Intact rows of knitted loops](assets/NeDO_Stitches/NeDO_Loops.png) | ![Loose yarn ends and stretched loops beside the glove](assets/NeDO_Stitches/NeDO_Rupture.png) |

In this bake, the first yarn breaks on **frame 15** and the first fishnet strand snaps on **frame 16**. The knit has 11 yarn breaks and 27 released interlocks over the full clip. A single break can release several interlocks, and neighboring loops can come loose while their yarn stays intact.

Compare [three fabrics under tension](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Preview.mp4) with a [two-handed pull](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Grip.mp4).

The [full bundle](https://github.com/recode2025/Flexora/releases/download/v1.2.0/Flexora-1.2.0-Bundle.zip) also includes both installers, the runtime setup script, five videos and a Chinese offline guide. Extract the bundle and open `Flexora.html` to step through the first break in each clip.

## Bake your own animation

Flexora 1.2 ships the **NeDO Cloth** add-on. Its controls are in Chinese. Look for **NeDO Cloth** in Preferences and **NeDO** in the 3D Viewport sidebar.

| Blender | Download | Installation |
| --- | --- | --- |
| 4.2 and newer | [nedo_cloth-1.2.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.2.0/nedo_cloth-1.2.0.zip) | Preferences → Add-ons → menu → Install from Disk |
| 3.6, 4.0 or 4.1 | [nedo_cloth-1.2.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.2.0/nedo_cloth-1.2.0-legacy.zip) | Preferences → Add-ons → Install |

1. Install the matching ZIP **without unzipping it** and enable **NeDO Cloth**. The bundle and GitHub source archives contain multiple components and cannot be installed directly.
2. For a new bake on Windows, use a CUDA 13-compatible NVIDIA driver and standalone 64-bit Python 3.12–3.14. Download [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.2.0/setup_runtime.py) and run `python .\setup_runtime.py` from its folder in PowerShell. The first run downloads PyTorch and the other dependencies into a separate environment. Blender's Python stays unchanged.
3. Save a scene at 24 fps. In Object Mode, press **N** in the 3D Viewport and open **NeDO**. Choose **手撕丝袜 · 逐针编织** to create the knitted sample and animated grips.
4. Click **烘焙到新物体** to bake a new object. Play the result, then choose **切回源网格** to adjust the original mesh and try another take.

See the [Windows compatibility results](docs/validation/compatibility.json) for tested builds and cases. The first bake can take longer while GPU kernels compile.

## How the solver handles a tear

When a break creates vertices, [Flexora transfers](nedo_cloth/runtime/engine.py) their positions, velocities and optimizer history from the original mesh. The only change inside the upstream `nedo/` library is in [`nn/fused.py`](nedo/nn/fused.py). It accepts a variable buffer stride and excludes unused vertex slots from the network's pooling step.

With CUDA Graphs and pin protection enabled and self-collision off, Flexora can [reuse GPU buffers](nedo_cloth/runtime/buffers.py) until their capacity runs out. Each of the [18 recorded knit and fishnet runs](docs/validation/benchmarks_stitches.json) needed just one solver build over 48 frames. The benchmarks cover Flexora alone, so relative speed versus NeDO remains unmeasured.

**Limits.** The presets are for animation and have no physical calibration. Finger capsules approximate the hand. Fast motion and sparse meshes can still cause intersections. The [contact check](docs/validation/finger_contact.json) samples node centers at whole frames and excludes yarn thickness, edges and subframes.

## Build and verify

From the repository root, run `python scripts/build_addon.py` with Python 3.12–3.14. Both installable ZIPs are written to `dist/`. Building the add-on requires no Blender installation or GPU.

- [Development and test instructions (中文)](docs/DEVELOPMENT.md) cover GPU tests, Blender compatibility and demo generation.
- [Standalone NeDO guide](docs/NeDO.md) covers solver inference, training, Blender export and the original paper citation.
- [Release checksums](https://github.com/recode2025/Flexora/releases/download/v1.2.0/SHA256SUMS.txt) cover the downloadable files.

## Credits and licenses

Flexora is an independent Blender integration based on [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen.

The [Blender add-on](nedo_cloth/) is licensed under [GPL-3.0-or-later](nedo_cloth/LICENSE). The [NeDO engine](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) retains its [Apache-2.0 license](LICENSE). See the [notice](nedo_cloth/NOTICE.md) for the integration changes, checkpoint and Newton attribution.
