# Flexora

Cloth tearing for Blender. Cut a run into a fitted garment and lift the edge with a fingertip, or bake a two-handed pull from the first stretch to the last broken thread.

[Download 1.7.0](https://github.com/recode2025/Flexora/releases/tag/v1.7.0) · [Watch the demos](https://recode2025.github.io/Flexora/?lang=en) · [GitHub Wiki (中文)](https://github.com/recode2025/Flexora/wiki) · [Guide (中文)](https://recode2025.github.io/Flexora/wiki/) · [中文 README](README_zh.md)

[![Fingers pull the fitted stocking apart. A ladder runs down from the lower left. An index finger slips under the upper rim and lifts it.](assets/MIZI.gif)](https://recode2025.github.io/Flexora/?scene=mizi&lang=en)

**WhiteStocking_MIZI** · [Watch the MP4](https://recode2025.github.io/Flexora/media/mizi.mp4) · [Release close-up](docs/media/mizi-detail.png) · [Fingertip close-up](docs/media/mizi-lift.png) · [Reproduce the shot](examples/mizi/)

At [frame 28](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=28), look just below the left corner. The cross threads appear row by row, tapering into a few stitches still holding on. At [frame 48](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=48), the knit settles against the calf and the ladder stays open. At [frame 66](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=66), the two vertical runs bend around the fingertip while the lower edge stays put.

![Frames 28, 48 and 66. Pulling apart, releasing and lifting the upper rim.](docs/media/mizi-comparison.jpg)

**Move the fingertip.** Open the [practice scene](https://github.com/recode2025/Flexora/releases/download/v1.7.0/Flexora-Arch-1.7.0.blend) in Blender 4.5 or 5.2 and press Space. Pause at frame 66, select `Tip · 指尖接触点` in the Outliner and press `G` `X`. The high point follows the mint-colored ball across the opening. This scene uses a standalone fabric sample and plays without the add-on.

**Try your own garment.** Install the add-on. Select a separate cloth mesh, place the 3D cursor on the fabric and choose **N → Flexora → 拱形破口与指尖挑起 → 生成拱形破口**. This cuts a copy of the current pose with its UVs and materials. Drag the fingertip control or parent it to a finger bone for a live lift. To unravel the ladder, animate two grip objects and click **按拉距展开梯纹** on the result. Repeat after editing the grip animation. Both tools run without CUDA. [Step-by-step guide (中文)](https://recode2025.github.io/Flexora/wiki/Arch-tear.html)

MIZI shares one surface for skin and stocking. The [shot scripts](examples/mizi/) project the add-on’s pattern onto the original material and lift a separate patch and yarn for the close-up. [Compare recoil on the same bake](docs/media/mizi-recoil.jpg). Retaining part of the stretch in this shot raises the average opening area over frames 43–48 from 0.2% to **86.0%** of peak. This measures the main aperture on the unwrapped stocking, excluding the ladder and side runs. [Material, recoil and contact checks](docs/validation/mizi.json)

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
| 4.2 and later | [nedo_cloth-1.7.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.7.0/nedo_cloth-1.7.0.zip) | Menu → Install from Disk |
| 3.6, 4.0, 4.1 | [nedo_cloth-1.7.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.7.0/nedo_cloth-1.7.0-legacy.zip) | Install |

1. Install the matching ZIP as downloaded and enable **Flexora**. The package keeps the original `nedo_cloth` identifier.
2. For arch tears you are ready to go. For NeDO bakes, expand **Flexora** in Preferences → Add-ons. Both packages check the runtime and CUDA in the background. If the runtime is missing, allow online access and click **安装计算环境** (Install). The first install downloads PyTorch and other dependencies outside Blender. If Python discovery fails, select your standalone interpreter under **安装用 Python**.
   - For a command-line install of the runtime, download [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.7.0/setup_runtime.py) and run `python .\setup_runtime.py` from its folder in PowerShell.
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

- [Build and test](docs/DEVELOPMENT.md) · [1.7 install and playback tests in Blender 3.6, 4.2, 4.5 and 5.2](docs/validation/compatibility-1.7.json) · [1.5 compatibility across 14 Blender builds](docs/validation/compatibility.json) · [Checksums](https://github.com/recode2025/Flexora/releases/download/v1.7.0/SHA256SUMS.txt)
- [NeDO inference, training and citation](docs/NeDO.md) · [Wiki source](wiki/Home.md)
- [Report an issue](https://github.com/recode2025/Flexora/issues). Include the Blender and Flexora versions, GPU, fabric mode and the first frame that looks wrong.

## Credits and licenses

Flexora is an independent Blender integration based on [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen.

The [Blender add-on](nedo_cloth/) is licensed under [GPL-3.0-or-later](nedo_cloth/LICENSE). The [NeDO engine](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) retains its [Apache-2.0 license](LICENSE). See the [notice](nedo_cloth/NOTICE.md) for the integration changes, checkpoint and Newton attribution.
