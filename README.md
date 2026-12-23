# Flexora

**Cloth tearing for Blender** · [中文安装与使用指南](README_zh.md) · [Download v1.2.0](https://github.com/recode2025/Flexora/releases/tag/v1.2.0) · [Watch the demo ↗](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Stitches.mp4)

Animate a pair of hands pulling fabric apart. Flexora uses [NeDO](https://github.com/zhojyu/nedo) to simulate the motion, then bakes it to Blender mesh caches. You can scrub, reverse and render the result on a machine without the add-on or CUDA.

[![Gloved hands pulling apart knitted loops on the left and diamond mesh on the right](assets/NeDO_Stitches/NeDO_Stitches.png)](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Stitches.mp4)

*Frame 21 of 48. On the left, loops come apart as the yarn breaks. On the right, individual strands snap and recoil.*

## Try the baked scenes

Download the [five sample projects](https://github.com/recode2025/Flexora/releases/download/v1.2.0/Flexora-1.2.0-Samples.zip) and extract the whole archive. Open `NeDO_Stitches/NeDO_Stitches.blend` and play frames 1–48. Keep each `NeDO_Cache` folder beside its `.blend` file.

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

## What you can control

| Material | What breaks | Example |
| --- | --- | --- |
| Woven cloth | Paint a weak region to guide a tear along mesh edges. | [Three fabrics under tension](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Preview.mp4) |
| Knitwear | Simulate yarn loops and their interlocks, or use a lighter surface model with cross threads. | [Intact loops](assets/NeDO_Stitches/NeDO_Loops.png) · [Broken yarn](assets/NeDO_Stitches/NeDO_Rupture.png) |
| Fishnet | Stretch and break individual strands in an edge network or a diamond mesh generated from quads. | [Two-handed pull](https://github.com/recode2025/Flexora/releases/download/v1.2.0/NeDO_Grip.mp4) |

Use vertex groups for pinned regions and grips. Animate one or two controllers to pinch, pull and release. Finger contacts use moving capsules derived from the sample gloves, armatures or empties. Fast motion and sparse meshes can still cause intersections. The material presets are intended for animation and have no physical calibration.

## Build and verify

From the repository root, run `python scripts/build_addon.py` with Python 3.12–3.14. Both installable ZIPs are written to `dist/`. Building the add-on requires no Blender installation or GPU.

- [Development and test instructions (中文)](docs/DEVELOPMENT.md) cover GPU tests, Blender compatibility and demo generation.
- [Standalone NeDO guide](docs/NeDO.md) covers solver inference, training, Blender export and the original paper citation.
- [Release checksums](https://github.com/recode2025/Flexora/releases/download/v1.2.0/SHA256SUMS.txt) cover the downloadable files.

## Credits and licenses

Flexora is an independent Blender integration based on [Neural Deformable Optimizer](https://zhoujingyu.com/nedo/) by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen.

The [Blender add-on](nedo_cloth/) is licensed under [GPL-3.0-or-later](nedo_cloth/LICENSE). The [NeDO engine](https://github.com/zhojyu/nedo/tree/7fdfb8c074c44d8257089f992e37cb431ed58933) retains its [Apache-2.0 license](LICENSE). See the [notice](nedo_cloth/NOTICE.md) for the integration changes, checkpoint and Newton attribution.
