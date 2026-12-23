"""Render a half-speed reel from a saved NeDO .blend and its adjacent PC2 files.

Run inside Blender in background mode, after opening the project. All changes
are in memory. ffmpeg is only needed for this optional showcase export.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import bpy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New H.264 MP4 file")
    parser.add_argument("--device", choices=("CPU", "CUDA", "OPTIX"), default="CPU")
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--whole-frames", action="store_true",
                        help="Hold each baked frame for two ticks. Avoid temporal interpolation at a rupture.")
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg"))
    opts = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if not bpy.app.background or not bpy.data.filepath:
        raise RuntimeError("Open a sample .blend with --background before running this script")
    if not opts.ffmpeg:
        raise RuntimeError("Provide --ffmpeg or add ffmpeg to PATH")
    out = opts.output.resolve()
    if out.exists() or out.suffix.lower() != ".mp4":
        raise ValueError(f"Choose a new .mp4 path: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    clips = [Path(bpy.path.abspath(m.filepath)) for ob in scene.objects
             for m in ob.modifiers if m.type == "MESH_CACHE"]
    if not clips or not all(f.is_file() for f in clips):
        raise ValueError("Missing PC2 caches. Keep NeDO_Cache next to the .blend")
    scene.render.engine = "CYCLES"
    scene.render.use_persistent_data = True
    scene.cycles.samples = opts.samples
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_file_extension = True
    if opts.device != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = opts.device
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == opts.device
        if not any(d.use for d in prefs.devices):
            raise RuntimeError(f"No {opts.device} device detected")
        scene.cycles.device = "GPU"
    else:
        scene.cycles.device = "CPU"
    with tempfile.TemporaryDirectory(prefix="nedo_preview_", dir=out.parent) as temp:
        directory = Path(temp)
        first = scene.frame_start
        stride = 1 if opts.whole_frames else 2
        count = stride * (scene.frame_end - first) + 1
        for i in range(count):
            scene.frame_set(first + i // stride, subframe=(i % stride) / stride)
            scene.render.filepath = str(directory / f"{i:04d}.png")
            if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
                raise RuntimeError(f"Render cancelled at sample {i}")
        movie = directory / out.name
        rate = scene.render.fps / scene.render.fps_base
        subprocess.run([opts.ffmpeg, "-hide_banner", "-loglevel", "error", "-framerate",
                        str(rate * stride / 2), "-start_number", "0",
                        "-i", str(directory / "%04d.png"), "-vf",
                        f"fps={rate},tpad=start_mode=clone:start_duration=0.4:stop_mode=clone:stop_duration=1",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "medium",
                        "-crf", "15", "-movflags", "+faststart", "-an", str(movie)], check=True)
        subprocess.run([opts.ffmpeg, "-v", "error", "-xerror", "-i", str(movie), "-f", "null", "-"],
                       check=True)
        movie.rename(out)
    print("NEDO_PREVIEW", out.name, out.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
