# Your first bake with two gloves and a knit swatch

[简体中文](First-bake-zh.md) · [Wiki home](Home.md) · [Panel and shortcuts](Panel.md) · [Troubleshooting](Troubleshooting.md)

This exercise uses the two-hand animation included in Flexora 1.9.0. Start at frame 1 with every loop intact, play until the yarn breaks, then step backward to find the first stitch that slipped.

**Interface language.** Flexora follows Blender. For the labels in this guide, open **Edit → Preferences → Interface → Translation** and set **Language** to **English**. To follow the Chinese guide, select Simplified Chinese and enable **Interface**. You can switch while the file is open and keep any tears you have already created.

**Want to try a local tear first?** Open the [two-dowel swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Spread-1.9.0.blend) in Blender 4.5 or 5.2 and press Space. Watch how the runs above and below the opening grow as the dowels move apart. In the [fingertip swatch](https://github.com/recode2025/Flexora/releases/download/v1.9.0/Flexora-Arch-1.9.0.blend), compare the gentle lift at frame 66 with the harder pull at frame 80. Both files play without the add-on.

**Want to see two layers tear together?** Download the [two-layer scene with caches](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip). Extract the entire folder, keep `NeDO_Cache` in place, open `Flexora_Layers/Flexora_Layers.blend` and play frames 1–48. You can skip installation for playback. The exercise below uses a single layer.

## 1. Install Flexora in Blender

Check the version number in the upper right corner of Blender’s splash screen. Download the matching package and **leave the ZIP intact**.

| Blender version | Package | Where to install it |
| --- | --- | --- |
| 4.2 or later | [nedo_cloth-1.9.0.zip](https://github.com/recode2025/Flexora/releases/download/v1.9.0/nedo_cloth-1.9.0.zip) | Edit → Preferences → Add-ons → menu at the top right → Install from Disk |
| 3.6, 4.0, 4.1 | [nedo_cloth-1.9.0-legacy.zip](https://github.com/recode2025/Flexora/releases/download/v1.9.0/nedo_cloth-1.9.0-legacy.zip) | Edit → Preferences → Add-ons → Install |

Select the ZIP in the file browser. Once the installation finishes, search for **Flexora** and make sure its checkbox is on. Move the pointer over the 3D Viewport and press `N` to open the sidebar. Look for the **Flexora** tab on the right.

The packages keep the original `nedo_cloth` filename. If you downloaded the [1.5.0 bundle](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-1.5.0-Bundle.zip), extract the outer archive to get the 1.5.0 installers. To rebake the two-dowel scene with individual stitch forces, use 1.9.0 from the table. GitHub’s *Source code* archives cannot be installed through this menu.

**To cut a hole in your own fabric**, you can start here. In Object Mode, select a separate cloth mesh. Open **N → Flexora → Arch Tear & Rim Pull** and click **Create Arch Tear**. Animate two empties moving apart. On the torn copy, assign them to **Left Grip** and **Right Grip** and click **Bake Two-Dowel Tear**. To lift just the upper rim, keyframe the fingertip target’s position and **Hook Engagement**, then click **Bake Rim Pull**. The [plane exercise](Arch-tear.md) walks through a gentle lift and a harder pull. Both local tools run inside Blender without CUDA.

## 2. Set up the NeDO runtime

The following steps cover Windows. To bake the two-glove exercise, you need an NVIDIA GPU, a driver with CUDA 13 support and a standalone 64-bit installation of Python 3.12, 3.13 or 3.14. If an earlier version already registered a working NeDO runtime, try section 3. Several Blender versions can share the same runtime.

### Install from Flexora preferences

Open **Edit → Preferences → Add-ons** and expand **Flexora**. The add-on checks for a runtime and CUDA in the background. Leave **NeDO Runtime Python** blank to use the registered environment, or select an existing environment’s `Scripts\python.exe`.

If the runtime is missing, allow Blender to go online and click **Install Runtime**. Flexora looks for standalone Python automatically. If it cannot find yours, select its `python.exe` under **Installer Python**. The first installation downloads PyTorch and other dependencies. Continue to section 3 once you see **Runtime ready**. If the check fails, see [runtime troubleshooting](Troubleshooting.md).

### What if my older package has no runtime buttons?

Both 1.9.0 packages in the table include the runtime controls. If you prefer to keep an earlier installation, you can register a runtime manually.

1. Download [setup_runtime.py](https://github.com/recode2025/Flexora/releases/download/v1.9.0/setup_runtime.py) and note the folder where you saved it.
2. Open that folder in File Explorer. Type `powershell` in the address bar and press Enter to open a terminal in the same folder.
3. Run the first line below. Check that the version is one of the supported versions above and that the last number is `64`. Then run the second line.

```powershell
python -c "import sys, struct; print(sys.version.split()[0], struct.calcsize('P') * 8)"
python .\setup_runtime.py
```

The first run downloads PyTorch and other dependencies. Wait for `Registered for NeDO Cloth` and `NeDO Python`, then copy the path to `python.exe` from the last line. The installer creates a separate environment under `%LOCALAPPDATA%\NeDOCloth\runtime-v1` and leaves Blender’s bundled Python in place.

Back in Blender, open **Edit → Preferences → Add-ons** and expand **Flexora**. Leave **NeDO Runtime Python** blank to use the registered environment. If the panel still reports a missing runtime, enter the path you copied and check that it points to the correct executable. For errors from the setup script, see [runtime troubleshooting](Troubleshooting.md).

## 3. Create the swatch

1. Start a new General scene. Select the default cube, press `X` and confirm deletion so the cube won’t hide the swatch at the origin. Keep the camera and light.
2. In **Output Properties**, set the frame rate to **24 fps** and the frame range to **1–48**. Press `Ctrl+S` and save the scene in a new folder such as `KnitTest/KnitTest.blend`. The bake will write its cache beside the file.
3. Go to frame 1. Check that the top left of the 3D Viewport says **Object Mode**. Press `N` and choose **Flexora → Hand Tear · Knit Loops**. Flexora places a swatch, two animated controls and a pair of gloves at the 3D cursor.
4. The default swatch has **36 × 48** cells with both the top and bottom edges pinned. Press `F9` immediately after creation to change the grid. For the first bake, keep the defaults and leave **Microfibers** off. Press Numpad `1` for the front view and Numpad `.` to frame the selection. Without a numpad, use **View → Viewpoint → Front** and **View → Frame Selected**.
5. In the sidebar, look for **Hosiery · Laddering** under the swatch name. **Individual Stitches** should be enabled and **Stitches per Edge** set to 1. The estimate should read **1,728 stitches**. At this point the source mesh looks like a continuous sheet. The bake will reveal the individual strands.

![The new swatch is a solid sheet. The sidebar shows Individual Stitches enabled and an estimate of 1,728 stitches.](../docs/media/first-swatch-en.png)

If you see **Select a garment mesh in Object Mode**, you may have selected a controller. In the Outliner, select the mesh with **Knit Hand Tear** in its name.

## 4. Bake and play the result

1. Pause playback and select the swatch. Near the bottom of the panel, set **Quality** to **Balanced**. Check for **48 frames · 7 substeps × 12 iterations** above the bake button. The sample sets Flexora’s bake range to frames 1–48 and gravity to 1.5.
2. Click **Bake to New Object**. The sidebar shows sampling, NeDO startup and solver progress. The first bake compiles the kernels. Keep the scene open while you wait. To stop, press `Esc` or click **Cancel Bake**.
3. When you see **Cache Ready · Frames 1–48**, press `Ctrl+S`. Flexora selects the result and hides the source mesh by default. Scroll in to see how the yarn loops interlock.
4. Click Play in the Timeline or press Space. Pause and press `←` or `→` to move one frame at a time. If playback is slow, type these numbers into the current frame field.

| Frame | What to look for |
| --- | --- |
| 1 | The top and bottom edges are pinned. The loops in the middle are intact. |
| 7 | Both grips close. The fabric starts to gather around the fingertips. |
| 13–24 | Watch the loops stretch between the hands, then look for broken yarn and dropped stitches. The first break depends on the solve. |
| 27, 31 | The hands begin to release at frame 27 and let go completely at frame 31. The swatch springs back. |

![Frame 18 of the bake. The gloves pull the knit apart in the center and the sidebar shows Cache Ready.](../docs/media/first-bake-en.png)

The light gray background makes the loops easier to see at frame 18. The **7 breaks** and **28 dropped stitches** under **Cache Ready** count events across the whole bake. You won’t necessarily see 7 holes in this frame. Look for the loose strands just to the right of the left glove’s fingertips.

## 5. Change one setting and bake again

Select the result and note the break and dropped stitch counts in the sidebar. Click **Show Source Mesh**, turn off **Allow Tearing**, leave everything else unchanged and click **Bake to New Object**. Compare frame 18 in both results. The hands still stretch the cloth in the second bake, but the break count should be 0. This lets you see which motion the controllers supply and where the solver breaks the yarn.

Each bake creates a new object and cache. **Show Last Result** switches visibility. To see a change in settings, bake again. Save, reopen the file and scrub the Timeline to check that Blender can still find the cache.

Next, [set up your own grips and keyframes](Panel.md) or [work through the WhiteStocking_MIZI shot](WhiteStocking-MIZI.md). In the [full animation](https://recode2025.github.io/Flexora/media/mizi.mp4?v=1.9.0), two rounded dowels pull the fabric apart, then one lifts the upper rim. You can also [watch just the rim pull in frames 49–96](https://recode2025.github.io/Flexora/media/mizi-rod.mp4?v=1.9.0).
