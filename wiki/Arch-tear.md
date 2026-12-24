# Spread a tear with two dowels and lift the rim with a fingertip

[简体中文](Arch-tear-zh.md) · [Wiki home](Home.md) · [Installation](First-bake.md) · [Panel and shortcuts](Panel.md) · [MIZI walkthrough](WhiteStocking-MIZI.md)

In the MIZI shot at [frame 28](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=28), two rounded wooden dowels stretch the knit apart. Watch the upper rim after they withdraw at [frame 48](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=48). One dowel slips under the curve, pulls outward and moves up. By [frame 76](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=76), loops beside the tip are coming loose. At [frame 96](https://recode2025.github.io/Flexora/?v=1.9.0&scene=mizi&lang=en&frame=96), the fabric settles against the leg with a new notch in the upper left edge.

[![At frame 28 the two dowels pull outward. Runs above and below the opening grow to different lengths.](../docs/media/mizi-spread.png)](../docs/media/mizi-spread.png)

**Start with the dowels.** Download the [two-dowel swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend), open it in Blender 4.5 or 5.2 and press Space. Skip to section 6 to edit the grips or read the stitch counts for each column. To start from a clean mesh, follow section 1, then choose section 6 for two dowels or sections 2–3 for a fingertip.

[![At frame 76 a single dowel lifts the upper rim and more stitches drop.](../docs/media/mizi-lift.png)](../docs/media/mizi-lift.png)

[![At frame 96 the dowel has withdrawn and the new notch remains in the upper left rim.](../docs/media/mizi-after.png)](../docs/media/mizi-after.png)

The [single-dowel close-up](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.9.0) covers MIZI frames 49–96. The rounded tip uses Flexora’s fingertip model with a contact radius of 6.8 mm. The entire dowel moves as the yarn resists the pull. In the panel, *fingertip* refers to the object controlling this contact point.

**Try the fingertip next.** Open the [fingertip swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend) and press Space. The orange ring and mint bead show how the knit resists the fingertip. Each practice file and the MIZI shot has its own timeline. These frames belong to the fingertip swatch.

- **Frames 1–46.** The two gold grips open up the ladder below the hole. The ladder remains when the grips let go.
- **Frame 66.** The orange ring marks the target position. The mint bead marks the position the fingertip reaches under load. The target rises 12 mm and the bead rises about 10.2 mm. The loops still hold.
- **Frame 80.** The target has moved 8 mm to the right and lifted 26 mm. The bead has risen about 23.6 mm. By frame 96 the fingertip has withdrawn and 46 stitches have dropped.

Both practice files play without the add-on. To change the fingertip motion, [install Flexora 1.9.0](First-bake.md). In the Outliner, find the object whose name starts with `Tip ·` and edit its **Location** keyframes. Select the torn mesh starting with `03 ·` and click **Bake Rim Pull**. Check how the `Response ·` object and the opening change. The exercises below use Blender’s built-in plane and run without CUDA, standalone Python or the MIZI character.

## 1. Cut an opening in a plane

1. In a new scene, select the default cube, press `X` and confirm deletion. Keep the default **Unit Scale** of **1**. Press `Shift+S` and choose **Cursor to World Origin**.
2. In Object Mode, press `Shift+A` and choose **Mesh → Plane**. The plane starts 2 m across. Press `S`, type `0.1` and press Enter for a square **200 mm** across. Leave the plane horizontal with the normal pointing along world +Z.
3. Press Numpad `7` for the top view and Numpad `.` to frame the plane. With the pointer over the 3D Viewport, press `N`, choose **Flexora** and expand **Arch Tear & Rim Pull**. This section works even if the panel below says **Runtime not ready**.
4. Keep the defaults and leave **Fingertip Contact** empty. Click **Create Arch Tear**. The source plane disappears. Zoom in near the cursor. Look for a horizontal opening, a ladder with two thick crossbars below it on the left and several short vertical runs on the right.
5. In the Outliner, expand the result with **Arch Tear** in its name and find **Flexora · Fingertip**. This sphere-shaped empty marks the point where the finger pad touches the upper left rim. The sphere is invisible in renders.

If it’s hard to judge height from above, hold the middle mouse button and orbit to an oblique view. For the next step, move only the fingertip control.

## 2. Lift the left side and slide to the right

These directions assume the horizontal plane from section 1 and the default **Global** transform orientation. Press `G`, press the axis key, type the value and confirm with Enter. Each move is **relative to the previous position**, in meters.

| Action | What to look for |
| --- | --- |
| Select **Flexora · Fingertip** and press `G` `Z` `0.010` | The fingertip rises 10 mm. The upper left rim and nearby strands lift with it. |
| Press `G` `X` `0.020` | The fingertip slides 20 mm to the right. The highest point moves to the upper right and the left side settles. |
| Press `G` `Z` `-0.010` | The contact point returns to the surface. The opening and ladder remain. |
| Press `G` `X` `-0.020` | The fingertip returns to its starting position. |

**Animate the lift.** At frame 1, hover over the fingertip’s **Location** field and press `I` to insert a keyframe. Repeat the first three moves at frames 9, 17 and 25 respectively. Keyframe **Location** after each move. Return to frame 1 and press Space, or step through with the arrow keys. With the torn mesh selected, you can also edit the same point under **Arch Tear · Live Lift → Position**.

**Let the fabric slip off.** Starting at the surface, raise the control 30 mm along +Z. At the default release height, the pull starts to weaken after about 20 mm. At 28 mm the rim drops back. Move the control close to the edge again to pick it back up. The live preview uses the current position, so you can scrub or play backward.

## 3. Compare a gentle lift and a hard pull

In section 2 you moved the **target** and Geometry Nodes previewed where the fabric would lift. Now you’ll keyframe that target and bake the force that each stitch exerts on the finger. Start with the plane in section 1 and the default opening width of **36 mm**. If you keyed the fingertip in section 2, click **Show Source Mesh** and create a fresh copy to keep the earlier keyframes out of this test.

1. Return the fingertip to the fabric surface. In **Output Properties**, set the frame rate to **24 fps** and the **scene** frame range to **1–48**. The bake samples the entire scene range.
2. Select the torn copy. In **N → Flexora → Position**, set the fingertip’s X to **−0.007 m** and Y to **0.011 m**. These coordinates are specific to the horizontal plane centered at the origin in section 1.
3. For each frame below, set Z to the **absolute position** in the table. Hover over **Position** and press `I`. Under **Rim Pull · Two-Way Stitch Forces**, set **Hook Engagement** and press `I` over that field too. Key both fields at every listed frame, even when a value stays the same. This holds the pose between keys. Keep the default Bézier interpolation.

| Frame | Fingertip target Z | Hook Engagement | Motion |
| --- | --- | --- | --- |
| 1 | 0 m | 0 | Bring the pad to the surface. |
| 5 | 0 m | 1 | Catch the upper rim from inside. |
| 11 | 0.007 m | 1 | Lift away from the surface. |
| 21 | 0.025 m | 1 | Continue pulling to 25 mm. |
| 26 | 0.025 m | 1 | Hold the target still and watch which stitches keep slipping. |
| 34 | 0 m | 0 | Withdraw the fingertip and let go. |
| 48 | 0 m | 0 | Allow the fabric to settle. |

On the torn copy, keep **Fingertip Radius** at **7 mm**, **Break Load Multiplier** at **1** and **Fingertip Stiffness** at **1**. Pause playback and click **Bake Rim Pull**. Step through with `←` and `→` and compare the two empties. **Flexora · Fingertip** holds the original target animation. The new **Flexora · Fingertip Contact** records the position under load.

**Check the result.** With these keys in Blender 4.5.12 and 5.2.0, the contact rises about **22.7 mm** by frame 21 and **34 stitches** have dropped. By frame 26, the target is still in the same place, yet the contact has moved another 1.2 mm outward and the count has risen to **39 stitches**. The remaining loops offer less resistance. At frame 48 the reaction force falls to zero and the notch stays open.

**Try a gentler lift.** Change only the target Z at frames 21 and 26 to **0.008 m** and replace the position keyframe at each frame. Click **Bake Rim Pull** again. The same plane bulges but drops **0 stitches**. If you get different results, check the location interpolation, unit scale, frame rate and **Hook Engagement** curve.

**Return for a second pull.** Extend the scene end frame past the first release. Adjust the target X and Y near the upper edge of the new notch. Key **Hook Engagement** at 0 on approach and 1 once the fingertip catches the rim, then lift again. Keep the first pull’s keys and rebake from the same scene start frame. Every bake starts from the original opening, so pressing the button twice with identical keys gives the same damage.

### Tune resistance and read the result

| Control | How to use it |
| --- | --- |
| Hook Engagement | 0 releases the edge and 1 holds it fully. Use 0 on entry and exit. Ramp up to 1 as the fingertip catches the rim. You can key this value on any frame. |
| Fingertip Radius (mm) | The default is 7. Increase it a little if the pad covers too few loops. This can change the contact area, forces and which stitches give way. |
| Break Load Multiplier | The default is 1. Try 0.8 for an easier tear or 1.3 to keep more loops intact with the same motion. |
| Fingertip Stiffness | The default is 1. Lower values let the yarn pull the contact farther from its target. Higher values keep it closer. |

The sidebar shows the total dropped stitch count and peak force for the **whole bake**. For a specific frame, select **Flexora · Fingertip Contact** and expand **Object Properties → Custom Properties**. Read `force_N` for the magnitude of the reaction force in newtons and `broken` for the cumulative count up to that frame. The hard pull on this plane peaks at about 3.63 N and the gentle lift at about 1.11 N. Use these estimates to compare animations. The material settings have yet to be calibrated against physical samples.

Rebake after changing the target motion, engagement, physics settings, frame range or frame rate. To drag the target freely again, click **Clear Rim Bake and Restore Preview**. This keeps the target animation and lower ladder.

## 4. Use your own stocking

**Check that the stocking has its own surface.** Temporarily hide it in the Outliner. If the leg disappears too, inspect the mesh and materials first. Flexora cuts a real hole in a copy of the selected surface. If the stocking and skin share a surface, prepare a separate stocking and an intact leg underneath, or follow the [MIZI material and fabric patch workflow](WhiteStocking-MIZI.md).

1. Pause at the pose you want. Select the outer stocking mesh with faces, press `Tab` for Edit Mode and press `3` on the main keyboard for face selection. Press `Alt+A` to deselect everything and select one face pointing toward the camera. Press `Shift+S`, choose **Cursor to Selected** and press `Tab` to return to Object Mode. The cursor marks the midpoint between the left and right corners of the tear. If modifiers deform the mesh, check that the cursor lies close to the visible surface.
2. Check the real size of the model. Flexora converts millimeters using **Scene Properties → Units → Unit Scale**. On a narrow garment, start with a 20 mm opening and allow room for the runs above and below it. Keep the cursor clear of cuffs, seams, sharp folds and places where front and back layers overlap.
3. Check the outward normals. Enable **Face Orientation** under **Viewport Overlays**. The outside should appear blue. On a vertical stocking the tool projects world Z onto the fabric to find the up direction. On a horizontal plane it uses world Y. Use **Rotate About Normal** to align the runs with the knit on an angled leg.
4. Set the controls below and click **Create Arch Tear**. Switch to Material Preview and move the fingertip in several directions. On a curve, lift along the local outward normal. Check contact from an oblique side view, since world Z may run along the length of the leg.

| Control | Default | Adjustment |
| --- | --- | --- |
| Opening Width (mm) | 36 | The distance between the two corners. Reduce it if the opening extends past the garment. |
| Arch Height / Width | 0.351 | The upper rim rises about 12.6 mm on a 36 mm opening. Try 0.30 for a flatter arch. |
| Ladder Offset | −0.265 | Measured in opening widths. Negative values move left, positive values move right and 0 puts the ladder near the middle. |
| Ladder Length / Width | 1.425 | The default ladder is about 51.3 mm long. Reduce the value to shorten it. A very short ladder loses its second crossbar. |
| Rotate About Normal | 0° | Rotate the entire opening and all runs around the fabric normal. |
| Fingertip Contact | Blank | Leave this blank to create an empty or choose an existing object to use its origin. |
| Fingertip Influence (mm) | 14 | Controls the width of the bulge in the live preview. A rim pull bake uses **Fingertip Radius**. |
| Release Height (mm) | 28 | Sets the slip distance for the live preview. In a rim pull bake, keyframe **Hook Engagement** to let go. |

To change the placement, shape or influence area, select the result, click **Show Source Mesh**, move the cursor or adjust the settings and create the tear again. **Show Last Result** returns to the most recent copy.

## 5. Attach the control to a modeled finger

A hand model often has its object origin at the wrist or the center of the body. Flexora samples the **world position** of the contact point. Place an empty on the finger pad to control exactly where it lifts the fabric.

1. Pose the finger near the upper rim and zoom in. In Object Mode, use `Shift+right-click` to place the cursor on the finger pad. Orbit to verify the depth. Press `Shift+A`, choose **Empty → Sphere**, name it `Index.Contact` and reduce its display size.
2. Make the empty follow the finger. For a separate finger mesh, select the empty, hold `Shift` and select the finger, then press `Ctrl+P` and choose **Object (Keep Transform)**. For a rigged hand, add a **Child Of** constraint to the empty. Set the armature as the target, choose the last index finger bone, click **Set Inverse** and check the position on the pad.
3. Put the 3D cursor back at the intended opening on the stocking. Select the stocking, assign `Index.Contact` to **Fingertip Contact** and create the tear. Animate the hand or finger bone so the pad catches the upper curve from inside, then lifts outward. If the contact drifts past the fingernail, correct the empty’s offset from the bone.

**Show the finger yielding under load.** The steps above provide the target motion. To show the solved motion, make the rendered finger follow **Flexora · Fingertip Contact**. For example, use a separate finger mesh with no location keys. At an unloaded start frame, align the pad with the solved contact, select the finger, hold `Shift` and select the contact. Press `Ctrl+P` and choose **Object (Keep Transform)**. Check the finger angle as it rises.

On a rig, a separate finger IK target can follow the solved contact. Keep `Index.Contact` on its original animation. Parenting that input to the solved output would feed the previous bake into the next one. Flexora supplies the pad position. You still control the knuckles and wrist and check the nails for intersections. For multiple fingers and fabric layers, see [finger collisions and physics bakes](Recipes.md).

## 6. Pull vertical runs with two dowels

### Vary the pull on the practice swatch

Open [Flexora-Spread-1.9.0.blend](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend). Playback works without the add-on. To change the resistance or keyframes, [install 1.9.0](First-bake.md) and save a copy of the scene.

1. Pause at frame **16** and check whether the loops still interlock under the light pull. At frame **32** the left dowel has moved farther than the right and 31 stitches have dropped. At frames **44–52**, the left target is 21 mm farther out and the right target is 16 mm farther out. Both targets hold still while the count rises from 73 to 83. **Grip Engagement** reaches 0 at frame **62**. By frame **72** the dowels have moved away and 83 stitches remain open.
2. In the Outliner, select the swatch mesh whose name starts with `03 ·`. In the 3D Viewport, open **N → Flexora → Two Dowels · Two-Way Stitch Forces**. At frame 52, note the left and right reaction forces and the stitch counts in each column.
3. Change **Release Strength** from 1 to 2 and click **Bake Two-Dowel Tear**. Keep both grip animations unchanged and compare the last frame. A higher strength makes the loops harder to release. In this file the count falls from **83 to 42**.
4. Restore **Release Strength** to 1. This time, change just the left dowel. At frame 44, select the target starting with `Pull.L`. In **Item → Location**, move X 3 mm toward the center, from −39 mm to −36 mm. Hover over **Location** and press `I`. Repeat the same edit at frame 52. Keep the `Pull.R` animation intact. Select the swatch again, rebake and check both reaction forces and each column’s count.

### Attach two grips to your own opening

Use the horizontal plane from section 1 with its default **36 mm** opening. The arch tool has already cut the main hole. The two grips let stitches release one by one in the main ladder and eight shorter runs, according to the load in each column.

1. Set the scene to frames 1–48 at 24 fps and move the 3D cursor to the world origin. In Object Mode, press `Shift+A` and choose **Empty → Sphere**. In **Object Data Properties**, reduce the display size to 0.002 m. Create two such empties and name them `Pull.L` and `Pull.R`.
2. Keyframe **Location** for both grips using the table. These are absolute positions. Keep Y and Z at 0. At each listed frame, set the first target’s position and press `I` over **Item → Location**, then repeat for the other target.
3. Select the torn copy. In the two-dowel panel set **Left Grip** to `Pull.L` and **Right Grip** to `Pull.R`. Follow the last column of the table and press `I` over **Grip Engagement** at each frame.

| Frame | Left X | Right X | Grip Engagement |
| --- | ---: | ---: | ---: |
| 1 | −0.018 m | 0.018 m | 1 |
| 12 | −0.021 m | 0.021 m | 1 |
| 22 | −0.021 m | 0.021 m | 1 |
| 32 | −0.039 m | 0.034 m | 1 |
| 40 | −0.039 m | 0.034 m | 1 |
| 44 | −0.039 m | 0.034 m | 0 |
| 48 | −0.018 m | 0.018 m | 0 |

Click **Bake Two-Dowel Tear**. Press `Shift+←` to return to the start and Space to play. Watch the gentle pull first, then the harder pull with more travel on the left. For another pull, extend the scene, key the grips to close and spread again, then rebake the whole sequence.

**Check the plane exercise.** Keep the default interpolation and **Release Strength** at 1. In Blender 4.5.12 and 5.2.0, both dowels encounter resistance by frame 22 but **0 stitches** have dropped. The count reaches **58** at frame 32 and **71** at frame 40. At frame 44 both forces fall to zero when the grips let go. The 71 dropped stitches stay open. This plane exercise has a different motion from the downloadable 72-frame scene.

**Why do runs stop at different lengths?** The target tells the dowel where to go. Resistance from the cloth pushes the tip away from the target. Each column has its own load-bearing loop. Once that loop releases, the next one takes the load. A gentle pull can leave some columns closed. Every release also changes the resistance felt by both dowels. The material parameters are estimates for animation and have yet to be calibrated against real fabric.

### Read the forces and stitch counts

- Select **Flexora · Left Dowel Contact** or **Flexora · Right Dowel Contact**, then expand **Object Properties → Custom Properties**. The `force_N` field gives that contact’s reaction force in newtons. The two forces can differ.
- Both contacts show the same cumulative count for the swatch in `broken`. Read `broken_0` for the main ladder, `broken_1` through `broken_4` for the upper columns and `broken_8`, `broken_5`, `broken_6`, `broken_7` for the lower columns from left to right. Press `→` to step through the bake and see which column starts or stops first.
- To animate a visible dowel, align its tip with the corresponding contact at the first frame. Select the dowel, hold `Shift` and select the contact, then press `Ctrl+P` and choose **Object (Keep Transform)**. Keep the original input targets independent. Rebake after changing their paths, engagement, strength, frame rate or scene range.
- This tool starts from an existing arch tear. To form the initial split and solve the motion of the whole sheet against colliders, follow the [MIZI proxy workflow](WhiteStocking-MIZI.md). To track yarn across a complete, intact knit from the start, see [individual stitches](Recipes.md).

## 7. Save the scene and check the limits

Choose **File → Save As**, reopen the file and scrub across the release. Hidden **Flexora · Stitch Displacement** objects store the upper rim motion. Keep them and the Geometry Nodes modifiers on the torn mesh. The result plays without the add-on. Keep any external textures and caches from the original scene with your project.

- The two-dowel bake evaluates each stitch in the main ladder and eight possible vertical runs. The opening’s original shape limits how far they can extend. The grip targets use object origins. Check the dowel geometry and leg intersections separately.
- A rim pull uses a local patch of **17 rows × 33 columns** along the upper edge. The finger pad applies pressure and friction, and the loops push back. As edge loops give way, the opening advances to the next row of interlocked stitches. It can only advance within that patch.
- The tear copy captures the visible mesh at the frame where you create it. It keeps the material slots, UVs and common color attributes. The source garment, armature and existing NeDO caches stay in place.
- Later character animation does not automatically transfer to this pose copy. If the leg keeps bending or changes pose, rig the fabric patch separately or use a simulation.
- The lighting, weave and amount of visible skin depend on the materials and geometry underneath. In the plane exercise, you see the background through the opening.

[Troubleshoot placement and contacts](Troubleshooting.md) · [Follow the MIZI close-up](WhiteStocking-MIZI.md)
