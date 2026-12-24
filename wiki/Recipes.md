# Choosing a simulation for your shot

[简体中文](Recipes-zh.md) · [Wiki home](Home.md) · [First bake](First-bake.md) · [Paint weights and animate grips](Panel.md) · [Troubleshooting](Troubleshooting.md)

Start with the closest view in the shot. If you can see the print but individual loops are too small to distinguish, use a sheet. Add yarn geometry when the camera needs to see loops interlock, slip free or break one ply at a time.

| What you want to see | Which tool to use | What to prepare |
| --- | --- | --- |
| Two dowels spread an existing opening and pull runs along separate columns | [Two-dowel tear](Arch-tear.md), section 6 | Create an arch tear and assign two animated grips. Works without CUDA. |
| A fingertip lifts the curved rim from inside and tears the upper edge | [Rim pull](Arch-tear.md), section 3 | Use a separate mesh with faces and place the 3D cursor. Flexora can create the fingertip control. Works without CUDA. |
| Yarn catches the fingertip halfway through a pull, then releases under greater tension | [Bake Rim Pull](Arch-tear.md) | Key the target position and hook engagement. For a single finger in a fixed-pose close-up. Works without CUDA. |
| Cloth splits under tension while keeping its print | Woven Cloth | A single layer of faces with fairly even edge lengths |
| Fitted hosiery develops a ladder with fine strands across the gap | Hosiery · Laddering with Individual Stitches off | Simulate a separate stocking mesh directly. If the leg and stocking share a surface, see [WhiteStocking_MIZI](WhiteStocking-MIZI.md). |
| Yarn bends into loops that slip free one stitch at a time | Hosiery · Laddering with Individual Stitches on | A regular quad grid with consistent row and column directions |
| Net openings narrow, strands snap and free ends recoil | Fishnet · Individual Strands | An actual network of edges or a surface suitable for conversion into a diamond net |
| Plies in one yarn break in sequence in a close-up | Individual stitches or fishnet with Microfibers and Full 3D Ply Collisions | Get the motion right with a single bundle first. |
| The same hands pull two interacting garments | Full 3D Ply Collisions on both garments, then a joint bake | Two source meshes, their own vertex groups and shared or separate controllers |

The settings below apply to [Flexora 1.10.0](https://github.com/recode2025/Flexora/releases/tag/v1.10.0). Bake again after changing physics settings. Keep the motion, frame rate, quality and random seed fixed while comparing results.

[![Woven cloth, a hosiery sheet and a diamond net under the same direction of stretch](../docs/media/fabrics.jpg)](https://recode2025.github.io/Flexora/?v=1.10.0&scene=fabrics&lang=en&frame=27)

[Compare the three swatches frame by frame](https://recode2025.github.io/Flexora/?v=1.10.0&scene=fabrics&lang=en&frame=27). Look for the diagonal split, the surviving cross threads and the individual net strands snapping.

## 1. Start a tear at a specific spot in woven cloth

**Try the sample.** Click **Stretch → Woven** and bake at **Balanced** quality. The left and right edges move apart. Pause at the first split and check whether it starts along the slanted weak strip in the center.

**Use your own mesh.** Choose **Woven Cloth** and enable **Allow Tearing**. Pin one end and pull the other with a controller, or drive pins at both ends in opposite directions with shape keys. Paint a narrow vertex group named `Weak` where you want the split to start. Try 0.8 in the center and 0.4 at the edges. Assign it to **Weak Region**. Start with **Break Stretch Ratio** at **1.42**, **Crack Tip Propagation** at **0.30** and **Anisotropy** at **0.12**.

The weak region changes local strength. If both endpoints of an edge have weight 1, this setting reduces the baseline breaking strain by 72%. A sufficiently tight pull can still tear the surrounding cloth. To steer the tear, narrow the weak region first, then decide whether to increase anisotropy.

**Check the mesh density.** Zoom in. If the split can only turn along a few very long triangle edges, assign the weak region and set **Local Refinement** to 1. If the whole center tears through at once, shorten the weak region or lower its weights while keeping the other values fixed.

## 2. Keep the original print and vertex colors on a hosiery sheet

Find the stocking in the Outliner. Hide it briefly, then show it again. If the leg also disappears, check whether the two **share a single surface**. Tearing a mesh that uses a material to depict the stocking will split the leg in the baked result too.

The [MIZI walkthrough](WhiteStocking-MIZI.md) uses a copy of the calf surface in a separate simulation project. A local fabric patch gives height to the area lifted by the two dowels. The opening and cross threads are projected onto a copy of the original material. The original UVs and vertex colors still control the weave where the knit hugs the leg.

**If the stocking has its own mesh**, follow these steps to see folds form as the fabric lifts away from the leg.

1. Save a copy. Go to the bake start frame. Temporarily disable Solidify and any excessive viewport subdivision. Check from the side and fix any cloth already inside the body. For rigged garments or shape keys, the visible shape at this frame becomes the starting pose.
2. Choose **Hosiery · Laddering**. Turn off **Individual Stitches**. Pin the cuff or waistband. Assign a leg or simplified body mesh as the **Collider**. Face its normals outward and keep its topology constant through the animation.
3. Paint a small grip group on each side. Animate the controllers lifting the fabric clear of the body, then pulling apart along the surface. See the [panel and grip guide](Panel.md) for the keys. Between the two patches, paint a weak strip that fades from the center toward its edges.
4. Check the active UV map. For **Run Direction**, choose **UV · V Axis** if the stocking length runs vertically in UV space, or **UV · U Axis** if horizontally. Without valid UVs, Flexora falls back to local Z. You can also choose a local object axis directly.
5. Try the values below. If the mesh is already dense enough around the split, set **Local Refinement** to 0.

| Setting | Starting value | What to look for |
| --- | ---: | --- |
| Break Stretch Ratio | 1.68 | If the cloth splits as the grips close, raise the threshold or reduce the weak weights near the grips. |
| Anisotropy | 0.82 | If the run turns 90°, try switching U and V first. |
| Local Refinement | 1 | Give the crack more paths through the weak region. |
| Cross Thread Retention | 0.75 | Raise it to 0.9 for more strands across the opening. Try 0 for a comparison without them. |
| Cross Thread Break Span | 6 | Measured in original edge lengths near the split. Try 8–10 to let threads stretch farther before breaking. |
| Main Opening Size | 0.52 | Threads near the first break fail earlier. Set to 0 to compare against the original uniform break span. |
| Plies per Cross Thread | 4 | Show four plies per thread during playback. Tune the motion with one ply and rebake with more once the breaks look right. |
| Yarn Radius (mm) | 0.13 | Sets thread thickness. Check garment scale before judging it in the render. |

The **Hand Tear → Hosiery** sample makes cross threads easy to see with retention **0.92** and a break span of **9**. The sheet keeps material slots, UVs and common color attributes. A separate child object displays the cross threads. If the thread color looks wrong, check whether the first nonempty material relies on the original surface UVs.

**To open the middle while keeping fine strands at both ends**, keep the grip motion fixed and set **Cross Thread Retention** to 1. Bake with one ply and **Main Opening Size** at 0. Click **Show Source Mesh**, change **Main Opening Size** to 0.52 and bake again. Count the threads that snapped near the first split. If they all broke, increase **Cross Thread Break Span** to leave the ends more slack. Switch to four plies and bake again for the close-up.

The [MIZI shot](WhiteStocking-MIZI.md) uses a break span of 28 edge lengths and a main opening size of 0.52. Of 21 cross threads, seven in the center snap. The 14 surviving threads appear as 56 plies in the proxy cache. For the close-up, a local calculation also tracks dropped stitches along the vertical columns as the dowels spread. Broken threads on the proxy and dropped stitches near the opening have separate counts.

**Does the opening nearly close after release?** Check the last frame. If the threads broke, try a longer break span. If the threads survived but the edges moved back together, see section 6 of the [MIZI walkthrough](WhiteStocking-MIZI.md). It shows how to retain some lateral stretch for display while letting the cloth settle against the leg.

## 3. Follow individual stitches as they slip free

Start with **Hand Tear · Knit Loops** as a reference. Your mesh needs a continuous quad grid. Remove triangles, isolated vertices, loose edges and any edge shared by three faces. Inspect the evaluated mesh after modifiers, especially Triangulate. A stocking tube can close all the way around. For a toe or heel with many poles, consider a regular patch for the close-up. Separate patches stay separate unless you join their seams.

- Choose **Hosiery · Laddering** and enable **Individual Stitches**. Align **Wale Direction** with the stocking length. Set **Stitches per Edge** to 1.
- **Loop Interlock** defaults to **0.65**. Check whether intact loops beside the break slip out. To let more loops release along the same column, lower this value slightly and rebake.
- The knit hand tear sample uses **Break Stretch Ratio** of **1.49**, **Yarn Bend Resistance** of **0.22** and **Yarn Radius** of **0.30 mm**. After choosing the hosiery preset on your mesh, check these three settings, especially the diameter relative to the loop size.
- A yarn break severs the strand. A dropped stitch releases the interlock between rows. One yarn break can release several stitches, so the sidebar counts the two events separately.

**Stitches per Edge** values of 1, 2 and 3 put 1, 4 and 9 stitches on each quad respectively. At 1, a 36 × 48 grid starts with 1,728 stitches and 20,736 dynamic nodes. At 2 it has 82,944 nodes. Tune the motion before increasing density. This mode disables sheet cross threads and local refinement.

## 4. Build a fishnet from edges or faces

**For an existing network of strands**, choose **Fishnet · Individual Strands → Original Mesh Edges**. Faces are optional. Every edge becomes one segment, including diagonals from triangulation. Zoom in after baking to see two independent ends form at each break.

**For a quad stocking tube**, choose **Fishnet · Individual Strands → Diamond Net from Faces**. Flexora connects adjacent edge midpoints. Include complete edges in the pin group and leave gaps between grip groups. Source mesh density sets opening size. A transparent diamond texture alone cannot carry a separate load on each strand.

Start with **Break Stretch Ratio** of **1.65** and **Yarn Radius** of **0.48 mm**. If the openings flatten into lines under tension, increase **Knot Shear Resistance** gradually. Try the hand tear sample’s **0.025**, then vary it between 0.01 and 0.05. At 0, the net can narrow freely.

## 5. Pull an opening with dowels or fingers

### Spread the tear with two dowels and watch the runs grow

Start with the [two-dowel swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend). Select the swatch whose name starts with `03 ·`. Under **Two Dowels · Two-Way Stitch Forces**, check the left and right reaction forces and dropped stitches per column. For your own cloth, set up grips as in section 6 of the [arch tear exercise](Arch-tear.md).

1. Pull the two targets outward from opposite ends of the opening. Move one side a little farther and see which columns start to release first.
2. Keep **Grip Engagement** at 1 while pulling and lower it to 0 as the dowels let go. Raise **Release Strength** to leave shorter runs for the same motion.
3. Click **Bake Two-Dowel Tear** and step forward with `→`. As one loop slips free, the next stitch takes the load. The shape you chose when creating the tear limits the length of each run.

### Catch the rim with one fingertip and extend the tear

For a fixed-pose close-up, create an [arch tear](Arch-tear.md). Move `Flexora · Fingertip` to preview the lift. Bake on the torn copy to let the knit resist the finger and keep the new opening after release.

1. Animate the fingertip target’s location. Approach the upper edge from inside the hole. Lift along the outward surface normal and move slightly toward the intact loops above it.
2. Hover over **Hook Engagement** and press `I`. Use 0 before entry, 1 while hooked and 0 again before withdrawal. Click **Bake Rim Pull**.
3. Have the visible finger follow the output `Flexora · Fingertip Contact`. For a lift only, shorten the upward motion or raise **Break Load Multiplier**. To extend the tear again, key another pull from the new edge and rebake the full range.

At [frame 76](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=76), a rounded dowel lifts the loops. Check the outline after it slides out at [frame 96](https://recode2025.github.io/Flexora/?v=1.10.0&scene=mizi&lang=en&frame=96). This method computes only the loops around the upper rim. For an intact garment with every stitch in motion, see section 3.

[Full animation](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.10.0) · [Single-dowel close-up](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.10.0) · [MIZI controls and how to recalculate the shot](WhiteStocking-MIZI.md)

### Let several fingers touch a garment

**Hand Tearing · Local Grip** makes selected vertices follow a controller. **Finger Collisions** lets nearby cloth move around each finger. For fingers brushing the surface, enable finger collisions alone. For a sustained pinch and pull, also set up grip groups.

On the garment, enable **Finger Collisions** and choose a setup for your hands.

| Hand source | Setup |
| --- | --- |
| Built-in sample gloves | Leave **Finger Collection** blank. Flexora reads joint data from the sample gloves under the grip controllers. |
| Existing hand rig | Put the armature in a dedicated collection and assign it to **Finger Collection**. Examples of recognized deform bones include `DEF-f_index.01.L`, `RightHandThumb1` and `LeftHandIndex1`. Each bone’s head and tail define a capsule axis with a default radius of 8 mm. |
| Custom finger proxies | Create an empty for each finger segment. Align local Z along the segment and drive it with the hand rig or keyframes. Put these empties in their own collection and select it under **Finger Collection**. |

An empty’s half-length defaults to its display size. For precise values, open **Object Properties → Custom Properties** and set `nedo_half_length` and `nedo_radius`. With scene unit scale and object scale both at 1, values of 0.012 and 0.006 give an axis length of 24 mm and a radius of 6 mm. Assign the same nonnegative integer `nedo_finger_id` to every segment on one finger. Use a different number for each finger. Keep grip controllers out of the collection and its children because Flexora also reads nested empties.

Start with **Finger Clearance** at **0.4 mm** and **Contact Friction** at **0.45**. Leave **High-Speed Sweeps** enabled for individual stitches and fishnet. After baking, check the first number under **Finger contacts**. If it is zero, confirm that the proxies actually reach the cloth during the shot. Sheet mode checks vertices, so a fingertip can still pass through the center of a large triangle on a sparse mesh.

## 6. Break the plies in a yarn at different times

Select a source mesh using individual stitches or fishnet strands. These settings appear only in yarn modes.

1. Enable **Microfibers**. Try **Plies per Yarn** at **4**, **Interfiber Friction** at **0.35** and **Twist** at **24 turns/m**. Watch the plies slide along the yarn. Use 0 turns/m for untwisted plies.
2. Enable **Full 3D Ply Collisions** and set **Fiber Collision Passes** to **3**. Each ply has its own 3D path. Try 4–6 passes for dense overlaps. **Self-Collision · DAT** controls cloth self-contact separately.
3. Enable **Allow Tearing** and check **Independent Ply Breaks**. **Ply Strength Variation** defaults to **0.16**, or 16%. At 0, differences in load and slip can still make plies snap at different times. Turn off **Independent Ply Breaks** to break the whole bundle together.
4. Enable **Separate Ply Geometry** and bake to see individual plies and broken ends during playback. Turning it off reduces cache size and display cost while preserving the ply simulation.

The results count different events. **Broken plies** is the cumulative total of individual failures. **Partial breaks** counts bundles with some plies broken and others still carrying load at the last frame. **Staggered breaks** counts bundles that lost plies in at least two separate events. A whole bundle counts as broken only when its last ply fails.

## 7. Bake a fishnet over a knitted layer

To inspect the result first, download the [1.5.0 two-layer scene and caches](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip). Extract the whole archive and open `Flexora_Layers/Flexora_Layers.blend`. To build it yourself, use the following settings from the release sample.

1. In a new empty scene, put the 3D cursor at the world origin. Set unit scale to 1, frames to 1–48 and frame rate to 24 fps. Save the project. Click **Hand Tear · Knit Loops**. Keep the gloves, finger collisions and 36 × 48 grid. Name the mesh `01 · Inner Knit` and set its Y location to **0.002 m**. Record the object names in **Left Hand Controller** and **Right Hand Controller**.
2. Keep the cursor at the origin. Click **Hand Tear → Fishnet**, immediately press `F9`, set the grid to **36 × 48** and turn off **Show Sample Gloves**. Name the mesh `02 · Outer Net` and set Y to **−0.002 m**. The outer layer starts with only the top pinned. In Edit Mode, select the bottom row and assign it to the existing `Pinned` group at weight 1.
3. Return to Object Mode. Give the outer layer the same left and right controllers as the inner layer. Keep the outer layer’s own grip vertex groups. You can hide the two unused empties from the second sample in the Outliner. On both garments, enable **Finger Collisions** and **High-Speed Sweeps**. Leave **Finger Collection** blank so both use the inner layer’s gloves.
4. Apply the values in the table below. On both garments, enable **Microfibers**, **Full 3D Ply Collisions**, **Allow Tearing**, **Independent Ply Breaks** and **Separate Ply Geometry**. Set **Quality** to **Balanced**, **Gravity** to 1.5 and **Air Damping** to 4. Give the inner layer a red material and the outer layer a cyan material to tell them apart.
5. In Object Mode, select only these two source meshes. Hold `Shift` to add the second and keep one of the two active. Under **Fiber Contacts Across Objects**, check for **4 iterations** and click **Bake 2 Garments Together**. The **Bake to New Object** button above it computes only the active garment.

| Layer | Yarn Radius | Break Stretch Ratio | Plies per Yarn | Twist | Fiber Collision Passes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Inner knit | 0.33 mm | 1.70 | 4 | 32 turns/m | 4 |
| Outer net | 0.53 mm | 1.55 | 4 | 32 turns/m | 4 |

**Check the joint bake.** Select either result and look for **Joint bake × 2** and **Cross-object contacts**. If the layers meet during the shot, the contact count should be positive. Repeated contacts between the same pair of segments at different times count separately. Each garment has its own break statistics. The timing covers the whole group. When the garments use different collision pass counts, the joint bake uses the highest value.

[![Joint bake of the knit lining and outer fishnet](../docs/media/layers.jpg)](https://recode2025.github.io/Flexora/?v=1.10.0&scene=layers&lang=en&frame=16)

[Go to frame 16 of the layer demo](https://recode2025.github.io/Flexora/?v=1.10.0&scene=layers&lang=en&frame=16) and press the right arrow once to inspect the next frame.

**Compare the release cache.** Extract the [1.5.0 complete bundle](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-1.5.0-Bundle.zip) and open `Flexora.html`. In the single-bundle close-up at frame 16, the fourth ply of outer net strand 913 has snapped. The other three still hold. At frame 17 all three break. These frame numbers belong to the supplied bake. Changes to the motion, mesh or environment can shift the timing in your own cache.

[Fix clipping, recover caches and render an animation](Troubleshooting.md) · [Back to the Wiki](Home.md)
