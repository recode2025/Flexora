# Pinch, lift and tear a fitted stocking in Blender

[Pause at the tear](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=28) · [中文操作步骤](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Lossless frame 48](../../docs/media/mizi-detail.png) · [Bake and verification data](../../docs/validation/mizi.json)

![MIZI at frames 16, 28 and 48. The fingertips lift a fold, pull the fabric apart and leave a run crossed by loose threads.](../../docs/media/mizi-comparison.jpg)

In this file the leg and stocking share a surface. We simulate a separate sheet, lift a small patch with the original weave and project the run onto a copy of `StockingWhite`. The patches under the fingertips follow two animated grips. The fingertips follow the baked motion, with per-finger collision disabled. The original rig and leg topology stay intact.

## Reproduce the shot

You need your own copy of the vertex-color revision of `WhiteStocking_MIZI.blend`, Blender 5.2 and a [configured Flexora runtime](https://recode2025.github.io/Flexora/wiki/First-bake.html). The original model, its maps and the derived meshes stay local. Use the current `examples/mizi` scripts together. Their projection is specific to this pose and file.

Run these commands from the repository root in PowerShell. Set the first two paths to match your installation. The scripts create new output paths and leave the input file alone.

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
$source = "D:\Models\WhiteStocking_MIZI.blend"
python -m venv .cache\mizi-tools
$py = ".\.cache\mizi-tools\Scripts\python.exe"
& $py -m pip install numpy Pillow
```

### 1. Bake a simulation proxy

```powershell
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/bake.py -- dist/mizi-take
```

The script samples `body_base` at frame 996. It builds a separate scene with a 254 mm section of the calf as a collider. The simulation sheet starts 2.4 mm above it to allow room for contact. Two 21-vertex grips close on either side of a weak strip, lift it, then pull apart. Keep the resulting `MIZI-Take.blend` and its `NeDO_Cache` directory together to inspect the raw simulation.

For this shot, use the **丝袜 · 抽丝** sheet preset with **逐针编织** off. The tear ratio is 1.68, with up to four broken edges per frame. The cross-thread probability is 1.0 and the breaking span is 28 local edge lengths. The published take recorded 43 broken edges and 42 cross threads. The [walkthrough](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) gives grip coordinates and keyframes.

### 2. Capture the opening and strands

```powershell
& $py examples/mizi/cover.py dist/mizi-take dist/mizi-coverage.png
```

The script projects the triangles in `cloth.pc2` into cylindrical coordinates. It draws only the segments of `rungs.pc2` that are still connected in each frame. Red stores the opening with threads, green the rim and contact shading, and blue the opening without threads. These 48 masks form an 8 × 6 grid and contain no source textures. If the folder holds several bakes, pass the same `NeDO_Cache/take_*` directory to both steps 2 and 3.

**Adjust the recoil.** Both scripts use `fit.py`. From frame 31 onward, `SET = 0.70` keeps 70% of the difference between the stretched pose and each subsequent pose in angle and height. The radius is free to settle back against the leg. The thread interiors bow as the fingers open, with the ends still attached. This adjustment leaves the PC2 files untouched.

Try `SET = 0.50` to let the edges close further, or `0.80` to leave the threads stretched. Repeat steps 2 and 3 with fresh output paths. The opening in this shot retains **76.7%** of its peak projected area, compared with **12.1%** in the previous shot. We sum the blue channel per frame and divide the mean for frames 43–48 by the peak for that shot. Both the grip animation and the display adjustment affect this comparison.

[Frame 48 with the same grip animation](../../docs/media/mizi-recoil.jpg) isolates the release adjustment. The left view uses `SET = 0` (13.3% retained) and the right uses `SET = 0.70` (76.7% retained). Both use the same physical bake, shading and camera.

### 3. Render from the original file

```powershell
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/render.py -- dist/mizi-take dist/mizi-coverage.png dist/mizi-fitted all
```

Use **the original scene** as Blender input. Replace `all` with `16 28 48` for the three stills above. The script packs the mask in `WhiteStocking_MIZI-Flexora.blend` and adds a detail camera alongside `CameraMain`. It saves the new project and renders the requested PNGs. The scene retains its original lights, world and color management.

During the lift, `pinch.py` builds a 3D patch from the cached motion and the original UVs, color attributes and fabric material. The patch and raised filaments have animated shape keys. At frames 8–31 the script samples the visible fold and the leg separately to fit the finger pads. The fingers follow the bake and exert no extra force on the cloth. On the fitted surface, `FlexoraBind` locates the run and the original UVs still locate the weave. After release, a little contact shading under the threads gives the run depth.

| Player | Blender | What to inspect |
| ---: | ---: | --- |
| 1 | 949 | Original weave |
| 9 | 957 | Both grips closed |
| 16 | 964 | Fold lifted, knit still intact |
| 18 | 966 | First four edges break |
| 28 | 976 | Last three edges break |
| 31 | 979 | Grip force starts to decrease |
| 36 | 984 | Grips released |
| 48 | 996 | Threads crossing the settled run |

To compare materials, park the shot at **Blender frame 996** after the 3D fold has settled. Select `body_base` and find **Flexora · 贴合抽丝** in the Shader Editor for `StockingWhite · Flexora`. Set **撕裂** to 0 for the original material. With **撕裂** at 1, toggle **横丝** to compare the same opening with and without threads. The command-line equivalents are `i48 p48 48`.

The packed shot plays without the solver. To change the physical tear, adjust the grip strength or the weak strip in the take, bake again and repeat steps 2 and 3. Keep the original pose, vertex order, zero refinement and 48-frame range. If you move the grips or change release timing, update the fingertip positions and contact interval in `pinch.py`, the mask timing in `render.py` and the release frame in `fit.py` to match.

## Encode the web clip

The Blender preview runs at 12 fps. The 24 fps player shows two video frames per simulation frame. Extra holds at each end give the viewer time to see the intact and released poses.

```powershell
ffmpeg -framerate 12 -start_number 1 -i "dist/mizi-fitted/%03d.png" -vf "fps=24,tpad=start=10:start_mode=clone:stop=24:stop_mode=clone,format=yuv420p" -c:v libx264 -preset slow -crf 13 -g 24 -movflags +faststart dist/mizi.mp4
```

The example scripts are licensed under [GPL-3.0-or-later](../../nedo_cloth/LICENSE).
