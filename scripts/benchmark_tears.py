"""Reproducible CUDA benchmarks. Does not import Blender or write point caches."""
# ruff: noqa: E402 -- initialize the solver environment before importing CUDA.
import argparse
import gc
import json
import os
from pathlib import Path
import platform
import statistics
import sys
from time import perf_counter

os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import torch
import warp as wp
import triton

from nedo_cloth.runtime.engine import Simulation, load_network
from nedo_cloth.runtime.settings import ENGINE_REVISION, QUALITY, Settings
from tests.fixtures import surface_sample


def measure(network, kind, nx, ny, refine, quality, tearing, cpu_strain):
    steps, iterations, samples = QUALITY[quality]
    cfg = Settings.preset(kind, substeps=steps, iterations=iterations, checks=samples,
                          refine=refine, tearing=tearing, fps=24, frames=48)
    gc.collect()
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    t0 = perf_counter()
    mesh = surface_sample(cfg, nx, ny)
    sim = Simulation(mesh, cfg, network)
    if cpu_strain:
        sim.strain = None
    torch.cuda.synchronize()
    prepare = perf_counter() - t0
    timings = []
    for frame in range(1, cfg.frames):
        t0 = perf_counter()
        pos = sim.frame(frame)
        torch.cuda.synchronize()
        timings.append((perf_counter() - t0) * 1000)
        if not np.isfinite(pos).all():
            raise ArithmeticError(f"Non-finite {kind} frame {frame+1}")
    steady = timings[1:]
    top = sim.topology
    return dict(fabric=kind, nx=nx, ny=ny, refine=refine, quality=quality, tearing=tearing,
                samples=samples if tearing else 0, substeps=steps, iterations=iterations,
                check_device=("gpu" if sim.strain else "cpu") if tearing else "disabled",
                predictor=sim.options.initialization,
                strand_sweeps=getattr(sim.solver.energy, "sweeps", 0),
                initial_vertices=len(mesh.rest), final_vertices=len(top.rest),
                faces=len(mesh.faces), physical_links=len(top.bonds), cuts=int(top.broken.sum()),
                first_cut=next((e["frame"] for e in sim.changes if e["cuts"]), None),
                ladders=len(getattr(top, "rungs", [])), peak_strain=round(top.peak, 5),
                solver_builds=sim.rebuilds, prepare_ms=round(prepare*1000, 3),
                first_step_ms=round(timings[0], 3), mean_ms=round(statistics.mean(steady), 3),
                median_ms=round(statistics.median(steady), 3),
                p95_ms=round(float(np.percentile(steady, 95)), 3),
                pytorch_peak_mib=round(torch.cuda.max_memory_allocated() / 1048576, 2))


def cases(full):
    for material in ("WOVEN", "STOCKING", "FISHNET"):
        for mode in ("PREVIEW", "BALANCED", "FINE"):
            yield (material, 24, 32, 0, mode, True, False)
    for mode in ("BALANCED", "FINE"):
        yield ("STOCKING", 24, 32, 1, mode, True, False)
    if full:
        for mode in ("PREVIEW", "FINE"):
            yield ("FISHNET", 120, 160, 0, mode, True, False)
        for material, nx, ny in (("STOCKING", 72, 96), ("STOCKING", 144, 192),
                                 ("FISHNET", 120, 160), ("WOVEN", 72, 96)):
            for tearing, cpu in ((False, False), (True, True), (True, False)):
                yield (material, nx, ny, 0, "BALANCED", tearing, cpu)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Include dense meshes and reference paths")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "benchmarks.json")
    args = parser.parse_args()
    network = load_network(ROOT)
    report = dict(engine="zhojyu/nedo", revision=ENGINE_REVISION,
                  platform=platform.platform(), python=platform.python_version(),
                  gpu=torch.cuda.get_device_name(), torch=str(torch.__version__),
                  warp=wp.__version__, triton=triton.__version__, numpy=np.__version__,
                  fps=24, frames=48, first_measured_frame=3, repeats=args.repeat,
                  notes="46 synchronized simulation steps per run. Excludes startup, compilation "
                        "on initial step, Blender sampling, PC2 I/O and rendering. PyTorch peak "
                        "excludes driver, external allocations and reserved memory.",
                  samples=[])
    args.output.parent.mkdir(exist_ok=True, parents=True)
    for case in cases(args.full):
        for rep in range(args.repeat):
            data = measure(network, *case)
            data["run"] = rep + 1
            report["samples"].append(data)
            print(data["fabric"], data["quality"], data["initial_vertices"], data["check_device"],
                  data["mean_ms"], data["p95_ms"], data["cuts"], flush=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
