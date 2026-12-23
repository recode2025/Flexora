"""Check PC2 node centres against the animated finger capsules, without CUDA.

blender --background --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/check_contact.py -- NeDO_Stitches.blend [--per-frame] [--strict]

The metric excludes thread radius and the solver's extra clearance. It counts
each active node once per frame, even where adjacent joint capsules overlap.
It does not check crossing edges or motion between cache samples.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth.finger_capture import FingerCapture  # noqa: E402
from nedo_cloth.runtime.cache import HEADER, pc2_header  # noqa: E402


def contact(points, capsules):
    """Return the worst depth per node, after a capsule AABB rejection."""
    penetration = np.zeros(len(points))
    digit = np.full(len(points), -1, np.int32)
    x, y, z = np.ascontiguousarray(points.T)
    for a, b, (radius, finger, _) in capsules.astype(np.float64):
        lx, ly, lz = np.minimum(a, b) - radius
        hx, hy, hz = np.maximum(a, b) + radius
        ids = np.flatnonzero((x >= lx) & (x <= hx) & (y >= ly) & (y <= hy) & (z >= lz) & (z <= hz))
        if not len(ids):
            continue
        axis = b - a
        delta = points[ids] - a
        s = np.clip(np.einsum("ij,j->i", delta, axis) / max(np.dot(axis, axis), 1.e-16), 0., 1.)
        depth = radius - np.linalg.norm(delta - s[:, None] * axis, axis=1)
        deeper = depth > penetration[ids]
        penetration[ids[deeper]] = depth[deeper]
        digit[ids[deeper]] = int(finger)
    peak = int(penetration.argmax())
    return dict(nodes=len(points), inside=int(np.count_nonzero(penetration)),
                over_0_1mm=int(np.count_nonzero(penetration > .0001)),
                max_mm=float(penetration[peak] * 1000.),
                vertex=peak if penetration[peak] else None,
                finger=int(digit[peak]) if penetration[peak] else None)


def read_cache(path, cfg):
    report = json.loads(path.with_name("result.json").read_text(encoding="utf-8"))
    with np.load(path.with_name("topology.npz"), allow_pickle=False) as topology:
        first = topology["vertices"]
    count = len(first)
    frames = cfg["frames"]
    with path.open("rb") as f:
        if (f.read(HEADER.size) != pc2_header(count, frames)
                or path.stat().st_size != HEADER.size + count * 12 * frames):
            raise ValueError(f"Invalid NeDO PC2 dimensions in {path}")
    data = np.memmap(path, dtype="<f4", mode="r", offset=HEADER.size, shape=(frames, count, 3))
    if not np.array_equal(data[0], first):
        raise ValueError(f"PC2 first frame disagrees with topology.npz in {path.parent}")
    # The spool fills unborn rows with interpolated positions. These are not
    # simulation particles until the substep at which the split was recorded.
    active = np.full(frames, report["initial_vertices"], dtype=np.int64)
    for event in report["events"]:
        start = event["frame"] - cfg["start"]
        if not 0 <= start < frames or event["new_vertices"] < 0:
            raise ValueError(f"Invalid vertex birth data in {path.parent}")
        active[start:] += event["new_vertices"]
    if active[0] < 1 or active[-1] != count or report["final_vertices"] != count:
        raise ValueError(f"Vertex birth counts disagree with topology in {path.parent}")
    return data, active


def check(obj, path, per_frame):
    cfg = json.loads(path.with_name("job.json").read_text(encoding="utf-8"))["settings"]
    if not cfg.get("finger_collision"):
        raise ValueError(f"Finger collisions were disabled for {path}")
    capture = FingerCapture(obj["nedo_source"], cfg["unit"])
    if not capture.count:
        raise ValueError(f"No animated finger capsules for {obj.name}")
    data, active = read_cache(path, cfg)
    frames = []
    for i, width in enumerate(active):
        frame = cfg["start"] + i
        bpy.context.scene.frame_set(frame)
        capsules = capture.sample(bpy.context.evaluated_depsgraph_get())
        # PC2 is baked as Blender world positions in scene units. No source
        # object transform should be applied a second time.
        points = data[i, :width, :].astype(np.float64)
        if not np.isfinite(points).all():
            raise ValueError(f"Invalid PC2 positions in {path} at {frame}")
        points = points[:, [0, 2, 1]] * (cfg["unit"], cfg["unit"], -cfg["unit"])
        row = dict(frame=frame, **contact(points, capsules))
        frames.append(row)
        if per_frame:
            print("NEDO_CONTACT_FRAME", json.dumps(dict(take=path.parent.name, **row)))
    worst = max(frames, key=lambda row: row["max_mm"])
    result = dict(take=path.parent.name, fabric=cfg["fabric"], stitch=cfg.get("stitch", False),
                  capsules=capture.count, frames=len(frames), node_frames=sum(r["nodes"] for r in frames),
                  inside=sum(r["inside"] for r in frames),
                  over_0_1mm=sum(r["over_0_1mm"] for r in frames),
                  affected_frames=sum(r["over_0_1mm"] > 0 for r in frames),
                  max_mm=worst["max_mm"], worst_frame=worst["frame"] if worst["max_mm"] else None,
                  vertex=worst["vertex"], finger=worst["finger"])
    print("NEDO_CONTACT", json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blend", nargs="?", type=Path)
    parser.add_argument("--per-frame", action="store_true")
    parser.add_argument("--output", type=Path, help="Optionally write a JSON report")
    parser.add_argument("--strict", action="store_true", help="Fail on penetration greater than 0.1 mm")
    options = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if options.blend:
        bpy.ops.wm.open_mainfile(filepath=str(options.blend.resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    saved = scene.frame_current, scene.frame_subframe
    try:
        results = []
        for obj in scene.objects:
            if not obj.get("nedo_source"):
                continue
            for mod in obj.modifiers:
                if mod.type == "MESH_CACHE" and mod.cache_format == "PC2":
                    path = Path(bpy.path.abspath(mod.filepath)).resolve()
                    if path.name == "cloth.pc2":
                        results.append(check(obj, path, options.per_frame))
        if not results or (Path(bpy.data.filepath).stem == "NeDO_Stitches" and len(results) != 2):
            raise ValueError(f"Expected baked cloth takes, found {len(results)}")
        if options.output:
            summary = dict(blender=bpy.app.version_string, project=Path(bpy.data.filepath).name,
                           samples=results, metric="Active node centres against finger capsules at whole frames. "
                           "Excludes yarn radius, extra clearance, edges and subframes.")
            options.output.parent.mkdir(exist_ok=True, parents=True)
            options.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        if options.strict and any(row["over_0_1mm"] for row in results):
            raise ValueError("One or more cloth nodes penetrate a finger by over 0.1 mm")
    finally:
        scene.frame_set(saved[0], subframe=saved[1])


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Use a background Blender process")
    nedo_cloth.register()
    try:
        main()
    finally:
        nedo_cloth.unregister()
