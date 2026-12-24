# Flexora

Cloth tearing for Blender. Pin a hem, animate a grip and bake the tear to a mesh you can scrub, light and render.

[Download 1.6.0](https://github.com/recode2025/Flexora/releases/tag/v1.6.0) · [Watch the demos](https://recode2025.github.io/Flexora/?lang=en) · [Wiki (中文)](https://recode2025.github.io/Flexora/wiki/) · [中文 README](README_zh.md)

[![Fingers pinch the fitted MIZI stocking, lift the knit and pull it open. A narrow ladder unravels from the lower left corner.](assets/MIZI.gif)](https://recode2025.github.io/Flexora/?scene=mizi&lang=en)

**WhiteStocking_MIZI** · [Watch the MP4](https://recode2025.github.io/Flexora/media/mizi.mp4) · [Full-resolution final frame](docs/media/mizi-detail.png) · [Reproduce the shot](examples/mizi/) · [中文教程](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html)

[Frame 16](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=16) shows the pinch just before the first break. By [frame 28](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=28) the fingers have pulled the fabric apart. At [frame 48](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=48) the knit lies against the calf again, with a rounded opening and a single narrow ladder running down from its lower left corner.

![Frames 16, 28 and 48. Lift, tear and release.](docs/media/mizi-comparison.jpg)

**Try it in 1.6.** Choose the stocking preset, turn off stitch mode and enable tearing. Set the surviving thread ratio to 1, **主破口大小** to 0.52 and **每根横丝股数** to 4. Bake again. In this shot, 7 of the 21 cross threads break near the first tear. Each of the 14 survivors fans into four fine strands during playback.

The original MIZI leg and stocking share a surface. The [shot scripts](examples/mizi/) preserve the knit, fit the fingertips to the cloth and gather fine strands along the lower rim. [Compare the same bake after release](docs/media/mizi-recoil.jpg). The main opening retains **86.0%** of its peak area with the shot’s recoil adjustment and 0.2% without it. This is the average over the final six frames on the unwrapped stocking, excluding the ladder and smaller runs. [Bake and material checks](docs/validation/mizi.json)

## What Flexora adds to NeDO

Flexora uses [NeDO’s original model weights](docs/DEVELOPMENT.md). It adds tools for deciding **where the cloth gives way** and for getting the result back into a Blender shot.

- **Fit the tear to an existing costume.** Paint fixed edges, grip patches and a weak zone on a mesh. Refine the weak zone locally. Sheet bakes carry over UVs, material slots and supported color attributes.
- **Animate contact.** Use one or two animated controls to pinch, slide and release. Add finger collisions for a close-up, or use an expanding collider to [split a sleeve from inside](https://recode2025.github.io/Flexora/?scene=sleeves&lang=en&frame=25).
- **Choose the detail the camera can see.** Use a sheet for a run like MIZI. Switch to [knitted loops or a fishnet](https://recode2025.github.io/Flexora/?scene=knit&lang=en&frame=16) to follow a strand as it breaks.
- **Bake two layers together.** In [the knit and net scene](https://recode2025.github.io/Flexora/?scene=layers&lang=en&frame=16), one ply in the outer net breaks at frame 16. Step forward once to see the other three go.
- **Keep the rig.** A bake creates a separate object with a Blender Mesh Cache modifier. The source mesh, shape keys and armature stay editable. Keep the `NeDO_Cache` folder beside the saved project.

## Try it in Blender

**Playback only** — [Download the two-layer scene](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip), extract the whole folder and open `Flexora_Layers.blend`. Press Space to play. The included caches work without the add-on or CUDA.

**For new bakes** the tested setup is Windows, an NVIDIA GPU with a CUDA 13-compatible driver and separate 64-bit Python 3.12–3.14. The add-on controls are in Chinese.

| Blender | ZIP to install | Preferences → Add-ons |
| --- | --- | --- |
| 4.2 and later | [nedo_cloth-1.6.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.6.0/nedo_cloth-1.6.0.zip) | Menu → Install from Disk |
| 3.6, 4.0, 4.1 | [nedo_cloth-1.6.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.6.0/nedo_cloth-1.6.0-legacy.zip) | Install |

1. Install the matching ZIP as downloaded and enable **Flexora**. The package keeps the original `nedo_cloth` identifier.
2. Expand **Flexora** in Preferences → Add-ons. Both ZIPs [built from this source](docs/DEVELOPMENT.md) check the runtime and CUDA in the background. If the runtime is missing, allow online access and click **安装计算环境** (Install). The first install downloads PyTorch and other dependencies outside Blender. If Python discovery fails, select your standalone interpreter under **安装用 Python**.
   - If you downloaded the **published v1.6.0 ZIPs** above, the runtime buttons are unavailable. If you have no registered runtime, download [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.6.0/setup_runtime.py) and run `python .\setup_runtime.py` from its folder in PowerShell.
3. Save a new scene at 24 fps, remove the default cube and go to frame 1. In Object Mode, press **N → Flexora → 手撕丝袜 · 逐针编织** to create the knit sample.
4. Click **烘焙到新物体** (bake to new object). When **缓存就绪** appears, save and step through frames 1–48. Use **切回源网格** to change the settings and bake another take.

To reuse an existing environment, leave **NeDO 引擎 Python** blank for automatic detection or choose its `Scripts\python.exe`. In a build from this source, click **卸载计算环境** (Uninstall) and confirm the path to remove the shared runtime. This affects every Blender version using it. External environments are only disconnected. Baked caches are preserved.

[First bake](https://recode2025.github.io/Flexora/wiki/First-bake.html) · [Panel and keys](https://recode2025.github.io/Flexora/wiki/Panel.html) · [Simulation recipes](https://recode2025.github.io/Flexora/wiki/Recipes.html) · [MIZI walkthrough](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Troubleshooting](https://recode2025.github.io/Flexora/wiki/Troubleshooting.html)

## How long does a frame take?

GPU solver time in **ms/frame**, lower is faster. These six tests compare Flexora versions on the same RTX 5070 Laptop GPU. The MIZI sheet above uses a different mesh and solver settings.

| Fabric | Plies | 1.4 whole yarn | 1.5 whole yarn | 1.5 individual plies |
| --- | ---: | ---: | ---: | ---: |
| Net | 4 | 25.62 | 19.93 | 19.53 |
| Net | 8 | 39.35 | 27.70 | 27.93 |
| Knit, 1 stitch per edge | 4 | 52.40 | 37.72 | 36.82 |
| Knit, 1 stitch per edge | 8 | 66.01 | 55.01 | 53.00 |
| Knit, 2 stitches per edge | 4 | 158.31 | 138.00 | 143.53 |
| Knit, 2 stitches per edge | 8 | 267.62 | 242.79 | 245.77 |

With whole-yarn breaks, 1.5 took **9–30% less solver time** than 1.4 in these runs. Breaking individual plies changes the contacts that follow, so it can cost more or less depending on the mesh.

Each cell is the median of three run means over frames 3–48. Balanced quality, swept finger contact and three spatial contact passes were enabled. Close-up ply geometry was off. Setup, animation sampling, cache writes and rendering are excluded. [1.4 control](docs/validation/benchmarks_14_control.json) · [1.5 results](docs/validation/benchmarks_breaks.json)

## Development and support

- [Build and test](docs/DEVELOPMENT.md) · [1.6 installation and playback in 4.5 and 5.2](docs/validation/compatibility-1.6.json) · [1.5 compatibility across 14 Blender builds](docs/validation/compatibility.json) · [Checksums](https://github.com/recode2025/Flexora/releases/download/v1.6.0/SHA256SUMS.txt)
- [NeDO inference, training and citation](docs/NeDO.md) · [Wiki source](wiki/Home.md)
- [Report an issue](https://github.com/recode2025/Flexora/issues). Include the Blender and Flexora versions, GPU, fabric mode and the first frame that looks wrong.

## Credits and licenses

Flexora is an independent Blender integration based on [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen.

The [Blender add-on](nedo_cloth/) is licensed under [GPL-3.0-or-later](nedo_cloth/LICENSE). The [NeDO engine](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) retains its [Apache-2.0 license](LICENSE). See the [notice](nedo_cloth/NOTICE.md) for the integration changes, checkpoint and Newton attribution.
