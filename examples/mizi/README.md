# A stocking run on the original MIZI leg

[Frame 22 in the player](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=22) · [中文操作步骤](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Lossless frame 22](../../docs/media/mizi-detail.png) · [Bake and verification data](../../docs/validation/mizi.json)

![Same frame with the original stocking, the opening alone and the remaining cross threads](../../docs/media/mizi-comparison.jpg)

The original leg and stocking share a surface. Keep the original mesh, rig, UVs, vertex colors and lighting. Simulate the tear on a separate sheet and use its coverage to control the mix between fabric and skin in a copy of `StockingWhite`. This is a close-up of a fitted material. To see the cloth lift away from the collider, open the separate simulation take.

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

The script samples `body_base` at frame 996. In a separate scene it uses a 254 mm section of the calf as the collider. A sheet starts 2.4 mm above the surface to give the solver room for contact. Two animated controls pull on either side of a weak strip. Keep the resulting `MIZI-Take.blend` and its `NeDO_Cache` directory together for inspection.

### 2. Capture the opening and strands

```powershell
& $py examples/mizi/cover.py dist/mizi-take dist/mizi-coverage.png
```

The script projects every triangle in `cloth.pc2` into cylindrical coordinates. Only the segments in `rungs.pc2` that are alive in that frame contribute. The result is an 8 × 6 grid of masks. Red stores the opening with threads, green stores the rim and a short-range contact estimate, and blue stores the opening without threads. The mask contains no source textures. If you have several takes, pass the specific `NeDO_Cache/take_*` directory instead of its parent project.

### 3. Render from the original file

```powershell
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/render.py -- dist/mizi-coverage.png dist/mizi-fitted all
```

Use **the original scene** as the Blender input here. Replace `all` with `22` for a still or `i22 p22 22` for the three views above. Use a fresh output folder each time. The script saves `WhiteStocking_MIZI-Flexora.blend` with the new mask packed inside, a detail camera and the original `CameraMain`. It then renders the requested PNGs. The original world, lights, color management and EEVEE sampling are retained.

The material uses a reference position attribute named `FlexoraBind`. The original UV layer continues to drive the knit pattern. At close range a little extra shading inside the run suggests contact underneath the remaining threads. No cuts are made in the body mesh.

| Player | Blender | What to inspect |
| ---: | ---: | --- |
| 1 | 949 | Original weave, before the first break |
| 14 | 962 | First opening |
| 22 | 970 | Threads across the run |
| 31 | 979 | Grips fully released |
| 48 | 996 | Residual run after recoil |

In the Shader Editor, select `body_base` and locate **Flexora · 贴合抽丝** in `StockingWhite · Flexora`. Set **撕裂** to 0 to inspect the original material. With **撕裂** at 1, toggle **横丝** to compare the same opening with and without threads. The packed shot plays without the solver. To change the physical tear, edit the grips or groups in the take, bake again, then repeat steps 2 and 3.

## Encode the web clip

The 24 fps player shows two video frames per simulation frame. Extra holds at each end give the viewer time to see the intact and released poses.

```powershell
ffmpeg -framerate 12 -start_number 1 -i "dist/mizi-fitted/%03d.png" -vf "fps=24,tpad=start=10:start_mode=clone:stop=24:stop_mode=clone,format=yuv420p" -c:v libx264 -preset slow -crf 13 -g 24 -movflags +faststart dist/mizi.mp4
```

The example scripts are licensed under [GPL-3.0-or-later](../../nedo_cloth/LICENSE).
