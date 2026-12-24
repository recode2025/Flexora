# Troubleshoot a bake, move a cache and render a shot

[简体中文](Troubleshooting-zh.md) · [Wiki home](Home.md) · [Install and bake](First-bake.md) · [Panel and shortcuts](Panel.md) · [Simulation recipes](Recipes.md)

For a local tear, go straight to **Arch tears and dowels** or **Rim pulls** below. Both work without the NeDO runtime.

For a NeDO bake, save a new scene, click **Woven** on the **Stretch** row and bake 48 frames at **Balanced** quality. If this fails too, check the runtime and logs. If only your garment fails, work in a copy. Turn off finger collisions and microfibers, check the starting mesh, pins and animation, then restore one option at a time.

## Missing controls and disabled buttons

| Symptom | What to check |
| --- | --- |
| Pressing `N` does not show Flexora | Put the pointer in the 3D Viewport. Open **Edit → Preferences → Add-ons** and check that Flexora is enabled. Use the regular ZIP for Blender 4.2 and later, the legacy ZIP for 3.6, 4.0 and 4.1. |
| Only sample buttons appear | Press `Tab` to return to Object Mode. Select the source garment mesh. An empty, armature or camera cannot be the active object. |
| The panel shows only **Cache Ready** and statistics | The result is selected. Click **Show Source Mesh** or **Show All Source Meshes**. |
| Blender cannot find a standalone NeDO runtime | Check **NeDO Runtime Python** in the add-on preferences. A path entered here takes priority over the registered one. Clear a stale path to try automatic detection. |
| The bake button is missing | Read the warning at the bottom. **End** must follow **Start**, the grip interval must overlap the bake and each hand group must match its controller. |
| The panel asks you to pause playback | Stop the timeline, then click **Bake to New Object**. |
| No joint bake button | Enable **Individual Stitches** or choose **Fishnet · Individual Strands** on the active mesh. Enable **Microfibers** and **Full 3D Ply Collisions**. In Object Mode, select at least two source garments that meet these conditions. Deselect the body, gloves and previous results. |

## Arch tears and dowels

Start with the [flat plane exercise](Arch-tear.md). Raise the fingertip **10 mm** along Z. You can test this entirely inside Blender.

| Symptom | What to check |
| --- | --- |
| No **Create Arch Tear** button | Check that Flexora 1.9.0 is enabled. In Object Mode select the source mesh and expand **Arch Tear & Rim Pull**. |
| The opening extends beyond the cloth or overlaps itself | Place the cursor on a continuous, fairly flat part of the outer surface, away from edges and folds. Reduce the opening width, then shorten the ladder. |
| The background shows through the hole | The leg and stocking may share one mesh. Keep a complete leg beneath a separate stocking surface. The [MIZI example](WhiteStocking-MIZI.md) shows how to handle a shared surface. |
| The finger moves in live preview but the rim stays still | Locate the origin of **Fingertip Contact** near the upper arc. Move it from the surface along the outward normal. The influence falls to zero beyond **Release Height** or too far from the arc. |
| The round fingertip disappears in a render | The generated control is an empty. Attach the contact to a modeled finger as shown in the exercise. The finger mesh provides the visible surface. |
| No **Bake Two-Dowel Tear** button | With 1.9.0 enabled, select the torn copy in Object Mode. Look below the rim pull for **Two Dowels · Two-Way Stitch Forces**. The section is hidden on a dowel, a grip or the source garment. |
| Both dowels move but both forces stay at zero | Set **Grip Engagement** to 1 during the pull. Check that the two grip targets are distinct, the scene includes the motion and their lateral spacing increases. Moving them together translates the fabric. Keep the torn copy uniformly scaled and leave its scale constant during the bake. |
| There is resistance but the runs stop growing | The load may be too low. Keep the motion, reduce **Release Strength**, bake again and check each column. A column with no loops left cannot grow further. |
| The dowels show no resistance or edits leave the tear unchanged | Attach the visible dowels to the left and right **Dowel Contact** objects. Edit the input grip keys, select the torn mesh and bake again. Keep the inputs independent of the output contacts. |
| The character walks away from the tear | Creation copies the current pose. Bind the copy separately if it must follow the character. The animation, modifiers and original cache stay on the source. |

## Rim pulls

Repeat the [stronger pull on a plane](Arch-tear.md). Use the default **36 mm** opening. Move the target along Z from 0 to **25 mm**, hold it for a few frames and lower it. Select the torn copy and click **Bake Rim Pull**. Read the peak force and dropped stitch count in the sidebar.

| Symptom | What to try |
| --- | --- |
| Live preview works but there is no bake control | Enable 1.9.0, return to Object Mode and select the **Arch Tear** mesh copy. If the yarn, fingertip or preview modifier is missing, create a new tear on the retained source. |
| Dragging the target no longer moves the rim | The baked result is playing. Update the keys and click **Bake Rim Pull**. To drag the target interactively, choose **Clear Rim Bake and Restore Preview**. |
| The peak is zero | Include the lift in the scene frame range. Keep the target origin close to the upper rim. **Hook Engagement** should be near 1 as you move along the outward normal. Animate the input target. |
| The force rises but no stitches drop | A gentle pull can do this. Try holding for a few frames or pulling farther. Then try **Break Load Multiplier** at 0.8. Change one thing per bake. |
| Stitches drop before the finger enters | **Hook Engagement** defaults to 1. Key it at 0 before entry, 1 near the rim and 0 before withdrawal. Check the interpolation between those keys. |
| A second pull erases the first | Every bake starts at the scene start frame. Keep the first action and append the second. Bake both from the beginning. |
| The cloth responds but the finger moves freely | The two spheres show the input and the response. Attach a separate finger or IK target to the responding fingertip. Lower **Fingertip Stiffness** if it feels rigid. Check for a circular dependency. |
| The nail or knuckle cuts through the cloth | This tool models one finger pad. In side view check the origin, lift direction and knuckle angle. Adjust the pose or **Fingertip Radius**. For a full hand see [finger collisions](Recipes.md). |
| Shared mesh data or inconsistent scale | The rim and cross threads each need independent mesh data. Back up the scene and check for linked duplicates. Apply any nonuniform scale to the source before generating another copy. |
| No PC2 file for the pull | Hidden **Flexora · Stitch Displacement** objects hold the motion of the upper rim. Keep them and their modifiers. Save the entire `.blend` file. |

**The first MIZI shot still shows fingers or the older runs.** Extract the [1.9.0 source](https://github.com/recode2025/Flexora/archive/refs/tags/v1.9.0.zip). Follow [section 6 of the MIZI guide](WhiteStocking-MIZI.md) to run `cover.py`, `render.py` and `hook.py` again on the same proxy cache. Installing the add-on leaves existing masks, yarn and dowel animation intact. To change the first break or the initial pull distance, edit the two controllers in the simulation scene and rebake the sheet. To experiment in the panel, open the [two-dowel swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend).

**The dowel misses the upper rim in the second MIZI shot.** Open the full close-up saved by `hook.py` and go to Blender frame **1024**. Check that `Flexora · Beech dowel` follows `Flexora · Rod contact`. To change the stitch count, keyframe `Flexora · Pull target` and run `retake.py` as shown in [section 8](WhiteStocking-MIZI.md). Moving the rod mesh alone offsets it from the contact.

## Check the Windows runtime

A new NeDO bake needs an NVIDIA driver that supports CUDA 13 and standalone 64-bit Python 3.12–3.14. Skip this section for cache playback.

### Check from Blender

Expand **Flexora** under **Edit → Preferences → Add-ons** and wait for detection to finish.

- If **Install Runtime** is unavailable, wait for any bake to finish and allow online access under **Preferences → System**. Select a standalone interpreter under **Installer Python** if detection fails.
- If the installed environment fails detection, click **View Log**. Point **NeDO Runtime Python** at its `Scripts\python.exe` and click **Check Again**.
- Before **Uninstall Runtime**, stop bakes in other Blender windows. Confirm the path carefully. Removing the shared runtime affects all Blender versions using it. External environments can be unlinked. Baked caches remain intact. Clear **Managed Runtime Only** to restore discovery of external environments.

### Check with the standalone script

If an older add-on lacks runtime controls, [install the matching ZIP](First-bake.md) or use the standalone script.

1. Open the folder containing [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.9.0/setup_runtime.py). Type `powershell` in the File Explorer address bar and press Enter.
2. For a first install, run `python .\setup_runtime.py`. For an existing installation, run the following command to check the default environment and register the interpreter again without downloading dependencies.

```powershell
python .\setup_runtime.py --verify-only
```

3. For a custom environment, replace the example directory below with the folder containing `pyvenv.cfg`. The script accepts the folder for `--env`. Blender expects the full path to `Scripts\python.exe` in that folder.

```powershell
python .\setup_runtime.py --env "D:\FlexoraRuntime" --verify-only
```

4. Compare the printed `NeDO Python` path with the add-on preferences. The registration file is `%LOCALAPPDATA%\NeDOCloth\python-v1.txt`. A source checkout defaults to the project’s `.venv`. A standalone download uses `%LOCALAPPDATA%\NeDOCloth\runtime-v1`.

**Python command missing.** In PowerShell, use the full path to a standalone 64-bit interpreter, for example `& "D:\Python314\python.exe" .\setup_runtime.py`. Keep solver libraries separate from Blender’s bundled Python.

**First compilation appears stuck.** Check whether the current `worker.log` is still growing. New meshes and options can trigger kernel compilation. If the log shows a CUDA Graph capture error, select the source mesh, open **Solver and Cache**, turn off **Reuse CUDA Graph** and retry. The solver still requires CUDA.

## Cloth falls, intersects or refuses to tear

| Symptom | What to try |
| --- | --- |
| The entire garment falls | Check **Pin Group**. Keep at least one ring of vertices with weights of 0.5 or higher. If the body supports the cloth, set **Collider**. A **Pin Target** moves only the pins. |
| The hand groups overlap | In Edit Mode deselect everything, then use **Select** on each vertex group in turn. Even a tiny positive weight counts as a grip. Remove stray vertices from the wrong group and exclude pins. |
| The controllers move but the cloth slips out | Turn on **Hand Tearing · Local Grip**. The controllers should still be at the edge when the grips close and remain closed through the fast pull. Increase the center weights first, then adjust **Grip Strength** and **Pad Friction**. |
| Changing the close frame leaves the gloves unchanged | Existing controllers keep their location, rotation and scale curves. Move the corresponding keys together. Retiming the demo gloves also requires moving the keys on the `Release` shape key. |
| A painted weak zone stays intact | Check **Allow Tearing**, the relative motion of the grips and **Protect Pins**. Move the grips apart before gradually lowering **Break Stretch Ratio**. Moving both in the same direction can drag the whole sheet. |
| A large patch disintegrates at grip closure | Look for intersections on frame 1, sudden controller jumps or a mesh at the wrong scale. Narrow the weak region and temporarily disable fatigue. Restore settings one by one. |
| Fingers pass through the net | Check the size and direction of the finger capsules. A custom hand needs deform bones or empty proxies. Enable **High-Speed Sweeps** for individual stitches and nets. Increase substeps for fast gestures. |
| The body pokes through the cloth | Check collider normals, initial separation and discontinuities between frames. Use a smooth proxy with fixed topology. Adjust **Collision Clearance** in small steps relative to model size. Refine sparse contact areas first. |
| **Contact iteration limit reached** | Inspect the most compressed frames. After ruling out deep initial overlap, try increasing **Fiber Collision Passes** from 3 to 4–6. For fast action, increase substeps first. |
| Statistics show broken plies but the yarn looks intact | Enable **Separate Ply Geometry** and rebake. A centerline cache lacks the earlier motion of each ply. |
| Two garments work alone but intersect when layered | Select both sources and click **Bake 2 Garments Together**. Separate caches have no record of contact between the garments. |

## Meshes and materials

**The mesh needs quads or the knit direction changes abruptly.** Inspect modifiers enabled in the viewport. Triangulation, solidifying a surface and irregular poles can disrupt the stitch grid. Disable the modifiers on a copy. To keep the original map, silhouette and cross threads, try **Hosiery · Laddering** with **Individual Stitches** off.

**Overlapping triangles, zero-area faces, loose vertices or non-manifold edges.** On a copy, inspect duplicate faces, isolated points and edges shared by three faces. For garments with faces, use **Mesh → Clean Up** on loose geometry and recheck UV seams and pin groups. An edge-only net needs its loose strands. If the collider or pin target changes topology, turn off dynamic remeshing and arrays that change count over time. Vertex order must stay constant.

**The pattern or vertex colors change after baking.** Sheets carry the initial material slots, per-face materials, UVs, smoothing flags and supported color attributes. Point and corner colors become corner attributes, interpolated on the original triangles where the mesh is refined. Check shading driven by vertex groups, custom normals and other custom attributes separately. Stitches, net strands and retained cross threads use the first nonempty material. The original sheet UVs do not become yarn UVs. Test with a solid color to isolate texture dependencies.

**The source overlaps the result.** Check **Hide Source After Bake** and the eye and camera icons in the Outliner. The result is a new object in world space. The source retains the armature and shape keys. Applying the same deformation to the result can deform it twice.

## Move the NeDO cache to another computer

Save the `.blend` before baking. By default the cache goes into `NeDO_Cache` beside the project, with a new `take_…` directory per bake. Unsaved scenes use Blender’s local data directory. To choose another location, enter an absolute path under **Solver and Cache → Cache Directory** or use `//NeDO_Cache` in a saved project.

```text
KnitTest/
  KnitTest.blend
  NeDO_Cache/
    take_…/                  single garment
      cloth.pc2
      rungs.pc2              retained cross threads, if present
      fibers.pc2             exported ply geometry, if enabled
    take_…/                  a separate joint bake
      object_0000/
        cloth.pc2
        fibers.pc2
      object_0001/
        cloth.pc2
        fibers.pc2
```

The example shows playback files only. Each material produces a different set. The **NeDO · PC2** modifier points to the active file. With separate ply geometry, the main result reads `fibers.pc2`. A child object reads `rungs.pc2` for sheet cross threads.

1. On the original computer, select the result and inspect the path in **NeDO · PC2**. A leading `//` means it is relative to the project. Flexora prefers relative paths for a saved project on the same drive as the cache.
2. Press `Ctrl+S`. Copy the `.blend`, the entire `NeDO_Cache` folder and all external textures. Preserve their relative locations.
3. Open the copy on the other computer. Check the first frame, the start of the tear and the last frame. If the mesh is still, check the modifier on each result and its cross-thread children. Browse to the right file if an absolute path broke. Check both `take_…` and `object_…` because several files may be named `cloth.pc2`.
4. Check that the modifier uses scene frames, starts at the first baked frame and has a frame scale of 1. Keep modifiers that change vertex count out of the stack above the cache. Save and reopen the repaired copy.

If space is tight, shorten the frame range, disable unnecessary ply geometry and start at one stitch per edge. A PC2 file takes roughly **32 + 12 × cached vertices × frames** bytes. Leave space for temporary samples too. Back up old caches and check that no project still references them before removing any.

## Render a video

1. Open the approved take and go to the widest opening. Press `Numpad 0` to inspect the camera. Add a camera with `Shift+A` in Object Mode if needed. If the swatch looks too far away, compose the view in the 3D Viewport and choose **View → Align View → Align Active Camera to View**.
2. Enable the result, gloves and lights for rendering. Press `F12` for a test frame. Inspect the broken ends, shading and lighting. Check for an extra copy of the source.
3. In Output Properties, set resolution, frame rate and range. Start with the original timing, for example 24 fps and frames 1–48. Choose PNG and a fresh output path such as `//render/shot_`. Render with `Ctrl+F12`. Completed frames survive an interruption.
4. For MP4, create a Video Editing project at the same resolution and frame rate. In the Sequencer use **Add → Image/Sequence** and select the PNGs in filename order. Place the strip at frame 1 and set the last frame. Pick a separate output path, **FFmpeg Video**, **MPEG-4** and **H.264**. Render the animation.
5. Watch the result. If intersections appear only with motion blur, compare a render with blur off. PC2 interpolates linearly between frames. Checking integer frames misses some subframes. To sample more often, retime the action and grip keys for a higher frame rate and bake again.

## Find the error in the logs

Open `worker.log` inside the latest `take_…` directory. When the solver exits with an error, `error.json` often gives a shorter explanation. An input rejected in the sidebar may have no log yet. Look in `job.json` for settings and `result.json` for fracture events and statistics. For a joint bake the take root holds group data and each `object_0000` or similar subdirectory holds garment details.

- `grip.slipped_out` counts vertices that slipped free. `grip.vertices` counts all gripped vertices.
- `fingers.contact_ids` lists fingers that actually made contact.
- A positive `fiber_collision.clearance_budget_hits` points to densely tangled areas worth inspecting.
- `mean_ms` is the average solve time per frame. The 48-frame exercise measures frames 3–48. Installation, startup, scene sampling, disk writes and rendering are excluded.

When you [report an issue](https://github.com/recode2025/Flexora/issues), include the Blender and add-on versions, GPU, steps, last few lines of the error and the smallest scene that reproduces it. Check logs for local paths and private project details before posting.
