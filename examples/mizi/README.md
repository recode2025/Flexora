# Spread the knit with two wooden dowels, then extend the tear with one

[Watch the full animation](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.9.0) · [Download MP4](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4) · [Single-dowel close-up](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.9.0) · [Two-dowel practice swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) · [Fingertip swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend) · [Chinese walkthrough](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Frame data](../../docs/validation/mizi.json)

[![Frame 28. Two rounded beech dowels spread the knit apart. Fine strands still connect the lower edges.](../../docs/media/mizi-spread.png)](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=28)

![Frames 48, 76 and 96. A fitted stocking after the first pull, a rounded wooden dowel lifting the rim, and the larger opening after release.](../../docs/media/mizi-comparison.jpg)

Compare [frame 48](../../docs/media/mizi-detail.png) with [frame 96](../../docs/media/mizi-after.png). The same ladder hangs below the opening in both. Look at the upper left edge. A cluster of loose loops marks the place where the rounded end caught the rim at [frame 76](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=76).

MIZI uses one surface for the leg and stocking. For frames 1–48, a NeDO sheet bake supplies two grip paths and the first break. A local solver then computes the resistance on both dowels and the loops that slip in each column. Frames 49–96 use a separate contact model to lift the upper edge with one dowel. The shot projects the openings onto the original weave and keeps the leg and rig intact.

## Reproduce both shots

Download and extract the [v1.9.0 source ZIP](https://github.com/recode2025/Flexora/archive/refs/tags/v1.9.0.zip) for the two-dowel animation. Keep `nedo_cloth` alongside `examples`, since these scripts import the pattern, contact and stitch solver from the add-on. If you already have the matching 48-frame MIZI bake from 1.6.0, reuse it and begin at step 2.

You need the vertex-color revision of `WhiteStocking_MIZI.blend` and Blender 5.2. Baking the initial NeDO sheet also needs a [configured Flexora runtime](https://recode2025.github.io/Flexora/wiki/First-bake.html). The original model, its maps and the derived meshes stay local. The projection is specific to this pose and file.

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

Select **Hosiery · Laddering** and switch **Individual Stitches** off for this proxy. The [Chinese walkthrough](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) lists the grip positions and keyframes. These settings control the shape of the run.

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

**Where do the vertical runs come from?** `fit.py` tracks two grip regions in the raw sheet cache, relative to frame 9. In `ladder.py`, `spread_load()` passes their displacements to [the add-on’s two-grip solver](../../nedo_cloth/spread_physics.py). The first broken cross thread at frame 19 frees the loops to slip. Each of the nine columns has its own load history. As a loop releases, the next one takes the load and the resistance on both grips changes. The cut pattern limits the available length of each run. The local forces are estimates for animation. The NeDO cache stays unchanged.

In the [web player](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=21), expand **Dowel forces and dropped stitches**. The left and right reactions peak at **0.250 N** and **0.279 N** at frame 21. At frame 28, 92 loops have slipped. By frame 31 the count is **99**. The reactions reach zero at frame 33. The main ladder keeps 26 released loops, the four upper runs retain 17, 6, 6 and 10, and the four lower runs retain 8, 5, 14 and 7, read from left to right. The panel holds the last two-dowel sample at frame 48 during the single-dowel shot.

To check the response, keep the first break and grip schedule fixed and scale both displacements in the local solve. At 10%, 30%, 65% and 100% of the original motion, 0, 10, 51 and 99 loops slip respectively. Reproduce these values with the matching cache.

```powershell
& $py examples/mizi/spread_report.py dist/mizi-take
```

**Try it on the standalone swatch.** Open `Flexora-Spread-1.9.0.blend` in Blender 4.5 or 5.2. Play through frames 16, 44 and 72. With Flexora installed, edit the location keys on the targets whose names begin with `Pull.L` and `Pull.R`. Select the cloth object whose name starts with `03` and choose **N → Flexora → Two Dowels · Two-Way Stitch Forces → Bake Two-Dowel Tear**. To test a stronger knit, keep the motion fixed, increase **Release Strength** and bake again. This practice scene has its own timeline and uses separate fabric.

**Shape the close-up.** These controls live in `ladder.py`. Distances are fractions of the opening width. To increase resistance, try changing the default `strength` in `spread_load()` from 1.0 to 1.5. Make one change at a time and repeat steps 2–4 with fresh output paths.

| To change | Edit in `ladder.py` |
| --- | --- |
| Dual-grip release strength | Raise `SPREAD_STRENGTH` from 1 to 2 for more resistant loops. Use the same value for the coverage map, the raised yarn and the rod project. |
| Height of the arch | Reduce `ARCH_HEIGHT` from 0.351 for a flatter upper edge. |
| Which side unravels | Move `LADDER_OFFSET` from −0.265 toward zero to bring the ladder closer to the center. |
| Available rows in the ladder | Reduce `LADDER_LENGTH` from 1.16 to shorten the available path. Each pair in `BARS` sets the distance to a thicker bar and its thickness. |

**Adjust the recoil.** In `fit.py`, `SET = 0.70` retains 70% of the angular and lengthwise displacement from frame 31 relative to each later frame. The fabric can settle radially against the leg. Try `0.50` to let the edges close further, or `0.80` to retain more of the opening. Use fresh output paths and repeat steps 2–4. This leaves all PC2 files untouched.

[Compare frame 48](../../docs/media/mizi-recoil.jpg). The left side uses `SET = 0` (**0.2%** retained), the right uses `SET = 0.70` (**86.0%** retained). The camera, bake and yarn layout rules stay the same. We measure the main opening on the unwrapped cylinder, excluding the ladder and other narrow runs. We then divide the mean area for frames 43–48 by that version’s peak.

### 3. Render the two dowels spreading the knit in frames 1–48

```powershell
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/render.py -- dist/mizi-take dist/mizi-coverage.png dist/mizi-fitted all
```

Use **the original scene** as Blender input. Replace `all` with `28 48` to compare the pull with the first release. The script packs the mask in `WhiteStocking_MIZI-Flexora.blend` and adds a detail camera alongside `CameraMain`. It saves the new project and renders the requested PNGs. The scene retains its original lights, world and color management.

During the lift, `pinch.py` applies the solved tip deflections to the moving folds and places the [rounded dowels](dowel.py) against them. It checks the clearance to the skin, patch and yarn. The 3D patch keeps the original UVs, color attributes and fabric material. `Flexora · Caught wales` carries 26 fine strands per side around the 5.6 mm radius of each tip. `FlexoraBind` positions the fitted run while the original UVs locate the weave. Select `Flexora · Spreader.L` or `Flexora · Spreader.R` to read `force_N` for that dowel and `broken` for the whole local region. Keyframing the rendered meshes alone will not re-solve the shot.

| Player | Blender | What to inspect |
| ---: | ---: | --- |
| 1 | 949 | Original weave |
| 9 | 957 | The two grip regions tighten. This is the reference pose for local displacements |
| 16 | 964 | Fold lifted, knit still intact |
| 18 | 966 | First three mesh edges break |
| 19–21 | 967–969 | Five cross threads snap, followed by one in each of the next two frames |
| 26 | 974 | Last mesh edge breaks on the NeDO sheet. Local runs are still growing |
| 28 | 976 | 92 dropped loops. Left and right dowel reactions are 0.190 N and 0.221 N |
| 31 | 979 | Release starts. The local count has reached 99 dropped stitches |
| 36 | 984 | Grips released |
| 48 | 996 | The fabric settles against the leg. The nine runs keep the released stitches |

To compare materials, go to **Blender frame 996** after the 3D fold has settled. Select `body_base`, open the Shader Editor for `StockingWhite · Flexora` and find the node group named `Flexora`. The scene uses Chinese socket labels. The second input controls the tear. Set it to 0 for the original material, or 1 for the opening. With the opening visible, toggle the third input to compare the same opening with and without cross threads. The command-line equivalents are `i48 p48 48`.

The fitted shot plays without the solver. To change where the two grips first tear the fabric, adjust the grip strength or the weak strip in the take, bake again and repeat steps 2–4. Keep the original pose, vertex order, zero refinement and 48-frame range. If you move the grips or change release timing, update the dowel positions and contact interval in `pinch.py`, the mask timing in `render.py`, the release frame in `fit.py` and the ladder timing in `ladder.py` to match.

### 4. Lift the rim with one dowel and render frames 49–96

```powershell
$fitted = "dist/mizi-fitted/WhiteStocking_MIZI-Flexora.blend"
& $blender --background --factory-startup --disable-autoexec $fitted --python-exit-code 1 --python examples/mizi/hook.py -- dist/mizi-take dist/mizi-hook all
```

Open **`dist/mizi-hook/WhiteStocking_MIZI-Flexora.blend`**. Step 3 and step 4 save files with the same name in different folders. Use the two-dowel scene from step 3 as input. The second copy contains the complete 96-frame animation. For two quick stills, replace `all` with `76 96`. The script still solves all 48 frames of the second shot.

![Frame 76. The dowel lifts the upper rim. Loose loops hang beside the rounded end as the opening grows.](../../docs/media/mizi-lift.png)

The file opens at **Blender frame 976** (player frame 28) with the two dowels apart. Move to **1024** (player frame 76) and select `Flexora · Rod contact`. In the Outliner, expand `Flexora · Under the rim`. Use `Shift+Alt+Z` to toggle overlays. The small axes named `Flexora · Pull target` record the desired path. The sphere named `Flexora · Rod contact` marks the contact position under load. The entire rod, `Flexora · Beech dowel`, moves with this sphere.

Check **Object Properties → Custom Properties** on the sphere. `force_N` is the magnitude of the cloth reaction in newtons. `broken` counts the stitches released in this **second** pull.

| Player | Blender | What to inspect |
| ---: | ---: | --- |
| 66 | 1014 | The rod presses against the rim. All the upper stitches still hold. |
| 69 | 1017 | The first stitch slips free. |
| 75 | 1023 | The reaction peaks at **3.79 N**. |
| 76 | 1024 | The target lifts 25 mm. The contact point reaches 21.09 mm, with 46 stitches released. |
| 79 | 1027 | 59 stitches have released across 14 columns, up to five rows deep. |
| 96 | 1044 | The rod is clear and the reaction is zero. The largest remaining rise of an upper edge vertex relative to frame 49 is **6.09 mm** along world Z. |

These forces come from the animation model. The parameters have not been calibrated against physical stocking samples.

**Adjust the pose.** At frame 1024, use global axes, press `G`, `X` and type `0.002`. The sphere shifts 2 mm, moving the entire dowel and the local bulge. Press `Esc` to cancel or confirm with `Enter` and press `I` over Location to update the key. Check the round end and shaft against the cloth from the side. This preview leaves the released stitches and recorded forces unchanged. To change the release pattern, edit the target and run the local solver again.

**Re-solve a small change in the existing project.** Save a copy of the 1.9.0 close-up. At Blender frame 1024, select `Flexora · Pull target`. Press `G`, `Y`, type `-0.002` and press `Enter`. This moves the target 2 mm toward the calf along global Y. Key its Location with `I`. In Blender’s Text Editor choose **Text → Open**, select [retake.py](retake.py) from the complete source tree and press `Alt+P` with the pointer over the editor. The script samples all 48 target positions and replaces the upper rim and yarn shape key coordinates, the rod contact keys and the two custom property curves. Check `broken` on `Flexora · Rod contact`. In the published shot this one-key edit reduced the count from 46 to **44** at Blender frame 1024 and from 59 to **55** at frame 1044. Save the new take manually.

The retake keeps the existing fringe tube count and the local rotation and clearance keys of the dowel. Check the shaft from the side. For larger changes or if the dowel crosses the fabric, regenerate the shot to refit the rod.

**Regenerate the MIZI dowel shot.** In [needle.py](needle.py), edit `poses` in `pull()`. Each tuple gives the player frame and three local coordinates in millimetres, measured along the chord, up from the chord and out from the fabric. Try replacing `(76, -7.0, 15.6, 25.0)` with `(76, -7.0, 15.6, 23.0)`. Repeat **only step 4**, still using the step 3 file and the same cache. Choose a fresh output directory, for example `dist/mizi-hook-soft`. The script interpolates between poses 73, 76 and 79, so this also changes adjacent samples. This change alone reduced the simulated lift at frame 76 to 19.49 mm, with 39 stitches released then and 50 by frame 96.

You can compare the two paths without Blender. Run this from the repository root before and after editing the pose.

```powershell
& $py -c "import sys, numpy as np; sys.path.insert(0, 'examples/mizi'); from needle import FRAMES, pull; goal, r = pull(); f = np.linalg.norm(r.force, axis=1); print('Peak N, frame', f.max(), FRAMES[f.argmax()]); print('At 76, target and actual mm', goal[27,2]*1000, r.tip[27,2]*1000); print('Released at 76 and 96', r.broken[27].sum(), r.broken[-1].sum())"
```

**Change the pull in the practice swatch.** Install Flexora 1.9.0, open `Flexora-Arch-1.9.0.blend` and animate the target whose name starts with `Tip`. Select the torn mesh whose name starts with `03` and choose **N → Flexora → Rim Pull · Two-Way Stitch Forces → Bake Rim Pull**. The mint ball follows the contact object whose name starts with `Response`. Bake again after editing the target. The panel works on the arch mesh created by the add-on. MIZI uses the script above because its stocking and skin share a surface.

#### How the second shot works

- **Stitch forces.** `needle.pull()` calls [the add-on solver](../../nedo_cloth/hook_physics.py) on 33 columns and 17 rows across a 36.5 mm patch. The rounded end uses the add-on’s fingertip contact model with a 6.8 mm radius and a release threshold multiplier of 1.55. A spring lets the rod move away from its target under contact pressure and friction. Damage builds at exposed loops until they release. The next row then takes the load.
- **Knit and yarn.** `hook.py` samples the posed surface at frame 996, preserving UVs, `StockingMask`, `SkinMask` and `FlexoraBind`. `needle.slide()` moves the upper edge according to the first surviving stitch in each column. `fringe()` draws a short loose loop at each affected column. Shape keys store the changing opening. Geometry Nodes on `Flexora · Lifted knit` and `Flexora · Rim threads` lift the local fabric around the rod contact point.
- **Wooden dowel.** [dowel.py](dowel.py) creates a beech rod about 22 cm long with a hemispherical end and procedural wood grain. The shaft keeps its shape. It slides back up to 2.35 mm along its axis during the turn to clear the calf. `hook.py` pivots the rod around the contact point and checks clearance against the fabric and yarn. The local solver computes force at the rounded end only.

## Encode the web clip

Render both steps with `all`. The command below joins the two numbered PNG sequences, excluding the material comparisons. The Blender preview runs at 12 fps. The 24 fps player holds each pose for two frames, with 10 additional frames at the beginning and 24 at the end (226 video frames total).

```powershell
ffmpeg -framerate 12 -start_number 1 -i "dist/mizi-fitted/%03d.png" -framerate 12 -start_number 49 -i "dist/mizi-hook/%03d.png" -filter_complex "[0:v][1:v]concat=n=2:v=1:a=0,fps=24,tpad=start=10:start_mode=clone:stop=24:stop_mode=clone,format=yuv420p" -c:v libx264 -preset slow -crf 13 -g 24 -movflags +faststart dist/mizi.mp4
```

For the [single-dowel close-up](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.9.0), use the second sequence alone. The command below covers the original frames 49–96.

```powershell
ffmpeg -framerate 12 -start_number 49 -i "dist/mizi-hook/%03d.png" -frames:v 48 -pix_fmt yuv420p -c:v libx264 -crf 13 -movflags +faststart dist/mizi-rod.mp4
```

The example scripts are licensed under [GPL-3.0-or-later](../../nedo_cloth/LICENSE).
