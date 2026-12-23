"""Benchmark the actual glove animation in the NeDO_Stitches showcase.

Run with the independent NeDO Python, for example
python scripts/benchmark_stitches.py --blender /path/to/blender --dense --repeat 3
"""
import argparse
from dataclasses import asdict, replace
import gc
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter


SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1]
sys.path.insert(0, str(ROOT))
MATERIALS = ("STOCKING", "FISHNET")


def capture_in_blender(directory):
    """One fresh Blender instance, both hands and all 48 samples per fabric."""
    import bpy
    sys.path.insert(0, str(SCRIPT.parent))
    from make_stitches import add_sample, nedo_cloth, setup
    from nedo_cloth.capture import Capture
    from nedo_cloth.properties import read_settings

    if not bpy.app.background:
        raise RuntimeError("Capture requires Blender in background mode")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    try:
        context = bpy.context
        context.preferences.view.use_translate_new_dataname = False
        scene = context.scene
        plane = setup(scene)
        for side, fabric in zip((-1, 1), MATERIALS):
            obj = add_sample(scene, plane, side)
            cfg = read_settings(scene, obj)
            if cfg.fabric != fabric or not cfg.grip or not cfg.finger_collision:
                raise ValueError(f"Expected a two-hand contact sample for {fabric}")
            folder = directory / fabric
            folder.mkdir()
            capture = Capture(scene, obj, cfg, folder)
            try:
                while not capture.advance(context):
                    pass
            finally:
                capture.close()
        (directory / "blender.json").write_text(json.dumps({
            "version": bpy.app.version_string, "build": bpy.app.build_hash.decode(),
        }), encoding="utf-8")
    finally:
        nedo_cloth.unregister()


def capture(blender, directory):
    from nedo_cloth.runtime.settings import PROTOCOL, Settings

    executable = Path(blender).expanduser()
    if executable.is_dir():
        executable /= "blender.exe" if os.name == "nt" else "blender"
    exe = str(executable.resolve()) if executable.is_file() else shutil.which(str(executable))
    if not exe:
        raise FileNotFoundError(f"Blender executable not found: {blender}")
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        env.pop(key, None)
    for key in ("CONFIG", "SCRIPTS", "EXTENSIONS", "DATAFILES", "RESOURCES"):
        path = directory / key.lower()
        path.mkdir()
        env["BLENDER_USER_" + key] = str(path)
    env.update(PYTHONUTF8="1", CUDA_VISIBLE_DEVICES="-1")
    subprocess.run([exe, "--background", "--factory-startup", "-noaudio", "--python-exit-code", "1",
                    "--python", str(SCRIPT), "--", "--capture-to", str(directory)],
                   env=env, check=True, timeout=300)
    inputs = {}
    for kind in MATERIALS:
        request = json.loads((directory / kind / "job.json").read_text(encoding="utf-8"))
        cfg = Settings(**request["settings"])
        if (request["protocol"] != PROTOCOL or cfg.fabric != kind or cfg.stitch != (kind == "STOCKING")
                or cfg.start != 1 or cfg.frames != 48 or cfg.fps != 24):
            raise ValueError(f"Unexpected capture settings for {kind}")
        inputs[kind] = cfg
    return json.loads((directory / "blender.json").read_text(encoding="utf-8")), inputs


def cases(inputs, dense, fibers=False, spatial=False, breaks=False):
    from nedo_cloth.runtime.settings import QUALITY

    sources = list(inputs.values())
    if dense or fibers or spatial or breaks:
        sources.append(replace(inputs["STOCKING"], stitch_detail=2))
    for source in sources:
        if spatial or breaks:
            steps, iterations, checks = QUALITY["BALANCED"]
            for count in (4, 8):
                for enabled in (False, True):
                    yield "BALANCED", replace(
                        source, substeps=steps, iterations=iterations, checks=checks,
                        finger_collision=True, swept_contact=True, microfibers=True,
                        fiber_count=count, fiber_geometry=False, fiber_collision=enabled or breaks,
                        fiber_breaks=breaks and enabled)
            continue
        if fibers:
            steps, iterations, checks = QUALITY["BALANCED"]
            for sweep, strands in ((False, 0), (True, 0), (True, 4), (True, 8)):
                yield "BALANCED", replace(
                    source, substeps=steps, iterations=iterations, checks=checks,
                    finger_collision=True, swept_contact=sweep, microfibers=bool(strands),
                    fiber_count=strands or source.fiber_count, fiber_geometry=False)
            continue
        for quality, (steps, iterations, checks) in QUALITY.items():
            for enabled in (False, True):
                yield quality, replace(source, substeps=steps, iterations=iterations,
                                       checks=checks, finger_collision=enabled)


def load_mesh(directory, cfg):
    import numpy as np
    from nedo_cloth.runtime.mesh import Mesh

    mesh = Mesh.load(directory / cfg.fabric, cfg)
    # These two small captures fit in RAM. Release their file maps before
    # constructing any solver graphs, including on Windows.
    for name in ("hands", "fingers", "pins", "body"):
        value = getattr(mesh, name)
        if isinstance(value, np.memmap):
            setattr(mesh, name, np.array(value, copy=True))
    return mesh


def verify_capture(directory, inputs, dense, fibers=False, spatial=False, breaks=False):
    """Check the converted yarn graph and motion streams without loading CUDA."""
    import numpy as np
    from nedo_cloth.runtime.fracture import Net
    from nedo_cloth.runtime.stitches import Stitches

    for quality, cfg in cases(inputs, dense, fibers, spatial, breaks):
        if quality != "BALANCED":
            continue
        mesh = load_mesh(directory, cfg)
        topology = (Stitches if cfg.stitch else Net)(mesh, cfg)
        if not mesh.grip.any(axis=0).all() or (mesh.fingers is not None) != cfg.finger_collision:
            raise ValueError("Missing grip mask or unexpected finger stream")
        count = 0
        if cfg.finger_collision:
            count = mesh.fingers.shape[1]
            if len(np.unique(mesh.fingers[0, :, 2, 1])) != 10 or np.array_equal(mesh.fingers[0], mesh.fingers[17]):
                raise ValueError("Expected animated proxies for ten fingers")
        if cfg.stitch and topology.loops != 36 * 48 * cfg.stitch_detail**2:
            raise ValueError("Unexpected number of stitches")
        print("CAPTURE", cfg.fabric, "vertices", len(mesh.rest), "segments", len(mesh.edges),
              "capsules", count, "held", np.count_nonzero(mesh.grip),
              "sweep", cfg.swept_contact, "fibers", cfg.fiber_count if cfg.microfibers else 0, flush=True)


def measure(directory, network, quality, cfg):
    import numpy as np
    import torch
    from nedo_cloth.runtime.engine import Simulation

    device = next(network.parameters()).device
    gc.collect()
    torch.cuda.synchronize(device)
    torch.cuda.reset_peak_memory_stats(device)
    started = perf_counter()
    mesh = load_mesh(directory, cfg)
    simulation = Simulation(mesh, cfg, network)
    torch.cuda.synchronize(device)
    prepare = 1000 * (perf_counter() - started)
    timings = []
    for index in range(1, cfg.frames):
        started = perf_counter()
        x = simulation.frame(index)
        torch.cuda.synchronize(device)
        timings.append(1000 * (perf_counter() - started))
        if not np.isfinite(x).all():
            raise ArithmeticError(f"Non-finite {cfg.fabric} frame {cfg.start + index}")
    steady = timings[1:]
    top = simulation.topology
    stitches = top.report() if cfg.stitch else None
    fingers = simulation.digits.report() if cfg.finger_collision else None
    contacts = fingers["contact_ids"] if fingers else []
    return dict(
        fabric=cfg.fabric, quality=quality, stitch=cfg.stitch, stitch_detail=cfg.stitch_detail,
        grip=cfg.grip, finger_collision=cfg.finger_collision, graph=cfg.graph,
        swept_contact=cfg.swept_contact, microfibers=cfg.microfibers, fiber_count=cfg.fiber_count,
        spatial=cfg.fiber_collision, fiber_iterations=cfg.fiber_iterations,
        fiber_breaks=cfg.fiber_breaks, fiber_variation=cfg.fiber_variation,
        fiber_collision=simulation.spatial.report() if simulation.spatial is not None else None,
        fibers=simulation.fibers.report() if simulation.fibers is not None else None,
        substeps=cfg.substeps, iterations=cfg.iterations, checks=cfg.checks,
        predictor=simulation.options.initialization, solver_builds=simulation.rebuilds,
        strand_sweeps=getattr(simulation.solver.energy, "sweeps", 0),
        initial_vertices=len(mesh.rest), final_vertices=len(top.rest), physical_links=len(top.bonds),
        grip_stats=simulation.grasp.report(), fingers=fingers, stitches=stitches,
        cuts=int(top.broken.sum()), peak_strain=round(float(top.peak), 5),
        first_cut=next((e["frame"] for e in simulation.changes if e["cuts"]), None),
        released=stitches["released"] if stitches else 0, contacts=len(contacts),
        prepare_ms=round(prepare, 3), first_step_ms=round(timings[0], 3),
        mean_ms=round(statistics.mean(steady), 3), median_ms=round(statistics.median(steady), 3),
        p95_ms=round(float(np.percentile(steady, 95)), 3),
        pytorch_peak_mib=round(torch.cuda.max_memory_allocated(device) / 1048576, 2),
    )


def benchmark(args, directory, blender, inputs):
    import numpy as np
    import torch
    import triton
    import warp as wp
    from nedo_cloth.runtime.engine import load_network
    from nedo_cloth.runtime.settings import ENGINE_REVISION

    network = load_network(ROOT)
    device = next(network.parameters()).device
    report = dict(
        engine="zhojyu/nedo", revision=ENGINE_REVISION, blender=blender, platform=platform.platform(),
        python=platform.python_version(), gpu=torch.cuda.get_device_name(device),
        torch=str(torch.__version__), warp=wp.__version__, triton=triton.__version__, numpy=np.__version__,
        fps=24, frames=48, first_measured_frame=3, repeats=args.repeat,
        dense=args.dense or args.fibers or args.spatial or args.breaks, fiber_comparison=args.fibers,
        spatial_comparison=args.spatial, independent_comparison=args.breaks,
        capture_settings={key: asdict(value) for key, value in inputs.items()},
        notes="46 synchronized simulation steps per run. Excludes Blender sampling, network loading, "
              "solver setup, the first step, writing caches and rendering. Contacts count distinct "
              "digits, released counts interlocks. Peak PyTorch allocation excludes external and "
              "reserved GPU memory.", samples=[])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for quality, cfg in cases(inputs, args.dense, args.fibers, args.spatial, args.breaks):
        for repeat in range(1, args.repeat + 1):
            data = measure(directory, network, quality, cfg)
            data["run"] = repeat
            report["samples"].append(data)
            print(cfg.fabric, quality, f"detail={cfg.stitch_detail}", f"fingers={cfg.finger_collision}",
                  f"sweep={cfg.swept_contact}", f"fibers={cfg.fiber_count if cfg.microfibers else 0}",
                  f"spatial={cfg.fiber_collision}", f"per_ply={cfg.fiber_breaks}", f"run={repeat}", *(f"{key}={data[key]}" for key in (
                      "initial_vertices", "mean_ms", "p95_ms", "cuts", "first_cut", "released",
                      "contacts", "pytorch_peak_mib")), flush=True)
            partial = args.output.with_suffix(args.output.suffix + ".part")
            partial.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            partial.replace(args.output)


def stress(directory, blender, inputs, output, breaks=False):
    """Export and independently audit the densest eight-ply trajectories."""
    import numpy as np
    import torch
    from nedo_cloth.runtime.engine import load_network, run
    from scripts.check_spatial import check

    network = load_network(ROOT)
    samples = []
    variants = [("FISHNET", False), ("STOCKING", False)]
    if breaks:
        variants.append(("FISHNET", True))
    for name, hanging in variants:
        cfg = replace(inputs[name], stitch_detail=2 if name == "STOCKING" else 1, microfibers=True,
                      fiber_count=8, fiber_collision=True, fiber_geometry=True, fiber_iterations=3,
                      fiber_breaks=breaks)
        mesh = load_mesh(directory, cfg)
        if hanging:
            # Removing the bottom support and reducing damping lets the net
            # fold back onto itself as the hands release it.
            cfg = replace(cfg, damping=float(np.float32(1.4)))
            top = mesh.rest[:, 1] > .19
            keep = top[mesh.pin]
            if not keep.any() or keep.all():
                raise ValueError("Expected separately pinned top and bottom edges")
            mesh.pins = mesh.pins[:, keep].copy()
            mesh.pin = mesh.pin & top
        take = directory / "stress" / (name+"_HANGING" if hanging else name)
        take.mkdir(parents=True)
        (take / "job.json").write_text(json.dumps({"settings": asdict(cfg)}), encoding="utf-8")
        report = run(mesh, cfg, network, take, lambda *_: None)
        (take / "result.json").write_text(json.dumps(report), encoding="utf-8")
        cache = check(take)
        samples.append(dict(settings=asdict(cfg), stats=report["fiber_collision"], cuts=report["cuts"],
                            support="top" if hanging else "top_bottom", pins=int(mesh.pin.sum()),
                            mean_ms=report["mean_ms"], p95_ms=report["p95_ms"],
                            cache=cache, vertices=report["initial_vertices"], revision=report["revision"]))
        print(take.name, cache["segments"], "segments", cache["frames"], "frames", cache["max_mm"], "mm", flush=True)
        gc.collect()
    data = dict(device=torch.cuda.get_device_name(), blender=blender, samples=samples)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    if any(row["cache"]["segment_frames_overlapping"] for row in samples):
        raise SystemExit("Overlapping eight-ply segments. Inspect the stress report.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", required=True, help="Executable or installation directory")
    parser.add_argument("--output", type=Path, help="Output JSON path (default under dist)")
    parser.add_argument("--dense", action="store_true", help="Also measure two stitches per quad side")
    parser.add_argument("--fibers", action="store_true",
                        help="Compare sweep off/on and four/eight fibers on all three meshes at BALANCED")
    parser.add_argument("--spatial", action="store_true", help="Compare axial and full 3D filament contact at 4 and 8 lanes")
    parser.add_argument("--breaks", action="store_true", help="Compare whole-yarn and independent failures in 3D, or enable independent failures with --stress")
    parser.add_argument("--stress", action="store_true", help="Audit eight-ply fishnet and dense hosiery caches")
    parser.add_argument("--repeat", type=int, default=1, help="Run each configuration N times")
    parser.add_argument("--capture-only", action="store_true",
                        help="Validate Blender samples and topology only. No GPU access or output file")
    args = parser.parse_args()
    if args.output is None:
        test = "breaks" if args.breaks else "spatial" if args.spatial else "fibers" if args.fibers else "stitches"
        stress_name = "breaks_stress.json" if args.breaks else "spatial_stress.json"
        filename = stress_name if args.stress else f"benchmarks_{test}.json"
        args.output = ROOT / "dist" / filename
    if sum((args.fibers, args.spatial, args.breaks)) > 1:
        parser.error("Choose one comparison: --fibers, --spatial, or --breaks")
    if args.stress and (args.capture_only or args.fibers or args.spatial or args.dense or args.repeat != 1):
        parser.error("--stress is a separate cache test. Use --blender, --output and optionally --breaks")
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
    os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
    with tempfile.TemporaryDirectory(prefix="nedo_stitch_bench_") as tmp:
        directory = Path(tmp)
        blender, inputs = capture(args.blender, directory)
        if args.stress:
            stress(directory, blender, inputs, args.output, args.breaks)
        elif args.capture_only:
            verify_capture(directory, inputs, args.dense, args.fibers, args.spatial, args.breaks)
            print("NEDO_BENCH_CAPTURE_PASS", blender["version"])
        else:
            benchmark(args, directory, blender, inputs)


if __name__ == "__main__":
    if "--capture-to" in sys.argv:
        capture_in_blender(Path(sys.argv[sys.argv.index("--capture-to") + 1]))
    else:
        main()
