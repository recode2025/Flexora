# Pinch, lift and tear a fitted stocking in Blender

[Pause at the tear](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=28) · [中文操作步骤](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Lossless frame 48](../../docs/media/mizi-detail.png) · [Bake and verification data](../../docs/validation/mizi.json)

![Frames 16, 28 and 48. A fold lifts, the center breaks open and narrow ladders remain at both ends after release.](../../docs/media/mizi-comparison.jpg)

Watch the center between frames 19 and 21. Seven adjacent cross threads snap under tension, leaving an open hole with fine strands above and below. [Flexora 1.6.0](https://github.com/recode2025/Flexora/releases/tag/v1.6.0) calculates where those threads fail. The playback geometry shows each surviving thread as a small fan of finer strands.

The leg and stocking in MIZI share a surface. We simulate a separate sheet, lift a small patch with the original weave and project the run onto a copy of `StockingWhite`. Two animated grips pull the sheet. The visible fingertips follow the baked motion with per-finger collision disabled. The original rig and leg topology stay intact.

## Reproduce the shot

You need your own copy of the vertex-color revision of `WhiteStocking_MIZI.blend`, Blender 5.2, the [1.6.0 source tree](https://github.com/recode2025/Flexora/tree/v1.6.0) and a [configured Flexora runtime](https://recode2025.github.io/Flexora/wiki/First-bake.html). The original model, its maps and the derived meshes stay local. Use the current `examples/mizi` scripts together. Their projection is specific to this pose and file.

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

Select **丝袜 · 抽丝** with **逐针编织** off. The [walkthrough](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) lists the grip positions and keyframes. These settings control the shape of the run.

| Setting | MIZI value | What it changes |
| --- | ---: | --- |
| `tear_ratio`, `limit` | 1.94, 3 | The strain threshold and maximum broken mesh edges per frame |
| `anisotropy`, `propagation` | 0.96, 0.80 | The run follows the stocking length and extends from its tips |
| `ladders`, `ladder_span` | 1.00, 28 | Each split produces a cross thread with a breaking length based on the local edge length |
| `run_opening` | 0.52 | Threads nearest the first cut fail at shorter spans under tension. Set to 0 to remove this local weakening |
| `rung_fibers`, `radius_mm` | 4, 0.145 | Playback shows four fine strands per surviving cross thread. All four share one simulated lifetime |

The bake broke **22 mesh edges** and generated **21 cross threads**. Seven broke in the center, so 14 survived. Those 14 threads produce **56 main strands** in the close-up. To inspect the result, keep `cloth.pc2`, `rungs.pc2`, `rung_fibers.pc2` and `topology.npz` together. Re-bake after changing either the failure controls or the strand count.

### 2. Capture the opening and strands

```powershell
& $py examples/mizi/cover.py dist/mizi-take dist/mizi-coverage.png
```

The script projects the triangles from `cloth.pc2` and the surviving strands from `rung_fibers.pc2` into cylindrical coordinates. The 48 masks fit into an 8 × 6 grid. Red stores the opening with threads, green the rim, lengthwise streaks and contact shading, and blue the opening alone. The mask contains no original textures. If the folder holds several bakes, pass the same `NeDO_Cache/take_*` directory to both steps 2 and 3.

**Close-up details.** The shot scripts round the central opening, narrow the run at either end and add translucent fibers between adjacent surviving rows. Short tips curl back at broken rows. Fine lines follow the length of the stocking on each side. These details are added for rendering and do not enter the solver or the count of 56 strands.

**Adjust the recoil.** In `fit.py`, `SET = 0.70` retains 70% of the angular and lengthwise displacement from frame 31 relative to each later frame. The fabric can settle radially against the leg. Try `0.50` to let the edges close further, or `0.80` to retain more of the opening. Use fresh output paths and repeat steps 2 and 3. This leaves all PC2 files untouched.

[Compare frame 48](../../docs/media/mizi-recoil.jpg). The left side uses `SET = 0` (**3.4%** retained), the right uses `SET = 0.70` (**77.9%** retained). The camera, bake and local contour adjustment stay the same. We sum the blue channel per frame, then divide the mean for frames 43–48 by that version’s peak. This measures projected opening area in the mask.

### 3. Render from the original file

```powershell
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/render.py -- dist/mizi-take dist/mizi-coverage.png dist/mizi-fitted all
```

Use **the original scene** as Blender input. Replace `all` with `16 28 48` for the three stills above. The script packs the mask in `WhiteStocking_MIZI-Flexora.blend` and adds a detail camera alongside `CameraMain`. It saves the new project and renders the requested PNGs. The scene retains its original lights, world and color management.

During the lift, `pinch.py` builds a 3D patch from the cached motion and the original UVs, color attributes and fabric material. The patch and raised filaments have animated shape keys. A local transparency pattern stretches with the raised knit. At frames 7–32 the script samples the visible fold and the leg separately to fit the finger pads. The fingers follow the bake and exert no extra force on the cloth. The shot amplifies the pull on the left side and adds curved rows of yarn sampled from the moving triangles. On the fitted surface, `FlexoraBind` locates the run and the original UVs still locate the weave. After release, a little contact shading under the threads gives the run depth.

| Player | Blender | What to inspect |
| ---: | ---: | --- |
| 1 | 949 | Original weave |
| 9 | 957 | Both grips closed |
| 16 | 964 | Fold lifted, knit still intact |
| 18 | 966 | First three mesh edges break |
| 19–21 | 967–969 | Five cross threads snap, followed by one in each of the next two frames |
| 26 | 974 | Last mesh edge breaks |
| 28 | 976 | Open center with fine strands above and below |
| 31 | 979 | Grip force starts to decrease |
| 36 | 984 | Grips released |
| 48 | 996 | The fabric settles against the leg and the two ladders remain visible |

To compare materials, park the shot at **Blender frame 996** after the 3D fold has settled. Select `body_base` and find **Flexora · 贴合抽丝** in the Shader Editor for `StockingWhite · Flexora`. Set **撕裂** to 0 for the original material. With **撕裂** at 1, toggle **横丝** to compare the same opening with and without threads. The command-line equivalents are `i48 p48 48`.

The packed shot plays without the solver. To change the physical tear, adjust the grip strength or the weak strip in the take, bake again and repeat steps 2 and 3. Keep the original pose, vertex order, zero refinement and 48-frame range. If you move the grips or change release timing, update the fingertip positions and contact interval in `pinch.py`, the mask timing in `render.py` and the release frame in `fit.py` to match.

## Encode the web clip

The Blender preview runs at 12 fps. The 24 fps player shows two video frames per simulation frame. Extra holds at each end give the viewer time to see the intact and released poses.

```powershell
ffmpeg -framerate 12 -start_number 1 -i "dist/mizi-fitted/%03d.png" -vf "fps=24,tpad=start=10:start_mode=clone:stop=24:stop_mode=clone,format=yuv420p" -c:v libx264 -preset slow -crf 13 -g 24 -movflags +faststart dist/mizi.mp4
```

The example scripts are licensed under [GPL-3.0-or-later](../../nedo_cloth/LICENSE).
