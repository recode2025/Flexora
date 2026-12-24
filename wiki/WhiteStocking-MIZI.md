# How the MIZI stocking tears in two pulls

[简体中文](WhiteStocking-MIZI-zh.md) · [Wiki home](Home.md) · [Panel and shortcuts](Panel.md) · [Example scripts](https://github.com/recode2025/Flexora/tree/v1.9.0/examples/mizi) · [Watch the full shot](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0) · [Download the MP4](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4)

Two beech dowels with rounded tips lift the stocking and pull apart. Watch the first small split appear between the grips at [frame 18](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=18). Expand **Dowel forces and dropped stitches** below the player and use `→` to step forward. By [frame 28](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=28), the four columns above the opening have dropped **15, 6, 5 and 10 stitches** from left to right. Follow each narrow run to see where it stops.

![Frame 28. The dowels pull apart while fine cross threads still bridge the lower part of the opening.](../docs/media/mizi-spread.png)

Compare [frame 48](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=48) with [frame 96](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=96). The ladder below the hole stays in place after both pulls. Look closely at the upper left side. The smooth arch now has a notch, with several loose loops hanging from it. Go back to [frame 76](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=76) to see the dowel catch the underside of that edge and the neighboring runs bend around its tip.

![Frames 48, 76 and 96. Both dowels have withdrawn, a single dowel catches the edge, and a new notch remains after release.](../docs/media/mizi-comparison.jpg)

[Watch or download the single-dowel close-up](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0). The clip starts at frame 49 of the full shot and follows the dowel as it slides in, lifts the rim, frees more loops and slides out.

**Try the downloadable swatches first.** The [two-dowel swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) uses two grips to pull the fabric apart. The [fingertip swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend) uses an orange ring for the target and a mint ball for the contact point under load. Press Space to play. Each sample has its own mesh and timeline. To change the force or keyframes, follow [Two dowels and a rim pull](Arch-tear.md).

**To reproduce the MIZI shot**, bring your own copy of the character file described below. For frames 1–48, a NeDO sheet bake supplies the grip motion and first tear. The add-on calculates local reactions and stitch releases around the hole. Those results drive the dowels, a small patch of fabric and the yarn. The NeDO cache stays intact. Frames 49–96 use a separate contact calculation for a single dowel under the upper rim.

If you have the 1.6.0 proxy cache with this pose and settings, start at section 6. To change just the second pull in a two-dowel project saved by the 1.9.0 version of `render.py`, skip to section 8.

## 1. Identify the leg, stocking and simulation mesh

Open the vertex-color revision of `WhiteStocking_MIZI.blend` in Blender 5.2 and save a working copy. Go to frame **996**, select `body_base` in the Outliner and open the Shading workspace. Its `StockingWhite` material blends the skin and stocking on one surface. The original UVs, `StockingMask` and `SkinMask` control the weave, skin tone and how much light comes through. The separate `toe_stocking` covers the foot.

Cutting `body_base` would split the leg as well. Instead, copy a section of the calf for Flexora to simulate. This copy is the **proxy**. During the lift, a small animated mesh carries the original weave above the leg. Once the dowels withdraw, a copy of the original material shows the opening and cross threads. The leg silhouette, rig and foot stay intact.

Keep the model, its maps and the rendered character projects local. Download the [v1.9.0 source ZIP](https://github.com/recode2025/Flexora/archive/refs/tags/v1.9.0.zip) and extract it with `examples/mizi` and `nedo_cloth` in their original locations. The scripts import the tear pattern and local stitch solver from the add-on. Run the [PowerShell commands](https://github.com/recode2025/Flexora/tree/v1.9.0/examples/mizi) from the repository root and choose a fresh output path for each step.

| Script | Input and result | When to run it again |
| --- | --- | --- |
| `bake.py` | Extracts the calf and bakes a separate `MIZI-Take.blend` with a `NeDO_Cache` folder beside it | After changing grips, motion, fracture settings or plies per cross thread |
| `cover.py` | Reads grip motion and thread breaks from the cache, solves two-dowel contact and dropped stitches by column, then packs 48 frame masks into one image | After changing the cache, local release strength, recoil in `fit.py` or the opening and ladder in `ladder.py` |
| `render.py` | Uses the original scene, the same cache and the mask to add two rounded dowels, a fabric patch and a close-up camera to a new project | After changing the cache, mask, dowel placement or camera |
| `hook.py` | Opens the two-dowel file saved by `render.py`, uses the same cache, calls `needle.py` for the rim pull and `dowel.py` for the beech dowel, then saves all 96 frames | After any change to the previous step or to the pull path, contact radius or release strength |

Use the **simulation project** for the panel work in sections 2–5. Leave the character’s `body_base` untouched. Avoid deleting its vertices, applying its armature or running **Bake to New Object** on it.

## 2. Make the two meshes for the calf

For a manual exercise, build these meshes in the working copy, then copy them into an empty scene.

1. At frame **996**, select `body_base` in Object Mode. Press `Shift+D`, then right-click to cancel the move. On the duplicate only, choose **Object → Convert → Mesh** to freeze the pose and subdivision at this frame. Check that the copy lines up with the original leg.
2. On the converted copy, press `Ctrl+A` and apply all transforms. Press `Tab` for Edit Mode, `1` on the main keyboard for vertex selection and `Alt+Z` for X-Ray. Keep the full circumference of the calf between **75 and 329 mm** in world Z. Delete the rest and remove loose vertices. Leave both ends open.
3. Select all and press `Shift+N` to recalculate normals. Check the outside with **Overlays → Face Orientation**. Return to Object Mode and name the static leg collider `MIZI.Form`.
4. Press `Shift+D`, right-click and name the duplicate `MIZI.White`. In Edit Mode select all, press `Alt+S`, type `0.0024` and press Enter. At unit scale 1 this moves the sheet outward **2.4 mm** along the normals. The gap gives the proxy room for collisions. In the final shot only the lifted patch leaves the leg.
5. In the simulation scene keep only those two objects. Set Unit Scale to **1**, the frame rate to **24 fps** and the range to **1–48**. Go to frame 1 and save with `Ctrl+S`.

The scripted cut produces 7,104 vertices and 6,998 quads. Selecting by hand can change the boundary count and vertex order. **For the full render, edit the motion in the project generated by `bake.py`.** The weave in `pinch.py` depends on that vertex order. Leave **Local Refinement** at 0.

You can practice the first five sections with an open cylinder or a single-layer sleeve. To adapt the rendered close-up to another model, fit the grips, projection center, surface limits and material nodes to your mesh.

## 3. Paint four vertex groups on the proxy

![MIZI.White and the Flexora panel. Blue marks the pins, orange the grips and red the weak region.](../docs/media/mizi-panel-en.png)

The colors in the picture identify the regions. Flexora reads vertex groups. Leave both color layers on the original character as they are.

1. Select `MIZI.White` and press `Ctrl+Numpad 1` for **Back** view, or use **View → Viewpoint → Back**. Both grips lie on the world **+Y** side. From here X is larger on the left of the image.
2. Press `Tab` for Edit Mode and `1` on the main keyboard for vertex selection. Use `+` under **Object Data Properties → Vertex Groups** to create each group. Press `Alt+A` to deselect all, box-select with `B`, set the weight and click **Assign**.
3. Turn X-Ray on for the cuffs and off for the grips and weak strip. For each group, deselect all, click its name and click **Select**. Orbit to the side to catch any stray vertices on the far surface.

| Group | Region in world coordinates (mm) | Vertices in the scripted take |
| --- | --- | ---: |
| `Cuffs` | Both bands where Z is below 95 or above 311, weight 1 | 1,163 |
| `Pull.L` | Screen left, centered near (111, 261, 224) | 21 |
| `Pull.R` | Screen right, centered near (79, 263, 224) | 21 |
| `Run` | A narrow strip sloping slightly along the calf between the grips, centered near X 96, Z 224 | 60 |

Give each grip an elliptical footprint with a horizontal radius of **7 mm** and vertical radius of **9 mm**. Use weight 1 through the inner half and taper to 0 in the outer half. The centers are about 32 mm apart, leaving a free stretch of fabric between them.

Keep `Run` much narrower than the grips. Start midway between them and move about 0.9 mm toward negative X for every 10 mm upward. Weight peaks near 1 at the center. In the script it falls to about 0.37 at **1.6 mm** sideways or **32 mm** up or down along the centerline. It omits weights at or below 0.04. A strip that is too wide can produce two parallel tears with intact cloth between them.

## 4. Lift first, then spread the grips

At frame 1, select `MIZI.White` in Object Mode. With the pointer in the 3D Viewport, press `N`, open **Flexora** and use the preset menu below the object name. Skip the **Hand Tear** row at the top. Those buttons create new swatches.

| Panel setting | Value for this take |
| --- | --- |
| Fabric, Individual Stitches | **Hosiery · Laddering**, off |
| Pin Group, Collider | `Cuffs`, `MIZI.Form` |
| Allow Tearing, Weak Region, Run Direction | On, `Run`, Object Z Axis |
| Local Refinement, Break Stretch Ratio | 0, 1.94 |
| Material and Fracture → Breaks per Frame, Friction | 3, 1.10 |
| Anisotropy, Crack Tip Propagation, Random Seed | 0.96, 0.80, 17 |
| Cross Thread Retention, Cross Thread Break Span | 1.00, 28 |
| Main Opening Size, Plies per Cross Thread, Yarn Radius | 0.52, 4, 0.145 mm |
| Hand Tearing · Local Grip | On, Left Hand Group `Pull.L`, Right Hand Group `Pull.R` |
| Grip Strength, Pad Friction | 1.25, 1.68 |
| Grab, Close Grip, Release, Let Go | Frames 2, 9, 31, 36 |
| Quality, Use Scene Frame Range | Fine Bake, on for frames 1–48. This gives 12 substeps per frame and 24 iterations per substep |
| Solver and Cache | Gravity 1.8 m/s², Air Damping 18, Collision Clearance 1.2 mm |
| Self-Collision · DAT, Finger Collisions | Both off |

**Open the center first.** With **Allow Tearing** on and **Cross Thread Retention** at 1, a cross thread initially carries load across every split. At **Main Opening Size** 0.52, the add-on searches the original mesh outward from the first broken edge. The center threads break at spans of up to 1.5 times the local edge length. Farther out, the threshold gradually returns to the configured span. Each thread must stretch to its threshold before it breaks, so threads well away from the first split can keep stretching.

**Distinguish threads from plies.** Try one ply to locate the breaks. Then set **Plies per Cross Thread** to 4 and bake again. The four plies fan out slightly in the middle and stay attached at both ends. They share one simulated thread and break together. To let plies carry separate loads and break in sequence, see [Microfibers for individual stitches and fishnet](Recipes.md).

**Create the grips.** Leave both controller fields empty and click **Create Pull Controllers**. In an English session the Outliner shows two empties named `NeDO · Left Hand` and `NeDO · Right Hand`. They drive the proxy through their grip groups. Section 6 samples those groups from the bake to calculate the reactions between the dowels and the loops. Section 8 handles contact with the upper rim separately.

**Replace the default motion.** If you ran `bake.py`, it has already done this. For a manual take, save a copy and record each empty’s starting position. Select one empty at a time, filter the Dope Sheet to the selected object, select its default transform keys and press `X` to delete them. In the 3D Viewport open **N → Item**. Enter the locations and scales below and use the rotations under the table. Hover over each field and press `I`. Key both empties on every listed frame, even when a value stays still.

Left and right follow Back view. Locations are X, Y, Z in **mm**. Divide by 1,000 if your fields display meters. These values come from the saved take. Keying just these frames approximates the move. The script calculates the easing on every frame.

| Simulation frame | Left location | Right location | Scale X, Y, Z on both |
| ---: | --- | --- | --- |
| 1 | 111.10, 261.11, 223.84 | 78.88, 262.89, 223.84 | 1, 1, 1 |
| 9 | 110.29, 264.00, 223.97 | 79.70, 265.78, 223.97 | 0.91, 1, 0.57 |
| 16 | 112.84, 273.89, 224.62 | 78.29, 275.41, 224.87 | 0.91, 1, 0.57 |
| 18 | 117.43, 274.91, 223.81 | 76.26, 275.76, 225.33 | 0.91, 1, 0.57 |
| 22 | 129.64, 277.62, 221.64 | 67.93, 277.18, 227.23 | 0.91, 1, 0.57 |
| 28 | 135.10, 277.61, 219.84 | 59.88, 277.39, 229.84 | 0.91, 1, 0.57 |
| 31 | 136.10, 276.61, 218.84 | 58.88, 276.39, 230.84 | 0.91, 1, 0.57 |
| 36 | 136.10, 276.61, 218.84 | 58.88, 276.39, 230.84 | 1, 1, 1 |
| 45 | 178.10, 295.61, 224.84 | 16.88, 295.39, 224.84 | 1, 1, 1 |

- **Frame 9** — Tighten the grips while they are still close. Reducing Z scale narrows the strip of cloth held on each side.
- **Frame 16** — Check the height. In this pose world +Y lifts the knit away from the calf. Both controllers travel about 10 mm along +Y from frame 9.
- **Frames 16–28** — Move the left controller about 22 mm toward +X and slightly down. Start the right one a little later, moving it about 18 mm toward −X and slightly up. Rotate only around Y. Use left and right angles of 0.16° and 0.02° at frame 16, 0.74° and 0.35° at 18, 2.30° and 1.71° at 22 and 2.86° on both from 28 onward. Start both at 0°.
- **Frames 31–36** — Hold the positions and restore the scale as the grip force falls to zero. Then move the controllers away. The render script withdraws both dowels.

## 5. Bake once and inspect these frames

Select `MIZI.White` again and click **Bake to New Object**. When you see **Cache Ready**, press `Ctrl+S`. Use `←` and `→` to step through the simulation. NeDO solves frames 1–48. After sections 6–8, the two shots occupy frames 949–1044 of the original timeline. **Blender frame in the render project = player frame + 948**.

| Player | Render project | What to look for |
| --- | ---: | --- |
| [9 · Close](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=9) | 957 | The fabric narrows at both grips. |
| [16 · Lift](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=16) | 964 | The two folds rise. The center still holds. |
| [18 · First split](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=18) | 966 | Three mesh edges break and a small opening appears between the grips. |
| [19–21 · Main opening](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=19) | 967–969 | Press `→` twice. Five central cross threads break, followed by one on each of the next two frames. |
| [26 · Last mesh break](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=26) | 974 | The last proxy edge breaks. Nearby loops keep slipping. |
| [28 · Spread](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=28) | 976 | 92 stitches have dropped. The left and right reactions are about 0.190 and 0.221 N. |
| [31 · Unload](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=31) | 979 | Release begins with 99 dropped stitches. Both local reactions fall to zero by frame 33. |
| [36 · Let go](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=36) | 984 | Both grips release and the knit settles against the calf. |
| [48 · Remaining runs](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=48) | 996 | The main ladder has dropped 26 stitches. Four shorter runs above and four below stop at different rows. |
| [66 · Lift the rim](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=66) | 1014 | The tip supports the upper left arch. Check the gap between the arch and the leg. |
| [69 · First loose loop](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=69) | 1017 | The first stitch in the upper rim slips free. |
| [75 · Peak reaction](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=75) | 1023 | The tip meets about 3.79 N of resistance. This second pull has released 38 stitches. |
| [76 · Extend the opening](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=76) | 1024 | The tip supports the short loops. The count reaches 46. |
| [79 · Last release](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=79) | 1027 | The count reaches 59 and the reaction falls to about 1.95 N. |
| [96 · Withdraw](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=96) | 1044 | Back at the frame 48 camera angle, the dowel has cleared the knit. The new notch remains. |

The proxy lost **22 mesh edges** and its vertex count rose from 7,104 to 7,125. Of **21 cross threads**, seven consecutive threads broke in the center, leaving **14**. Four plies each gives **56 plies in the proxy playback cache**. Section 6 arranges the rungs and fine runs separately for the close-up. Three of the 42 vertices in the two grips slipped free. On an RTX 5070 Laptop GPU the solve averaged **50.20 ms per frame** for frames 2–48, excluding projection and rendering. [Inspect the bake record](https://github.com/recode2025/Flexora/blob/v1.9.0/docs/validation/mizi.json)

- If the entire stocking moves with the grips, check the `Cuffs` weights and **Pin Group** selection.
- If the grips slide off, make sure **Close Grip** comes before the large sideways pull, then try increasing **Pad Friction**. If the grips hold but the center stays intact, lower **Break Stretch Ratio** a little.
- If too many threads span the center, keep **Cross Thread Break Span** at 28 and try increasing **Main Opening Size** from 0.52 to 0.65. Reduce it if too many threads above and below the center snap. For finer bundles, change **Plies per Cross Thread**. Click **Show Source Mesh**, change one setting at a time and bake again to compare.

## 6. How the two dowels produce vertical runs

Separate the movement toward the calf from the movement along its surface. The fabric should settle back onto the leg while the edges of the tear stay apart. Adding more threads alone would let the edges carry the extra yarn back with them. The [shot scripts](https://github.com/recode2025/Flexora/tree/v1.9.0/examples/mizi) control these motions separately when reading the cache.

1. Keep `cloth.pc2`, `rungs.pc2`, `rung_fibers.pc2` and `topology.npz` together in the same `NeDO_Cache/take_…` folder. The first two PC2 files hold the sheet and load-bearing cross threads. The third holds the plies for playback. From frame 31, `fit.py` retains some of the stretch around and along the leg while letting the fabric settle radially. It shapes the middle and ends of the opening together so the edges and threads stay aligned.
2. Run `cover.py`. The `fit.py` module tracks both grip regions in the raw cache, measuring displacements from frame 9 with the grips closed. In `ladder.py`, the add-on’s `spread_physics.solve()` computes tip deflection, reaction forces and released stitches in each column. Each release changes the resistance on both dowels. The resulting mask stores the opening with threads in red, the rim, vertical runs and contact shading in green, and the opening alone in blue.
3. Run `render.py` with the original scene, the same bake and the mask. The script records reference positions in `FlexoraBind` on a copy of the `body_base` mesh. The material uses these to locate the opening while the original UVs anchor the weave. The `pinch.py` module applies the solved offset between each target and contact point to the raised folds. The rounded dowels follow the folds, with additional clearance checks against the knit, yarn and calf. The patch keeps the original UVs, vertex colors and material, so the weave opens up under stretch. The rig and lighting stay intact.

### Inspect the dowels and yarn

Expand `Flexora · Spread` in the Outliner. Select `Flexora · Spreader.L` or `Flexora · Spreader.R`, press `Numpad .` to frame it and orbit to the side to see where the tip meets the fabric. Press `Numpad 0` to return to the camera.

- Step through Blender frames **957–979**. On either dowel, open **Object Properties → Custom Properties**. The value `force_N` gives the reaction magnitude on that dowel. Both objects show the same `broken` count for the entire local patch. On each side 26 fine strands bend around the 5.6 mm tip radius. Select `Flexora · Caught wales`, press `H` to hide those strands for comparison and `Alt+H` to restore them.
- To change when the tear starts or how far the grips travel, edit the paths in section 4, bake the proxy again and regenerate both shots. Moving the render objects alone leaves the first 48 frames of simulation unchanged. To change dowel thickness, adjust `radius` in `pinch.py` inside `spread()`. Run `render.py` and `hook.py` again, then check clearance against the leg.

### Which stitch slips first?

The first proxy cross thread breaks at frame 19. From that moment the main ladder and eight possible vertical runs each have their own load history. The loop closest to the tear carries the load until it slips. The next loop then takes over. Each release lets the tips move a little farther apart and redistributes the load across the other columns. Holding the targets still can keep stressed loops slipping. Once the grips let go, released loops stay open. The shape of the original cut limits the direction and available length of each run.

Open [frame 21](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=21) and expand **Dowel forces and dropped stitches**. Both reactions peak here at about **0.250 N** on the left and **0.279 N** on the right, with **25 stitches** released. Advance to frame 31 with `→`. The reactions have fallen, but the count has risen to **99**. The main ladder has dropped 26 stitches. Read left to right, the four upper runs have dropped 17, 6, 6 and 10 and the lower runs 8, 5, 14 and 7. The counts hold after frame 33. During the single-dowel close-up the panel holds the last two-dowel sample at frame 48. The second pull has its own count.

**What if you only change the pull distance?** Keep the first split and grip schedule fixed and scale the two grip displacements supplied to the local solver. This leaves the NeDO proxy cache untouched. Use the forces and counts to compare animation settings. The material constants have not been calibrated against physical samples.

| Grip displacement | Peak left reaction | Peak right reaction | Stitches dropped during the spread |
| ---: | ---: | ---: | ---: |
| 10% | 0.062 N | 0.063 N | 0 |
| 30% | 0.156 N | 0.172 N | 10 |
| 65% | 0.230 N | 0.258 N | 51 |
| 100% | 0.250 N | 0.279 N | 99 |

See `spread.frames` and `spread.displacement_sweep` in the [frame data](https://github.com/recode2025/Flexora/blob/v1.9.0/docs/validation/mizi.json). To generate a report from your own cache, run `python examples/mizi/spread_report.py dist/mizi-take` from the repository root. Replace the final argument with your take directory.

To make the same motion release fewer stitches, increase `SPREAD_STRENGTH` in `ladder.py` from 1.0 to 1.5. This sets the default `strength` in `spread_load()`. Use the same value to rebuild the mask, the spread and the second shot. On a separate garment mesh, change **Release Strength** in the add-on and click **Bake Two-Dowel Tear**. See [the grip keyframe exercise in section 6](Arch-tear.md).

The following distances in `examples/mizi/ladder.py` are fractions of the opening width. Change one at a time and rerun `cover.py` and `render.py` with new output paths. Replace `all` at the end of the render command with `28 48` to compare the spread and release. Then rerun `hook.py` to update the second shot. You can reuse the proxy bake.

| To adjust | Edit in `ladder.py` |
| --- | --- |
| Height of the arch | Reduce `ARCH_HEIGHT` from 0.351 to 0.30 to flatten the upper edge. |
| Ladder position | Move `LADDER_OFFSET` from −0.265 toward zero to bring the ladder closer to the center. |
| Available ladder length and the two thicker bars | Reduce `LADDER_LENGTH` from 1.16 to limit the available rows. Each pair in `BARS` sets the distance from the lower edge and the bar thickness. A gentle pull may stop short of the second bar. |

### Adjust recoil after the dowels withdraw

For less recoil, try raising `SET` in `fit.py` from 0.70 to 0.80. For more, try 0.50. At 0 the edges can close freely while the local contour and ladder adjustments remain active. Rebuild from `cover.py` onward. If you change when the grips release, bake again and synchronize `HOLD_FRAME` in `fit.py`, the run and release intervals in `ladder.py`, the contact and patch animation in `pinch.py` and the mask transition in `render.py`.

`SET` controls edge positions. The area of the opening does not scale linearly with it. The two renders below use frame 48 of the same bake and the same camera. The left uses 0 and the right 0.70. Compare the width of the arch and length of the ladder at lower left. Then check that the surrounding weave stays in place.

![Frame 48 from the same camera. The edges close freely on the left and retain part of the stretch on the right.](../docs/media/mizi-recoil.jpg)

Unwrap the stocking on a cylinder and measure only the main opening, excluding the ladder and narrow runs. Divide the mean area at frames 43–48 by the peak area for that version over frames 1–48. The opening retains **0.2%** of its peak area on the left and **86.0%** on the right. The script only reads the PC2 files, preserving the original solve.

## 7. Compare the weave and cross threads on one frame

Open the generated `WhiteStocking_MIZI-Flexora.blend` and enter **996** on the timeline. In the Shading workspace select `body_base` and open `StockingWhite · Flexora` in the Shader Editor. Find the node group whose name starts with `Flexora ·`. Hover over the editor and press `Home` to frame all nodes if necessary.

The group uses Chinese labels in the saved scene. Leave the original weave connected to the first input and keep the frame animation on the fourth. Set inputs two and three as shown and press `F12` after each change. Keep the frame and camera fixed. Blender frame 996 corresponds to player frame 48, after the two dowels leave and before the single dowel enters. The raised patch has settled, so this is a good frame to isolate the material.

| View | Input 2, tear | Input 3, cross threads | Script frame argument |
| --- | ---: | ---: | --- |
| Original material | 0 | 1 | `i48` |
| Shape of the opening | 1 | 0 | `p48` |
| Opening and surviving threads | 1 | 1 | `48` |

Turning on the third input also uses the mask to show the vertical runs at the rim and approximate contact shadows inside the opening.

**Check the fit.** Look first at the calf silhouette and then zoom in on the weave beside the opening. The silhouette should match in all three renders and the intact weave should stay in place.

- If the weave looks flat or the color changes, check the original connections to `StockingStretchMask`, `StockingDarkArea`, `StockingTearMask` and the bump nodes. Keep the simulation mask out of the original texture’s color input.
- If you see only the proxy and collider, check whether you opened `MIZI-Take.blend`. The complete close-up project contains both dowel shots and the local patch.
- If an old opening survives a new bake, confirm that the mask and render use the same new cache. Update `cover.py`, `render.py` and `hook.py` in that order.

This approach works for a close-up on fitted fabric. The leg mesh stays whole and the opening reveals the skin in the original material. Open the simulation project to step through the raw cloth motion. For a close look at how one loop slips free, try the [individual stitch exercise](First-bake.md).

## 8. Extend the tear at the upper left rim with one dowel

![Frame 76. The rounded tip lifts the rim. Short loose loops hang beside the tip and the surrounding weave bends with it.](../docs/media/mizi-lift.png)

### Find the contact point in the close-up project

1. Use Blender 5.2 to run `examples/mizi/hook.py` on the **new project saved by `render.py`** in section 6. Pass the first shot’s cache directory, a new output directory and `all` to render frames 49–96. Replace `all` with `76 96` for two quick stills. Both variants save the complete 96-frame project. [Copy the PowerShell commands](https://github.com/recode2025/Flexora/tree/v1.9.0/examples/mizi)
2. Both output directories contain a file named `WhiteStocking_MIZI-Flexora.blend`. Open the one in the **`hook.py` output directory**. It should open at Blender frame **976**, the two-dowel spread at player frame **28**. Go to **1024** to see the second pull at player frame **76**. Press `F12` to see the lighting and weave.
3. Expand `Flexora · Under the rim` in the Outliner. The spherical empty **Flexora · Rod contact** marks the contact point under load. The whole mesh `Flexora · Beech dowel` follows it. The axes named `Flexora · Pull target` record the input path. Use `Shift+Alt+Z` to toggle overlays. Orbit with the middle mouse button to compare the two positions from the side, then press `Numpad 0` for the camera.
4. Select **Flexora · Rod contact** and open **Object Properties → Custom Properties**. Read `force_N` for the magnitude of the reaction on the tip in newtons and `broken` for the cumulative number of stitches released during **this second pull**. Step back and forth with `←` and `→` through Blender frames **1023–1027**. Resistance starts to drop as more loops come free.

### Preview a small adjustment

At frame **1024**, choose Global transform orientation and select **Flexora · Rod contact**. In the 3D Viewport press `G`, `X` and type `0.002`. The entire rod shifts sideways 2 mm. The patch and upper yarn move with it. Press `Esc` to cancel, or confirm with Enter and press `I` over **Item → Location** to update the keyframe. Check the gap between the tip and fabric from the side.

This preview changes the support point while preserving the existing stitch count and reaction curves. To change which loops slip, edit the **target path**. For a small change, use the current project. For larger moves, regenerate the shot from the two-dowel file.

### Solve a new take in the existing project

1. Save a copy of the 1.9.0 close-up and keep the full Flexora source tree. At frame **1024** select the axes named **Flexora · Pull target**. Press `G`, `Y`, type `-0.002` and press Enter. From this angle, negative world Y points roughly toward the calf. Hover over **Item → Location** and press `I`. Change just this one key.
2. In the Scripting workspace, use **Text → Open** in the **Text Editor** to open `examples/mizi/retake.py` from the source tree. With the pointer over that editor, press `Alt+P`. The script samples target positions for player frames 49–96, then recalculates the released loops, reaction forces, rod contact positions and upper rim shape keys. Moving the target alone does not trigger a solve. If Blender cannot find `needle.py`, use **Open** to load the actual script from its source directory.
3. Select **Flexora · Rod contact** again. On a copy of the published take, `broken` falls from 46 to **44** at frame **1024** and from 59 to **55** at **1044**. Check the tip and shaft from the side for intersections with the rim, then save with `Ctrl+S`. The solve replaces the contact keys. Repeat any preview adjustments to the spherical empty afterward.

Use `retake.py` for small changes near the original path. It preserves the upper rim mesh and the number of loose strands. For larger moves, a new insertion angle or intersections, follow the first row below to rebuild the shot and check clearance.

| To adjust | What to edit | How to recalculate |
| --- | --- | --- |
| The full MIZI rim pull | Edit `poses` in `pull()` inside `examples/mizi/needle.py` | Run **`hook.py`** with the project saved by `render.py`, the same cache and a new output directory. This keeps frames 1–48 and the original mask. |
| The standalone fingertip swatch | Change the Location keys on the target whose name starts with `Tip`. Try lowering Z at frame 80 and pressing `I` over the field. | Select the torn mesh beginning with `03`. Choose **N → Flexora → Rim Pull · Two-Way Stitch Forces → Bake Rim Pull**. Watch the object beginning with `Response` and the panel’s dropped stitch count. |
| Your own separate garment mesh | On the copy created by the [arch tear tool](Arch-tear.md), animate the fingertip target’s Location. | Select the torn mesh and click **Bake Rim Pull**. Bake again after changing the path or material strength. |

### Compare a gentler pull

Each row of `poses` gives the player frame, the position along the line joining the corners of the opening, the height above that line and the outward lift. The last three values use millimeters in local coordinates. The lift follows the fabric’s outward normal, which differs from world Z.

Start again from the original trajectory. The script interpolates between poses 73, 76 and 79, so editing the middle pose also changes nearby frames. This is why the counts differ from the one-key edit in world coordinates above.

In `needle.py` find `(76, -7.0, 15.6, 25.0)` and change only the last value from `25.0` to `23.0`. Follow the first row of the table above, rendering `76 96` first. Both runs use the same local solver with just that one change.

| Target lift at frame 76 | Tip lift under load | Stitches released by frame 76 | Stitches released by frame 96 |
| --- | ---: | ---: | ---: |
| 25 mm, published shot | 21.09 mm | 46 | 59 |
| 23 mm, gentler pull | 19.49 mm | 39 | 50 |

In the original take, the reaction peaks at about **3.79 N** at frame 75. By frame 79, **59 stitches** have dropped across **14 columns**, up to **5 rows** deep. At frame 96 the dowel has cleared the fabric and the reaction is zero. Relative to the untouched upper edge at frame 49, the largest remaining rise of a rim vertex along world Z is about **6.09 mm**. These figures describe this animation model. Its material values have not been calibrated against real hosiery.

![Frame 96. After withdrawal the upper left edge stays open, with short new loops above and the original ladder below.](../docs/media/mizi-after.png)

### How the shot keeps the original weave

- **Contact and stitch release.** The `needle.py` script uses the add-on’s `nedo_cloth/hook_physics.py` solver on 33 columns and 17 rows at the upper rim. The tip uses the fingertip contact model with a 6.8 mm radius and a break load multiplier of 1.55. Pressure and friction act on the loops, which resist the rod in turn. Once damage at an exposed loop reaches the threshold, it slips and the next row takes the load. Released loops stay apart after withdrawal.
- **Patch and loose yarn.** The `hook.py` script samples positions, UVs, vertex colors and `FlexoraBind` from the original surface at player frame 48. It puts the weave on `Flexora · Lifted knit` and the edge and short runs on `Flexora · Rim threads`. The function `needle.slide()` locates the rim from the first intact stitch in each column. The function `fringe()` leaves short curved strands where loops have slipped. Shape keys store the changing opening. Geometry Nodes lift the patch around the contact point while the surrounding stocking stays fitted to the leg.
- **Dowel.** The `dowel.py` script creates a rounded beech dowel about 22 cm long with a radius of 6.8 mm. The shaft stays rigid as it follows the contact point. The `hook.py` script pivots the dowel around that point and checks the shaft against the fabric and yarn at each frame. During the turn it slides back up to 2.35 mm along its axis for clearance from the calf. The local solver handles contact at the rounded tip only. After changing the path, check the shaft against the leg and rim from the side.

If only the dowel moves when dragging the contact point, return to frame **1024** and select the spherical **Flexora · Rod contact** empty close to the upper rim. If only the spread plays, check for the identically named file in the `hook.py` output directory. If you see `Check shaft clearance`, inspect the target position around the reported frame and reduce the lift or sideways travel in that step.

[Create an opening on your own fabric](Arch-tear.md) · [Other fabric setups](Recipes.md) · [Troubleshoot caches and intersections](Troubleshooting.md)
