"""Quantify garment clearance against the designated triangular moulds.

Run in a background Blender with the sample already open. No add-on needed.
"""
from pathlib import Path
import json
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


def cache(obj):
    path = Path(bpy.path.abspath(obj.modifiers[0].filepath))
    points = np.fromfile(path, dtype="<f4", offset=32)
    return points.reshape(48, -1, 3), path.parent


def clearance(tree, samples):
    minimum = float("inf")
    for xyz in samples:
        nearest, normal, _, distance = tree.find_nearest(xyz)
        if (xyz - np.asarray(nearest)).dot(normal) < 0:
            distance = -distance
        minimum = min(minimum, 1000 * distance)
    return float(minimum)


def audit(obj):
    xyz, folder = cache(obj)
    settings = json.loads((folder / "job.json").read_text())["settings"]
    body = min((o for o in bpy.context.scene.objects if o.name.startswith(("Expanding mould", "Ceramic last"))),
               key=lambda o: abs(o.location.x - xyz[0, :, 0].mean()))
    scene = bpy.context.scene
    net = settings["fabric"] == "FISHNET"
    rungs = next((o for o in obj.children if o.get("nedo_rungs")), None)
    yarn = cache(rungs)[0] if rungs else None
    radius = 1000 * settings["radius"]
    records = []
    with np.load(folder / "topology.npz", allow_pickle=False) as meta:
        links = meta["edges"] if net else meta["faces"]
        if rungs:
            born, died, threads = meta["born"], meta["died"], meta["rung_edges"]
    for i, frame in enumerate(range(1, 49)):
        scene.frame_set(frame)
        evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.data
        mesh.calc_loop_triangles()
        tree = BVHTree.FromPolygons([evaluated.matrix_world @ v.co for v in mesh.vertices],
                                    [tuple(t.vertices) for t in mesh.loop_triangles],
                                    all_triangles=True)
        positions = xyz[i]
        record = {"frame": frame, "knots_mm": clearance(tree, positions)}
        centers = positions[links].mean(axis=1)
        if net:
            a, b = positions[links].transpose(1, 0, 2)
            quarter = np.vstack(((a + centers) / 2, centers, (b + centers) / 2))
            record["yarn_surface_mm"] = min(record["knots_mm"], clearance(tree, quarter)) - radius
        else:
            record["face_centers_mm"] = clearance(tree, centers)
        if rungs:
            active = (born <= frame) & (frame < died)
            if active.any():
                ends = yarn[i][threads[active]]
                samples = np.vstack((ends.reshape(-1, 3), ends.mean(axis=1)))
                record["thread_surface_mm"] = clearance(tree, samples) - radius
        records.append({k: round(v, 6) for k, v in record.items()})
    worst = {key: min((r[key], r["frame"]) for r in records if key in r)
             for key in sorted(set().union(*records)) if key != "frame"}
    print("CONTACT", settings["fabric"], worst, flush=True)
    return {"minimum_mm_and_frame": worst, "frames": records}


def main():
    assert bpy.app.background and Path(bpy.data.filepath).stem in ("NeDO_Sleeves", "NeDO_Fitted")
    results = {o["nedo_fabric"]: audit(o) for o in bpy.context.scene.objects if o.get("nedo_source")}
    assert set(results) == {"STOCKING", "FISHNET"}
    path = Path(sys.argv[sys.argv.index("--") + 1])
    report = {"blender": bpy.app.version_string, "sample": Path(bpy.data.filepath).name,
              "method": "Signed nearest-triangle distance in mm, including visible yarn radius. "
                        "Every frame: knots, triangle centroids, quarter points on net strands, "
                        "ends and midpoints of live knit segments. Discrete samples only.",
              "results": results}
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for result in results.values():
        assert all(gap >= 0 for gap, _ in result["minimum_mm_and_frame"].values())


if __name__ == "__main__":
    main()
