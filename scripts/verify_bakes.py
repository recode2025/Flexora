"""Compare independently launched Blender workers on the same hand motion.

Use --package multiple times to exercise both local Flexora install archives.
Timing and paths are excluded from comparisons. PC2 and event data are exact.
"""
import argparse
from dataclasses import asdict, replace
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nedo_cloth.runtime.settings import PROTOCOL, QUALITY  # noqa: E402
from scripts.benchmark_stitches import capture  # noqa: E402


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def canonical(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def summarize(folder):
    result = json.loads((folder/"result.json").read_text(encoding="utf-8"))
    stats = result["fiber_collision"]
    if not stats["independent_breaks"] or not stats["broken_plies"] or not stats["staggered_bundles"]:
        raise ValueError("The test motion did not exercise independent failure")
    if stats["clearance_budget_hits"]:
        raise ValueError("Clearance budget exhausted")
    with np.load(folder/"topology.npz", allow_pickle=False) as data:
        topology = {key: [str(data[key].dtype), data[key].shape, sha256(data[key].tobytes()).hexdigest()]
                    for key in data.files}
        events = data["fiber_births"]
        if len(events) != stats["broken_plies"] or len(np.unique(events[:, 2:], axis=0)) != len(events):
            raise ValueError("Invalid or duplicate ply failure")
    return dict(fabric=result["fabric"], counts=stats, cuts=result["cuts"],
                cut_events=canonical(result["events"]), topology=canonical(topology),
                cache={name: digest(folder/name) for name in ("cloth.pc2", "fibers.pc2")},
                environment={k: result[k] for k in ("engine", "revision", "torch", "warp", "gpu", "graph")})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", required=True)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--repeat", type=int, default=3)
    cli.add_argument("--package", action="append", type=Path, default=[])
    args = cli.parse_args()
    if args.repeat < max(2, len(args.package)):
        cli.error("Use at least two runs and at least one run per package")
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               TRITON_DEFAULT_FP_FUSION="1")
    with tempfile.TemporaryDirectory(prefix="FlexoraRepeat_") as name:
        work = Path(name)
        blender, inputs = capture(args.blender, work)
        workers = []
        for i, package in enumerate(args.package):
            dest = work / f"build{i}"
            with zipfile.ZipFile(package) as archive:
                archive.extractall(dest)
            entry, = dest.rglob("worker.py")
            workers.append((package.name, entry))
        if not workers:
            workers = [("source", ROOT/"nedo_cloth"/"worker.py")]
        report = dict(blender=blender, repeats=args.repeat, python=sys.version.split()[0],
                      packages={p.name: digest(p) for p in args.package},
                      description="Fresh worker for every run. Identical input, solver settings, device and software. "
                                  "PC2 digests include every byte. Topology hashes cover array names, types, "
                                  "shapes and values. Events and contact counts exclude timing.", samples=[])
        steps, iterations, checks = QUALITY["BALANCED"]
        for fabric, base in inputs.items():
            folder = work/fabric
            cfg = replace(base, substeps=steps, iterations=iterations, checks=checks, microfibers=True,
                          fiber_breaks=True, fiber_count=4, fiber_collision=True, fiber_geometry=True,
                          finger_collision=True, swept_contact=True)
            (folder/"job.json").write_text(json.dumps(dict(protocol=PROTOCOL, settings=asdict(cfg))),
                                           encoding="utf8")
            entries = []
            for j in range(args.repeat):
                label, entry = workers[j % len(workers)]
                for old in ("topology.npz", "cloth.pc2", "fibers.pc2", "result.json"):
                    (folder/old).unlink(missing_ok=True)
                subprocess.run([sys.executable, "-I", str(entry), "--job", str(folder)],
                               env=env, check=True, timeout=900)
                record = summarize(folder)
                entries.append(dict(package=label, **record))
                print(fabric, j+1, label, record["cache"]["fibers.pc2"], flush=True)
            from scripts.check_spatial import check
            audit = check(folder)
            equal = len({canonical({k: v for k, v in item.items() if k != "package"})
                         for item in entries}) == 1
            report["samples"].append(dict(fabric=fabric, settings=asdict(cfg), equal=equal, runs=entries,
                                          audit={k: v for k, v in audit.items() if k != "samples"}))
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        if any(not sample["equal"] or sample["audit"]["segment_frames_overlapping"]
               for sample in report["samples"]):
            raise SystemExit("Divergent or overlapping bake. Check the report.")


if __name__ == "__main__":
    main()
