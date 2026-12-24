# Pinch and tear a fitted stocking, then lift the rim with a fingertip

[Try the independent practice file](https://github.com/recode2025/Flexora/releases/download/v1.7.0/Flexora-Arch-1.7.0.blend) · [Arch tool guide](https://recode2025.github.io/Flexora/wiki/Arch-tear.html) · [中文操作步骤](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Bake and verification data](../../docs/validation/mizi.json)

![Frames 28, 48 and 66. Two grips stretch the tear, the fabric settles and a fingertip lifts the upper left rim.](../../docs/media/mizi-comparison.jpg)

Pause at [frame 28](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=28). A few strands still span the lower lip. As the hands pull apart, a ladder unravels row by row below the left corner. In the [frame 48 close-up](../../docs/media/mizi-detail.png), follow the two thicker bars down to the tapered ends. The hands have let go. At [frame 66](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=66), the upper edge and nearby runs rise together as the index finger slips underneath.

The leg and stocking share one surface in MIZI. Frames 1–48 use a separate simulation sheet and two animated grips. The visible fingertips follow the bake with per-finger collision disabled. Frames 49–80 use a movable contact point and Flexora’s Geometry Nodes setup to lift a patch of the original weave. The leg mesh and rig stay intact.

## Reproduce both shots

Download the [complete Flexora 1.7.0 source tree](https://github.com/recode2025/Flexora/tree/v1.7.0). Keep `nedo_cloth` alongside `examples`, since `ladder.py` and `hook.py` import the same pattern and lift functions that ship in the add-on. If you already have the matching 48-frame MIZI bake from 1.6.0, reuse it and begin at step 2.

You need the vertex-color revision of `WhiteStocking_MIZI.blend` and Blender 5.2. A new bake also needs a [configured Flexora runtime](https://recode2025.github.io/Flexora/wiki/First-bake.html). The original model, its maps and the derived meshes stay local. The projection is specific to this pose and file.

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

The bake broke **22 mesh edges** and generated **21 cross threads**. Seven broke in the center, so 14 survived. At four strands each, that gives **56 strands in the proxy playback cache**. The close-up arranges the yarn separately in step 2. Keep `cloth.pc2`, `rungs.pc2`, `rung_fibers.pc2` and `topology.npz` together. Re-bake after changing either the failure controls or the strand count.

### 2. Capture the opening and strands

```powershell
& $py examples/mizi/cover.py dist/mizi-take dist/mizi-coverage.png
```

The script reads the baked thread endpoints and break frames. `ladder.py` uses them to position the opening on the calf, follow its width and lift, and draw the raised yarn and the fitted texture from the same paths. `cover.py` projects the paths onto a cylinder and packs 48 masks into an 8 × 6 grid. Red stores openings with threads, green the rim, lengthwise streaks and contact shading, and blue the openings alone. The mask contains no original textures. If the folder holds several bakes, pass the same `NeDO_Cache/take_*` directory to steps 2, 3 and 4.

**What drives the ladder?** Each frame, `ladder.py` divides the widest open span by 36 mm and passes that value and the cumulative number of broken threads to `nedo_cloth.arch.run_history()`. After the first thread breaks, a sustained pull advances the run. Easing the grip stops the advance and keeps the released rows open. `courses()` places the cross threads, two gathered bars and tapered ends. This layout adds detail without adding simulated breaks.

On a separate fabric mesh, the [add-on’s arch tool](https://recode2025.github.io/Flexora/wiki/Arch-tear.html) can drive the same progression from the change in distance between two animated grips. Run **按拉距展开梯纹** again after editing the grip animation.

**Shape the close-up.** These controls live in `ladder.py`. They change the shot without adding any simulated breaks. Distances in the pattern are fractions of the current opening width. Make one small change at a time and repeat steps 2–4 with new output paths.

| To change | Edit in `ladder.py` |
| --- | --- |
| Height of the arch | Reduce `ARCH_HEIGHT` from 0.351 for a flatter upper edge. |
| Which side unravels | Move `LADDER_OFFSET` from −0.265 toward zero to bring the ladder closer to the center. |
| Length of the ladder | Reduce `LADDER_LENGTH` from 1.16 to stop the run sooner. Each pair in `BARS` sets the distance to a thicker bar and its thickness. |

**Adjust the recoil.** In `fit.py`, `SET = 0.70` retains 70% of the angular and lengthwise displacement from frame 31 relative to each later frame. The fabric can settle radially against the leg. Try `0.50` to let the edges close further, or `0.80` to retain more of the opening. Use fresh output paths and repeat steps 2–4. This leaves all PC2 files untouched.

[Compare frame 48](../../docs/media/mizi-recoil.jpg). The left side uses `SET = 0` (**0.2%** retained), the right uses `SET = 0.70` (**86.0%** retained). The camera, bake and yarn layout rules stay the same. We measure the main opening on the unwrapped cylinder, excluding the ladder and other narrow runs. We then divide the mean area for frames 43–48 by that version’s peak.

### 3. Render frames 1–48 from the original file

```powershell
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/render.py -- dist/mizi-take dist/mizi-coverage.png dist/mizi-fitted all
```

Use **the original scene** as Blender input. Replace `all` with `28 48` for the first two stills above. The script packs the mask in `WhiteStocking_MIZI-Flexora.blend` and adds a detail camera alongside `CameraMain`. It saves the new project and renders the requested PNGs. The scene retains its original lights, world and color management.

During the lift, `pinch.py` builds a 3D patch from the cached motion and the original UVs, color attributes and fabric material. The patch and raised filaments have animated shape keys. A local transparency pattern stretches with the raised knit. At frames 7–32 the script samples the visible fold and the leg separately to fit the finger pads. The fingers follow the bake and exert no extra force on the cloth. The shot amplifies the pull on the left side and adds curved rows of yarn sampled from the moving triangles. On the fitted surface, `FlexoraBind` locates the run and the original UVs still locate the weave. After release, a little contact shading under the threads gives the run depth.

| Player | Blender | What to inspect |
| ---: | ---: | --- |
| 1 | 949 | Original weave |
| 9 | 957 | Both grips closed |
| 16 | 964 | Fold lifted, knit still intact |
| 18 | 966 | First three mesh edges break |
| 19–21 | 967–969 | Five cross threads snap, followed by one in each of the next two frames |
| 26 | 974 | Last mesh edge breaks |
| 28 | 976 | The open arch and taut strands near the lower edge |
| 31 | 979 | Grip force starts to decrease |
| 36 | 984 | Grips released |
| 48 | 996 | The fabric settles against the leg. Look for the two thick bars in the ladder on the left. |

To compare materials, park the shot at **Blender frame 996** after the 3D fold has settled. Select `body_base` and find **Flexora · 贴合抽丝** in the Shader Editor for `StockingWhite · Flexora`. Set **撕裂** to 0 for the original material. With **撕裂** at 1, toggle **横丝** to compare the same opening with and without threads. The command-line equivalents are `i48 p48 48`.

The fitted shot plays without the solver. To change the physical tear, adjust the grip strength or the weak strip in the take, bake again and repeat steps 2–4. Keep the original pose, vertex order, zero refinement and 48-frame range. If you move the grips or change release timing, update the fingertip positions and contact interval in `pinch.py`, the mask timing in `render.py`, the release frame in `fit.py` and the ladder timing in `ladder.py` to match.

### 4. Add the fingertip shot and render frames 49–80

```powershell
$fitted = "dist/mizi-fitted/WhiteStocking_MIZI-Flexora.blend"
& $blender --background --factory-startup --disable-autoexec $fitted --python-exit-code 1 --python examples/mizi/hook.py -- dist/mizi-take dist/mizi-hook all
```

Use **the file saved in step 3** as input. The script adds the finger, liftable rim and camera motion. It saves the complete 80-frame project as `dist/mizi-hook/WhiteStocking_MIZI-Flexora.blend`. The two files have the same name in different directories. Replace `all` here with `66` for a single still. Even in that case the saved project includes both shots.

![At frame 66 the index finger supports the upper left rim and adjacent runs. The lower threads stay against the leg.](../../docs/media/mizi-lift.png)

1. Open the copy in `dist/mizi-hook`. It opens at **Blender frame 1014** (player frame 66) with **Flexora · Fingertip** selected. Find it in **Flexora · Under the rim** in the Outliner. Press `Shift+Alt+Z` to toggle overlays if the sphere is hidden. The small sphere marks the contact point. The visible `Flexora · Hook index` is its child.
2. With global axes active, press `G`, `X` and type `-0.008` in the 3D Viewport. Moving the point 8 mm along negative X moved the center of the raised region about 9.36 mm in our frame 66 test. Press `Esc` to cancel, or confirm with `Enter`, hover over Location in the Item panel and press `I` to update the position key.
3. Step to **1015** to see the peak lift. The knit rises about **22.4 mm at frame 66** and **22.9 mm at frame 67**. Scrub to **1028** (frame 80) to watch the finger withdraw and the cloth settle around the existing tear.

`hook.py` samples position, UVs, `StockingMask`, `SkinMask` and `FlexoraBind` from the fitted surface at frame 996. The top edge transfers to `Flexora · Lifted knit`, which uses a copy of the stocking material. Geometry Nodes on that patch and `Flexora · Rim threads` follow the same contact point with a 20 mm influence radius and 39 mm release height. The surrounding stocking keeps its fitted material.

For interactive editing, stay within **Blender frames 1007–1022** (player frames 59–74), when lift strength is 1. If the cloth settles, move the contact point back toward the upper rim. Check edited poses from the side for intersections. The script fits the finger pad to the cloth and yarn for the supplied motion only. Moving the contact point needs no new bake.

## Encode the web clip

Render both steps with `all`. The command below joins the two numbered PNG sequences, excluding the material comparisons. The Blender preview runs at 12 fps. The 24 fps player holds each pose for two frames, with 10 additional frames at the beginning and 24 at the end (194 video frames total).

```powershell
ffmpeg -framerate 12 -start_number 1 -i "dist/mizi-fitted/%03d.png" -framerate 12 -start_number 49 -i "dist/mizi-hook/%03d.png" -filter_complex "[0:v][1:v]concat=n=2:v=1:a=0,fps=24,tpad=start=10:start_mode=clone:stop=24:stop_mode=clone,format=yuv420p" -c:v libx264 -preset slow -crf 13 -g 24 -movflags +faststart dist/mizi.mp4
```

The example scripts are licensed under [GPL-3.0-or-later](../../nedo_cloth/LICENSE).
