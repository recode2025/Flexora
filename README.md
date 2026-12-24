# Flexora

Cloth tearing for Blender. Pull on the edge of a hole to see the knit stretch, resist and come apart one stitch at a time.

[Download 1.8.1](https://github.com/recode2025/Flexora/releases/tag/v1.8.1) · [Watch the demos](https://recode2025.github.io/Flexora/?v=1.8.1&lang=en) · [GitHub Wiki (中文)](https://github.com/recode2025/Flexora/wiki) · [Guide (中文)](https://recode2025.github.io/Flexora/wiki/) · [中文 README](README_zh.md)

[![Two rounded beech dowels spread the stocking apart. One dowel slips under the rim and pulls more stitches loose.](assets/MIZI.gif)](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.8.1)

**WhiteStocking_MIZI** · [Download MP4](https://github.com/recode2025/Flexora/releases/download/v1.8.1/Flexora-MIZI-1.8.1.mp4) · [Full animation](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.8.1) · [Two dowels](docs/media/mizi-spread.png) · [Rim close-up](docs/media/mizi-lift.png) · [Reproduce the shot](examples/mizi/)

Two beech dowels stretch the knit. It starts to tear at [frame 18](https://recode2025.github.io/Flexora/?v=1.8.1&scene=mizi&lang=en&frame=18). By [frame 28](https://recode2025.github.io/Flexora/?v=1.8.1&scene=mizi&lang=en&frame=28), the left dowel has pulled the fabric past the outline of the calf. Fine strands still span the opening. When the dowels withdraw, the stocking settles back against the leg and a ladder remains on the left.

For the [second pull](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.8.1), one dowel slips under the upper rim. Compare [frame 48](docs/media/mizi-detail.png) with [frame 96](docs/media/mizi-after.png). The ladder stays put. The upper left edge of the opening sits **6.1 mm higher**.

![The same tear before the lift, supported by a beech dowel and after the dowel slides out.](docs/media/mizi-comparison.jpg)

**Try the two-way contact.** [Open the practice scene](https://github.com/recode2025/Flexora/releases/download/v1.8.1/Flexora-Arch-1.8.1.blend) in Blender 4.5 or 5.2 and press Space. The orange ring marks the target. The mint bead is the actual fingertip. At frame 66, the cloth resists but holds. At frame 80, the finger has pulled through several rows. The standalone swatch plays without the add-on.

**Try your own garment.** Place the 3D cursor on a separate cloth mesh. Use **N → Flexora → 拱形破口与指尖挑起 → 生成拱形破口** to cut a copy of the current pose. Animate the target and the engagement control, then click **烘焙指尖续撕** on the result. Parent a rod or finger mesh to the solved contact point. Bake again after editing the motion. The local 33 × 17 stitch model runs in Blender without CUDA. Its force values are illustrative. [Step-by-step guide (中文)](https://github.com/recode2025/Flexora/wiki/Arch-tear)

The two dowels follow the grips from a NeDO bake. The second pull uses the stitch solver to model resistance at the tip. MIZI shares one surface for skin and stocking. The [shot scripts](examples/mizi/) project the add-on’s pattern onto the original material and lift a separate patch and yarn for the close-up. [Compare recoil on the same bake](docs/media/mizi-recoil.jpg). Retaining part of the stretch in this shot raises the average opening area over frames 43–48 from 0.2% to **86.0%** of peak. This measures the main aperture on the unwrapped stocking, excluding the ladder and side runs. [Material, recoil and contact checks](docs/validation/mizi.json)

## What Flexora adds to NeDO

Flexora uses [NeDO’s original model weights](docs/DEVELOPMENT.md). It adds tools for deciding **where the cloth gives way** and for getting the result back into a Blender shot.

- **Fit the tear to an existing costume.** Paint fixed edges, grip patches and a weak zone on a mesh. Refine the weak zone locally. Sheet bakes carry over UVs, material slots and supported color attributes.
- **Animate contact.** Use one or two animated controls to pinch, slide and release. Add finger collisions for a close-up, or use an expanding collider to [split a sleeve from inside](https://recode2025.github.io/Flexora/?scene=sleeves&lang=en&frame=25).
- **Choose the detail the camera can see.** Use a sheet for a run like MIZI. Switch to [knitted loops or a fishnet](https://recode2025.github.io/Flexora/?scene=knit&lang=en&frame=16) to follow a strand as it breaks.
- **Bake two layers together.** In [the knit and net scene](https://recode2025.github.io/Flexora/?scene=layers&lang=en&frame=16), one ply in the outer net breaks at frame 16. Step forward once to see the other three go.
- **Keep the rig.** A bake creates a separate object with a Blender Mesh Cache modifier. The source mesh, shape keys and armature stay editable. Keep the `NeDO_Cache` folder beside the saved project.

## Try it in Blender

**Playback only** — [Download the two-layer scene](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip), extract the whole folder and open `Flexora_Layers.blend`. Press Space to play. The included caches work without the add-on or CUDA.

**For NeDO physics bakes** the tested setup is Windows, an NVIDIA GPU with a CUDA 13-compatible driver and separate 64-bit Python 3.12–3.14. The add-on controls are in Chinese.

| Blender | ZIP to install | Preferences → Add-ons |
| --- | --- | --- |
| 4.2 and later | [nedo_cloth-1.8.1.zip](https://github.com/recode2025/Flexora/releases/download/v1.8.1/nedo_cloth-1.8.1.zip) | Menu → Install from Disk |
| 3.6, 4.0, 4.1 | [nedo_cloth-1.8.1-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.8.1/nedo_cloth-1.8.1-legacy.zip) | Install |

1. Install the matching ZIP as downloaded and enable **Flexora**. The package keeps the original `nedo_cloth` identifier.
2. For arch tears you are ready to go. For NeDO bakes, expand **Flexora** in Preferences → Add-ons. Both packages check the runtime and CUDA in the background. If the runtime is missing, allow online access and click **安装计算环境** (Install). The first install downloads PyTorch and other dependencies outside Blender. If Python discovery fails, select your standalone interpreter under **安装用 Python**.
   - For a command-line install of the runtime, download [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.8.1/setup_runtime.py) and run `python .\setup_runtime.py` from its folder in PowerShell.
3. Save a new scene at 24 fps, remove the default cube and go to frame 1. In Object Mode, press **N → Flexora → 手撕丝袜 · 逐针编织** to create the knit sample.
4. Click **烘焙到新物体** (bake to new object). When **缓存就绪** appears, save and step through frames 1–48. Use **切回源网格** to change the settings and bake another take.

To reuse an existing environment, leave **NeDO 引擎 Python** blank for automatic detection or choose its `Scripts\python.exe`. To remove the shared runtime, click **卸载计算环境** (Uninstall) and confirm the path. This affects every Blender version using it. External environments are only disconnected. Baked caches are preserved.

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

- [Build and test](docs/DEVELOPMENT.md) · [1.8.1 install and playback tests in Blender 3.6, 4.2, 4.5 and 5.2](docs/validation/compatibility-1.8.1.json) · [1.5 compatibility across 14 Blender builds](docs/validation/compatibility.json) · [Checksums](https://github.com/recode2025/Flexora/releases/download/v1.8.1/SHA256SUMS.txt)
- [NeDO inference, training and citation](docs/NeDO.md) · [Wiki source](wiki/Home.md)
- [Report an issue](https://github.com/recode2025/Flexora/issues). Include the Blender and Flexora versions, GPU, fabric mode and the first frame that looks wrong.

## Credits and licenses

Flexora is an independent Blender integration based on [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen.

The [Blender add-on](nedo_cloth/) is licensed under [GPL-3.0-or-later](nedo_cloth/LICENSE). The [NeDO engine](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) retains its [Apache-2.0 license](LICENSE). See the [notice](nedo_cloth/NOTICE.md) for the integration changes, checkpoint and Newton attribution.
