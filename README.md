# Flexora

An open-source cloth tearing add-on for Blender. Spread knitted fabric with two grips and watch each run stop at a different row. Hook the rim to pull more loops free.

[Download 1.10.0](https://github.com/recode2025/Flexora/releases/tag/v1.10.0) · [System requirements](#system-requirements) · [One-click setup](#one-click-nedo-setup-on-windows) · [Watch the demos](https://recode2025.github.io/Flexora/?v=1.10.0&lang=en) · [GitHub Wiki](https://github.com/recode2025/Flexora/wiki) · [User guide](https://recode2025.github.io/Flexora/wiki/) · [Chinese README](README_zh.md)

[![Two rounded beech dowels spread the stocking apart. One dowel slips under the rim and pulls more stitches loose.](assets/MIZI.gif)](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0)

**Try the two-dowel scene** · [Download the practice swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) · [MIZI video](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4) · [Reproduce the shot](examples/mizi/)

In the MIZI shot, the knit first splits at [frame 18](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=18). Step forward to [frame 28](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=28) and follow the narrow runs above and below the hole. In **1.9**, each column of loops carries its own load. As one loop slips, the next takes the strain and the resistance at both dowels changes. Released loops stay open when the dowels withdraw. Expand **Dowel forces and dropped stitches** below the player to inspect each frame.

For the [second pull](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0), one dowel slips under the upper rim. Compare [frame 48](docs/media/mizi-detail.png) with [frame 96](docs/media/mizi-after.png). The ladder stays put. The upper left edge of the opening sits **6.1 mm higher**.

![The same tear before the lift, supported by a beech dowel and after the dowel slides out.](docs/media/mizi-comparison.jpg)

**Open a practice scene.** Download the [two-dowel swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) or [fingertip swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend). Open it in Blender 4.5 or 5.2 and press Space. Both scenes play without the add-on and use standalone fabric samples. The MIZI character is not included.

In the two-dowel sample, the targets hold still between frames 44 and 52 while the number of dropped stitches rises from **73 to 83**. Install Flexora, select the swatch and change **Release Strength** from 1 to 2. Click **Bake Two-Dowel Tear**. The same motion now releases **42 stitches**.

**Try your own garment.** Both local tools run without CUDA.

1. In Object Mode, select a separate cloth mesh and place the 3D cursor where you want the opening. Press **N** in the 3D Viewport and choose **Flexora → Arch Tear & Rim Pull → Create Arch Tear**. The add-on cuts a copy of the current pose.
2. Add two empties at opposite ends of the opening and animate them moving apart. Select the torn mesh. Under **Two Dowels · Two-Way Stitch Forces**, assign the empties to **Left Grip** and **Right Grip**.
3. Keyframe **Grip Engagement** at 1 while pulling and 0 when letting go. Click **Bake Two-Dowel Tear** and scrub through the result. Bake again after editing the targets.

For a single contact, start from step 1, animate the fingertip target lifting the upper rim, select the torn mesh and click **Bake Rim Pull**. [Step-by-step guide](https://github.com/recode2025/Flexora/wiki/Arch-tear)

**How the shot works.** A NeDO sheet bake supplies the grip paths and first tear. The local solver computes reaction forces and stitch release around the hole. It leaves the sheet cache intact. Keep the first break and grip timing fixed, then scale the local input displacements to 10%, 30%, 65% and 100%. The two-dowel phase releases **0, 10, 51 and 99 stitches** in those runs. The material settings are approximations for animation. MIZI shares one surface between skin and stocking, so the [shot scripts](examples/mizi/) preserve its original weave and add a separate patch for the raised fabric. [Recoil comparison](docs/media/mizi-recoil.jpg) · [Frame data](docs/validation/mizi.json)

**MIZI at frame 48.** Both takes use the same opening and dowel motion. Look at the ladder below the hole after the dowels withdraw. Doubling the release strength leaves a shorter run.

| Release Strength 1 · 99 dropped stitches | Release Strength 2 · 59 dropped stitches |
| --- | --- |
| ![Long ladder below the left edge of the opening](docs/media/mizi-detail.png) | ![Shorter ladder with more loops still intact](docs/media/mizi-resistant.png) |

## What Flexora adds to NeDO

Flexora uses [NeDO’s original model weights](docs/DEVELOPMENT.md). It adds tools for deciding **where the cloth gives way** and for getting the result back into a Blender shot.

- **Fit the tear to an existing costume.** Paint fixed edges, grip patches and a weak zone on a mesh. Refine the weak zone locally. Sheet bakes carry over UVs, material slots and supported color attributes.
- **Animate contact.** Use one or two animated controls to pinch, slide and release. Add finger collisions for a close-up, or use an expanding collider to [split a sleeve from inside](https://recode2025.github.io/Flexora/?v=1.10.0&scene=sleeves&lang=en&frame=25).
- **Choose the detail the camera can see.** Use a sheet for a run like MIZI. Switch to [knitted loops or a fishnet](https://recode2025.github.io/Flexora/?v=1.10.0&scene=knit&lang=en&frame=16) to follow a strand as it breaks.
- **Bake two layers together.** In [the knit and net scene](https://recode2025.github.io/Flexora/?v=1.10.0&scene=layers&lang=en&frame=16), one ply in the outer net breaks at frame 16. Step forward once to see the other three go.
- **Keep the rig.** A bake creates a separate object with a Blender Mesh Cache modifier. The source mesh, shape keys and armature stay editable. Keep the `NeDO_Cache` folder beside the saved project.

## System requirements

**Watching a demo or playing a baked scene?** Open a [practice file](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) in Blender 4.5 or 5.2 and press **Space**. Playback needs neither Flexora nor CUDA. For the [two-layer scene](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip), extract the entire folder and keep `NeDO_Cache` beside the project.

**Creating a local tear?** Install the add-on ZIP. **Create Arch Tear**, **Bake Two-Dowel Tear** and **Bake Rim Pull** run inside Blender without a separate runtime or NVIDIA GPU.

**Simulating a whole garment with NeDO?** Check the table before installing the runtime.

| System and graphics | Full NeDO bakes |
| --- | --- |
| Windows 10 or 11 x64, NVIDIA compute capability **8.0+**, driver supporting **CUDA 13.0+** | **One-click setup.** GeForce RTX 30, 40 and 50 series are examples. Tested on Windows 11 x64. |
| Linux x86_64 with a compatible NVIDIA GPU and driver | Experimental and untested. Requires an existing standalone 64-bit Python 3.12–3.14 or an external NeDO runtime. Automatic Python installation is Windows-only. |
| macOS, Windows on ARM, other platforms, CPU-only, AMD or Intel graphics only, GeForce GTX or RTX 20 series | **Unsupported for full NeDO bakes.** Local tears and playback have no CUDA dependency. Platforms outside Windows have not been verified. |

Check your [GPU’s compute capability](https://developer.nvidia.com/cuda/gpus), [Triton requirements](https://github.com/triton-lang/triton#compatibility) and [NVIDIA driver compatibility](https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html#cuda-driver). The add-on does not install graphics drivers. For first-time setup, allow access to GitHub Releases, PyPI and PyTorch. We recommend **15 GB free** on the system drive for downloads and temporary files, plus space for your scene caches.

## Install Flexora

Download the ZIP for your version. Leave it zipped and enable **Flexora** under **Edit → Preferences → Add-ons**. Blender versions earlier than 3.6 are unsupported.

| Blender | Add-on ZIP | Where to install |
| --- | --- | --- |
| 4.2 and later | [nedo_cloth-1.10.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.10.0/nedo_cloth-1.10.0.zip) | Top-right menu → Install from Disk |
| 3.6, 4.0, 4.1 | [nedo_cloth-1.10.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.10.0/nedo_cloth-1.10.0-legacy.zip) | Install |

### One-click NeDO setup on Windows

1. In the 3D Viewport, press **N → Flexora**. If you see **Runtime ready**, skip setup. If Blender blocks downloads, enable **Allow Online Access** in **Preferences → System**.
2. Click **[Install Runtime](docs/media/runtime-en.png)** once. Flexora checks the GPU and driver, downloads a private Python, verifies its SHA-256, installs PyTorch and NeDO dependencies and loads the model on your GPU. Wait for **Runtime ready**. No separate Python, pip, CUDA Toolkit, terminal commands or PATH changes are needed.
3. To check the result, save a new scene at 24 fps, remove the default cube and go to frame 1. Choose **Hand Tear · Knit Loops → Bake to New Object**. When you see **Cache Ready**, play frames 1–48.

The runtime lives in `%LOCALAPPDATA%\NeDOCloth\runtime-v1` and is shared by Blender versions. Blender’s own Python stays untouched. Subsequent bakes can run offline. If setup fails, click **View Log** and see [troubleshooting](https://recode2025.github.io/Flexora/wiki/Troubleshooting.html). **Uninstall Runtime** removes only the managed installation. **Unlink External Runtime** leaves external files in place. Both keep your baked caches.

Flexora follows Blender’s interface language. Choose **Edit → Preferences → Interface → Translation → Language → English** for the labels used here.

**Blender guides** · [First bake](https://recode2025.github.io/Flexora/wiki/First-bake.html) · [Panel and keys](https://recode2025.github.io/Flexora/wiki/Panel.html) · [Simulation recipes](https://recode2025.github.io/Flexora/wiki/Recipes.html) · [MIZI walkthrough](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Troubleshooting](https://recode2025.github.io/Flexora/wiki/Troubleshooting.html)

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

- [Build and test](docs/DEVELOPMENT.md) · [One-click installation, CUDA bake and uninstall results](docs/validation/one-click-1.10.json) · [1.10.0 install and playback tests in Blender 3.6, 4.0, 4.1, 4.2, 4.5 and 5.2](docs/validation/compatibility-1.10.json) · [1.5 compatibility across 14 Blender builds](docs/validation/compatibility.json) · [Checksums](https://github.com/recode2025/Flexora/releases/download/v1.10.0/SHA256SUMS.txt)
- [NeDO inference, training and citation](docs/NeDO.md) · [Wiki source](wiki/Home.md)
- [Report an issue](https://github.com/recode2025/Flexora/issues). Include the Blender and Flexora versions, GPU, fabric mode and the first frame that looks wrong.

## Credits and licenses

Flexora is an independent Blender integration based on [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen.

The [Blender add-on](nedo_cloth/) is licensed under [GPL-3.0-or-later](nedo_cloth/LICENSE). The [NeDO engine](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) retains its [Apache-2.0 license](LICENSE). See the [notice](nedo_cloth/NOTICE.md) for the integration changes, checkpoint and Newton attribution.
