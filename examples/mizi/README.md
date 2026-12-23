# WhiteStocking_MIZI render study

[Watch frame 22](https://recode2025.github.io/Flexora/?scene=mizi&lang=en&frame=22) · [中文图文教程](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) · [Bake reports](../../docs/validation/mizi.json)

This example uses **your own local copy** of the vertex-color revision of `WhiteStocking_MIZI.blend`. The model and the resulting geometry are excluded from the repository. For a different model, follow the [manual workflow](https://recode2025.github.io/Flexora/wiki/WhiteStocking-MIZI.html) and adapt the dimensions and vertex groups.

## Bake the surface

Use Blender 5.2, a checkout of Flexora 1.5 and a [registered GPU runtime](https://recode2025.github.io/Flexora/wiki/First-bake.html). Run PowerShell from the repository root. Change the first two paths as needed. Each bake creates a new directory. The input file is only opened for reading.

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
$source = "D:\Models\WhiteStocking_MIZI.blend"
& $blender --background --factory-startup --disable-autoexec $source --python-exit-code 1 --python examples/mizi/bake.py -- dist/mizi-demo
```

The script evaluates `body_base` at the original frame 996. It copies a section of the calf, creates an outer shell, transfers the UVs and point colors, paints four groups and animates two grip controls. The new scene starts at frame 1. Keep `MIZI-Take.blend` and `NeDO_Cache` together.

To reproduce the first two panels below, repeat that command with `-- dist/mizi-intact --intact` and `-- dist/mizi-plain --no-threads` in place of `-- dist/mizi-demo`. In the intact take, the solver also skips local refinement.

![Intact, torn with cross threads off, torn with cross threads on](../../docs/media/mizi-comparison.jpg)

## Light and render

```powershell
& $blender --background --factory-startup --disable-autoexec dist/mizi-demo/MIZI-Take.blend --python-exit-code 1 --python examples/mizi/render.py -- dist/mizi-frames 64 100 all
```

The four arguments after `--` are a new output folder, Cycles samples, resolution percentage and frames. Replace `all` with `22` for one still or `12 22 31` for three. The script writes `MIZI-Studio.blend` next to the take, then renders the selected PNGs. It refuses to overwrite an existing studio scene. For more frames, open that scene and set the output path in Blender.

The clamps are added **after** the bake to show the grip animation. The white surface uses a procedural UV weave. This example simulates a sheet with residual cross threads. For individual yarns, try the [two-layer Blender sample](https://github.com/recode2025/Flexora/releases/download/v1.5.0/Flexora-Layers-1.5.0.zip).

## Encode the demo

With FFmpeg available in PowerShell, this turns 48 PNGs into the half-speed 24 fps clip used by the frame player. The extra holds at each end keep the first and last poses readable.

```powershell
ffmpeg -framerate 12 -start_number 1 -i "dist/mizi-frames/%03d.png" -vf "fps=24,tpad=start=10:start_mode=clone:stop=24:stop_mode=clone,format=yuv420p" -c:v libx264 -crf 16 -g 24 -movflags +faststart dist/mizi.mp4
```

The two example scripts are licensed under [GPL-3.0-or-later](../../nedo_cloth/LICENSE).
