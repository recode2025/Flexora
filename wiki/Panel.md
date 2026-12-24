# Flexora panel guide and keyboard shortcuts

[简体中文](Panel-zh.md) · [Wiki home](Home.md) · [First bake](First-bake.md) · [Simulation recipes](Recipes.md) · [WhiteStocking_MIZI walkthrough](WhiteStocking-MIZI.md)

This guide uses the English interface in [Flexora 1.10.0](https://github.com/recode2025/Flexora/releases/tag/v1.10.0) and Blender’s default keymap. Move the pointer into the **3D Viewport**, press `N` and click **Flexora** in the sidebar. The controls depend on the active object.

- **First NeDO bake.** On a supported Windows x64 PC, click **Install Runtime**. Flexora takes care of Python and dependencies. If you see **Runtime ready**, you can start. See [requirements and installation](First-bake.md). The local tear tools work independently.
- **Source garment.** Adjust the fabric, vertex groups, grips and solver settings. If you select several meshes, the last one you select is usually active. Check the name in the panel.
- **Arch tear copy.** Assign two grips under **Two Dowels · Two-Way Stitch Forces** to pull runs above and below the hole. To lift just the upper edge, use **Rim Pull · Two-Way Stitch Forces**.
- **NeDO bake result.** The panel shows **Cache Ready**, a break count and milliseconds per frame. Click **Show Source Mesh** to edit the settings. For a joint bake, click **Show All Source Meshes**.
- **Empty, glove or armature.** Move the controls directly. To edit the cloth settings, reselect the garment in the Outliner. A glove is also a mesh, so check which object you are about to bake.
- **NeDO bake in progress.** The panel shows progress. Click **Cancel Bake** or press `Esc` to stop.

![Flexora sidebar with the MIZI.White proxy selected. Orange marks the grips, red the weak region and blue the pinned area.](../docs/media/mizi-panel-en.png)

The [MIZI simulation scene](WhiteStocking-MIZI.md) uses blue for pins, orange for the two hand groups and red for the weak region. In frames 1–48, the proxy supplies the grip paths and the first break. The two dowels and the loops around the tear then exert forces on each other. In frames 49–96, one dowel lifts the top edge from inside.

To check the fit, open the render project, go to **Blender frame 996** and select `body_base`. In the Shader Editor, open `StockingWhite · Flexora` and find the node group named `Flexora`. The second input controls the opening and the third controls the cross threads. Keep the character’s original vertex colors.

## Keyboard shortcuts

Flexora leaves the global keymap unchanged. Use the panel buttons to bake. The following Blender shortcuts may differ if you use the Industry Compatible keymap or have customized your own.

| Context | Keys | Action |
| --- | --- | --- |
| 3D Viewport | `N`, `Tab` | Toggle the sidebar, or switch between Object Mode and Edit Mode. Return to Object Mode before baking. |
| Mesh Edit Mode | Top-row `1`, `B`, `Alt+A` | Switch to vertex selection, box select, deselect all. On fitted cloth, check whether you also selected the back. |
| 3D Viewport | `Alt+Z` | Toggle X-Ray. Turn it on to select a full ring around a cuff. Turn it off to select a grip on the front. |
| 3D Viewport | Numpad `1`, `3`, `.` | Front view, right view, frame selected. In side view, check whether a grip enters the collider. |
| Immediately after creating a sample | `F9` | Adjust Last Operation. Change the grid size, hide the gloves or enable microfibers before another operation replaces these options. |
| 3D Viewport | `Shift+S`, `Shift+A` | Snap the 3D cursor to the selection, then add a grip empty in Object Mode. |
| Controller selected | `G`, `R`, `S` | Move, rotate or scale. Press `X`, `Y` or `Z` next to constrain the transform to one axis. |
| Pointer over a value | `I` | Keyframe a property such as **Object Properties → Transform → Location**. You can also right-click the field and choose **Insert Keyframe**. |
| Timeline | `Space`, `←`, `→` | Play or pause, step back, step forward. If Space opens Search, use the timeline’s Play button. |
| Project and rendering | `Ctrl+S`, `F12`, `Ctrl+F12` | Save, render the current frame, render the animation. Check the camera and output folder first. |

## Arch Tear & Rim Pull

Select a separate cloth surface in Object Mode. Expand **Arch Tear & Rim Pull** and set **Opening Width (mm)**, **Arch Height / Width**, **Ladder Offset** and **Ladder Length / Width**. Place the 3D cursor at the center of the opening. Leave **Fingertip Contact** blank and click **Create Arch Tear**.

Expand the result in the Outliner. Select `Flexora · Fingertip` and press `G` to lift it slightly along the outward surface normal. If you lift too far, the fabric slips off. To change the shape of the cut, click **Show Source Mesh** first.

### Rim Pull · Two-Way Stitch Forces

Make the torn copy active. Under **Arch Tear · Live Lift**, **Position** sets the fingertip’s target. Keyframe both **Position** and **Hook Engagement**. Click **Bake Rim Pull** to sample the scene’s frame range at its current frame rate. This runs inside Blender.

| Control | Default | How to adjust it |
| --- | ---: | --- |
| Hook Engagement | 1 | Hover over the field and press `I`. Use 0 on approach, ramp up to 1 as the fingertip catches the edge, then return to 0 before withdrawal. |
| Fingertip Radius (mm) | 7 | Sets the area touching the loops during the bake. **Fingertip Influence (mm)** and **Release Height (mm)** on the source affect only the live preview. |
| Break Load Multiplier | 1 | Lower it to release loops more easily. Raise it to keep more loops intact for the same gesture. |
| Fingertip Stiffness | 1 | Lower it to let the fabric hold the fingertip back. Raise it to keep the contact closer to the target. |

**Read the result.** The sidebar names the output object for the visible finger and reports total dropped stitches and peak reaction force. Select `Flexora · Fingertip Contact` and open **Object Properties → Custom Properties**. At the current frame, `force_N` gives the reaction force magnitude and `broken` gives the cumulative dropped stitches. These are estimates from a simplified fingertip and stitch model for animation.

Have the finger mesh or IK control follow that contact. Edit the motion on the original `Flexora · Fingertip` target and bake again.

**Return to the live preview.** Click **Clear Rim Bake and Restore Preview**. This preserves the target animation and the existing ladder.

### Two Dowels · Two-Way Stitch Forces

Select the generated arch tear mesh. Below the rim pull controls, assign two empties as targets for the dowels. After you edit either path, select the torn mesh again and click **Bake Two-Dowel Tear**.

| Control | What to do |
| --- | --- |
| Left Grip, Right Grip | Choose an empty at each end of the hole. Their positions on the first frame set the reference. Keyframe Location to pull them apart and bring them back. |
| Grip Engagement | The default of 1 holds the fabric. Hover over the field and press `I`. Key it down to 0 on release. The force falls away and dropped stitches stay open. |
| Release Strength | Start at 1. Raise it to make loops harder to pull free. Keep both paths and the frame rate fixed when comparing takes. |
| Bake Two-Dowel Tear | Sample the scene’s frame range and update the cloth patch, yarn and two contact objects. The local solve runs without CUDA. |

**Read the result.** Pause with the dowels apart. The sidebar shows both reaction forces and the cumulative number of stitches released in each column. To inspect the data, select `Flexora · Left Dowel Contact` or `Flexora · Right Dowel Contact` and open **Object Properties → Custom Properties**.

- `force_N` gives the reaction force magnitude on the selected dowel.
- `broken` gives the same cumulative total for the cloth on both contacts. Read either one.
- `broken_0` counts the main ladder. The upper columns run left to right from `broken_1` to `broken_4`. Below the opening, the order from left to right is `broken_8`, `broken_5`, `broken_6`, `broken_7`.

The force can drop to zero after release while the stitch counts remain. Parent the visible dowels to the contacts. Continue to key the two original grip targets when editing the motion. See section 6 of the [arch tear exercise](Arch-tear.md) for example keyframes.

**Compare the single dowel in the second half of MIZI.** A fingertip and a dowel can use the same contact model. In the [MIZI close-up](WhiteStocking-MIZI.md), `Flexora · Pull target` drives the calculation. The output `Flexora · Rod contact` moves the entire `Flexora · Beech dowel`. Recalculate this shot with its dedicated `retake.py` script. The panel workflow above applies to the add-on’s arch tears and standalone samples.

## Sample buttons

These buttons **create new objects at the 3D cursor**. If you have a garment ready, skip to the vertex groups below.

| Button | What it creates | What to inspect |
| --- | --- | --- |
| Hand Tear → Woven / Hosiery / Fishnet | A swatch pinned along the top, two hand controllers and, by default, gloves with finger collisions. Hosiery uses a sheet with cross threads. | Slip, release and recoil |
| Stretch → Woven / Hosiery / Fishnet | A swatch with the `Two-Way Stretch` shape key, pins and a weak region | Compare fabric presets and break thresholds with a repeatable stretch |
| Hand Tear · Knit Loops | A regular grid pinned at the top and bottom, 36 × 48 cells by default | Broken yarn ends and neighboring loops dropping in a close-up |

**Check your scene settings after trying a sample.** Hand Tear sets the add-on’s frame range to 1–48 and gravity to 1.5. Stretch runs for 48 frames from the scene start. Both use the scene frame rate. Check the frame range and gravity near the bottom of the panel before returning to your shot.

## Set up vertex groups on your garment

This exercise uses a thin, upright sheet facing front view, with world X across the fabric and Z up. For a curved surface, start with the [simulation recipes](Recipes.md). **Choose the fabric preset before tuning the settings.** Selecting a preset again resets its material values.

### Create four vertex groups

1. Select the cloth, press `Tab` for Edit Mode, then press the top-row `1`. In the Properties editor, click the green triangle for Object Data Properties and find **Vertex Groups**.
2. Press `Alt+A` to deselect all and `B` to box select the top row. Click `+` next to the group list, name the new group `Pin`, set Weight to `1.000` and click **Assign**. Deselect everything before creating each new group.
3. At mid-height, select a small connected patch just left of center. Create `Grip_L`. Assign weight 1 at the center of the fingertip patch, then select the outer ring and assign 0.4. Repeat on the right for `Grip_R`. Leave several columns free between the grips. Keep both groups clear of `Pin`.
4. Select a short vertical strip between the two grips. Create `Weak`. Try weight 0.8 down the center and 0.4 along the edges. Leave some fabric intact so you can see where the tear starts.
5. Check each group. Deselect all, click its name and click **Select**. If the group includes vertices on the back or under the other hand, select just those vertices and click **Remove** on the incorrect group. You can use your own names if you assign them consistently in the panel.
6. Press `Tab` for Object Mode. In Flexora, set **Pin Group** to `Pin`, enable **Allow Tearing** and set **Weak Region** to `Weak`. Assign the grip groups later.

| Control | How it works |
| --- | --- |
| Pin Group | Vertices with weight ≥ 0.5 follow the animation. Vertices below 0.5 move freely. Leave some vertices unpinned. |
| Material and Fracture → Pin Target | Leave blank to follow the source garment’s animation. Another animated mesh can drive the pins if its vertex count, order and topology match. |
| Collider | Choose a body or simplified mesh for the cloth to slide over. It needs faces, with stable topology and vertex order throughout the shot. |
| Weak Region | Weights run from 0 to 1. Higher weights make tearing easier. A strong pull can also tear the surrounding cloth. Painting weights alone leaves the surface intact. |
| Local Refinement | Sheet mode supports levels 0–2. Start at 1 with a weak region assigned. An empty group field means the entire garment gets subdivided. |

## Shape the opening and cross threads in a sheet bake

Below the object name, choose **Hosiery · Laddering**, turn off **Individual Stitches** and enable **Allow Tearing**. Set **Cross Thread Retention** above 0 to reveal the other thread settings.

| Control | What changes | First test |
| --- | --- | --- |
| Cross Thread Retention | Probability that a thread bridges a split | Try 1 to watch the load on the thread at each split. |
| Cross Thread Break Span | Average length at failure in multiples of the local edge’s original length | Start at the default of 6. Raise it if the threads near both ends break too. |
| Main Opening Size | How far around the first broken edge the threads fail early under tension | The default is 0. Try 0.52 and compare the center with both ends. This value does not measure the percentage of open area. |
| Plies per Cross Thread | Visible strands per load-bearing thread during playback | The default is 1 and the range is 1–6. Try 4 for a close-up. More plies increase playback geometry and cache size. |
| Yarn Radius (mm) | Base thickness for a single ply | With multiple plies, each visible strand gets thinner. |

Bake again after changing these values. **Main Opening Size** changes when threads fail. **Plies per Cross Thread** changes playback geometry only. For plies that break at different times, see the [microfiber settings for knit and fishnet](Recipes.md). To tune how far a hole closes after release, see section 6 of the [MIZI walkthrough](WhiteStocking-MIZI.md).

## Pull the cloth with controllers

Enable **Hand Tearing · Local Grip**. Set **Left Hand Group** to `Grip_L` and **Right Hand Group** to `Grip_R`. For one hand, leave both the other group and its controller blank. Every positive weight in either group counts as a grip. Keep the grips separate from each other and from all pinned vertices.

**Set the timing first.** All four fields use absolute timeline frames. Try this sequence on a flat swatch at 24 fps. The [MIZI two-dowel shot](WhiteStocking-MIZI.md) uses frames 2, 9, 31 and 36.

| Grab | Close Grip | Release | Let Go |
| --- | --- | --- | --- |
| Frame 1, contact starts | Frame 7, full grip strength | Frame 27, grip starts to ease | Frame 31, fully released |

If the shot starts at frame 101, use 101, 107, 127 and 131, then shift all controller keys forward 100 frames. To hold the cloth throughout, set **Release** to 0. **Let Go** disappears.

### Generate animated controllers

When a grip group has no matching controller, click **Create Pull Controllers**. Flexora places animated empties near the grips. For two hands, the empties move apart along the line between the two grip centers. Scrub the timeline to preview the motion. Bake to see the cloth deform.

The button fills only empty controller fields. Changing the four frame numbers afterward updates the grip timing while keeping existing animation curves. Edit those curves directly or clear a controller field and generate a new one. The old empty stays in the scene and existing gloves still follow it.

### Keyframe both hands yourself

1. At frame 1, select the cloth and enter Edit Mode. Select only the vertices in `Grip_L`. Choose `Shift+S` → **Cursor to Selected**. Return to Object Mode, choose `Shift+A` → **Empty → Sphere** and name it `Pull_L`. Repeat for `Pull_R`. If the spheres get in the way, reduce their display size.
2. Select `Pull_L`. In **Object Properties → Transform**, hover over **Location** and press `I`. Insert another key at the same position on frame 7 so the hand stays put while closing. Repeat for the right hand.
3. For a sheet about 30 cm wide facing world −Y, lift both grips 1 cm away from the surface on frame 11. At unit scale 1 with meters, press `G`, `Y`, type `-0.01` and press `Enter`. Key both locations.
4. At frame 18, move the left hand −0.04 m on X and the right hand +0.04 m on X. Key both locations. Keep them there and key again at frame 27. After frame 31, move the empties away from the fabric and insert new keys. These distances suit the flat exercise. On fitted clothing, lift along the local outward normal first to clear the body.
5. Reselect the cloth. Assign the two empties to **Left Hand Controller** and **Right Hand Controller**. Plain empties drive the grip alone, so turn off **Finger Collisions** for now. Click **Bake to New Object**. Check that the held vertices follow the controllers after the grip closes.

Rotation and scale also affect the grip. To twist or gather cloth, key those fields as well. Keep scale away from zero. If the grip slips, check vertex weights and timing first. Then try increasing **Grip Strength** (default 1.0) or **Pad Friction** (default 0.8). Setting either one to 0 removes the grip.

## Material and Fracture

Pick one behavior to watch and vary one setting at a time. The presets are starting points for animation. They have no calibration against physical tear tests.

| Parameter | How to tune it |
| --- | --- |
| Break Stretch Ratio | 1.42 gives a baseline of 42% extension beyond rest length. Direction, weak regions and fatigue also affect the break. If the cloth stays intact, try lowering the value by 0.05 per test. |
| Fatigue Time (s) | Tune this for gradual failure under sustained stretch. At 0, only the current stretch counts. |
| Crack Tip Propagation, Anisotropy | The first weakens material near a crack tip. The second guides a sheet tear along the selected grain. If a run veers sideways, check **Run Direction** first. |
| Strength Variation, Random Seed | Set the distribution of stronger and weaker patches. Keep the seed fixed between comparisons. |
| Breaks per Frame, Protect Pins | A low limit can delay a fast tear. Keep pin protection on at first and paint the weak region away from the pinned edge. |
| Areal Density (kg/m²), Stretch Stiffness, Area Stiffness, Bending Stiffness | Control mass per unit area, extension, area change and bending respectively. Individual stitches and net strands have their own yarn settings, so some fields disappear. |
| Friction | Controls slip against a collider. Use **Contact Friction** for fingers, **Pad Friction** for grips and **Interfiber Friction** between plies. |

## NeDO scene settings and baking

The scene shares **Quality** and the settings below it across garments. These preset values apply at 24 fps. Flexora adjusts preset substeps when the frame rate changes. Check the actual values above the bake button.

| Quality | Substeps per frame | Iterations per substep | Fracture checks per frame | When to use it |
| --- | ---: | ---: | ---: | --- |
| Quick Preview | 4 | 6 | 1 | Check direction and timing. |
| Balanced | 7 | 12 | 2 | Compare weak regions and fabrics. |
| Fine Bake | 12 | 24 | 4 | Check a fast pull before the final render. |
| Custom | Manual | Manual | At most the substep count | Hold the other values fixed and increase substeps to test for less clipping. |

- **Self-Collision · DAT** handles folds touching the cloth itself. Body, finger and microfiber contacts have separate controls.
- Turn off **Use Scene Frame Range** to set **Start** and **End** independently. Test a short interval from just before contact to just after release, then bake the longer shot.
- Under **Solver and Cache**, adjust **Collision Clearance (mm)**, downward **Gravity (m/s²)** and **Air Damping**. If the cloth floats, check clearance and scene units. If it keeps vibrating after release, add a little damping. Usually you can leave **Reuse CUDA Graph** and **Hide Source After Bake** enabled.
- Leave **Cache Directory** blank to create `NeDO_Cache` beside a saved project. When a hosiery sheet uses multiple visible plies, keep `rung_fibers.pc2` and `rungs.pc2` together in the same folder.
- **Bake to New Object** computes the active garment. For two interacting layers of yarn, use a [joint bake](Recipes.md). The reported milliseconds per frame measure solver time after warm-up. For a joint bake, this is the time for the whole group.

Next, try [knit loops, fishnet, broken plies and layered cloth](Recipes.md) or learn how to [fix errors, move caches and render an animation](Troubleshooting.md).
