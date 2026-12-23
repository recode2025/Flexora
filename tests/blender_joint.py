"""Exercise group sampling, playback and fresh-process rebakes in Blender."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def samples(context):
    scene = context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 24, 24
    objects = []
    for i, (kind, count) in enumerate((("STOCKING", 3), ("FISHNET", 4))):
        bpy.ops.nedo_cloth.example(fabric=kind, columns=9, rows=12)
        obj = context.active_object
        obj.name = ("内层 · 线圈", "外层 · 网眼")[i]
        props = obj.nedo_cloth
        props.stitch = not i
        props.radius_mm = .38 if not i else .65
        props.tear_ratio = 1.18
        props.microfibers = props.fiber_collision = props.fiber_geometry = True
        props.fiber_count, props.fiber_twist = count, 6.
        assert props.fiber_breaks
        for frame, y in [(1, .001), (8, .00028), (16, .0003), (24, .0012)]:
            obj.location.y = y if i else -y
            obj.keyframe_insert(data_path="location", frame=frame)
        objects.append(obj)
    for item in objects:
        item.select_set(True)
    scene.nedo_bake.scene_range = True
    scene.nedo_bake.gravity = .8
    scene.nedo_bake.quality = "PREVIEW"
    scene.frame_set(6, subframe=.25)
    context.view_layer.objects.active = objects[0]
    return objects


def verify(context, sources):
    assert context.active_object.get("nedo_source") == sources[0]
    assert len(context.selected_objects) == 2
    assert all(s.hide_get() and s.hide_render for s in sources)
    assert context.scene.frame_current == 6 and abs(context.scene.frame_subframe-.25) < 1.e-5
    results = sorted(context.selected_objects, key=lambda o: o["nedo_source"].name)
    assert len({o["nedo_group"] for o in results}) == 1
    hashes = []
    counters = []
    for obj in results:
        cache = Path(bpy.path.abspath(obj.modifiers[0].filepath))
        assert obj.modifiers[0].filepath.startswith("//")
        folder = cache.parent
        assert not (folder/"mesh.npz").exists()
        report = json.loads((folder/"result.json").read_text(encoding="utf8"))
        stats = report["fiber_collision"]
        assert len(obj.data.vertices) == stats["particles"]
        assert obj["nedo_objects"] == stats["objects"] == 2
        assert stats["cross_object_contacts"] > 0
        assert stats["independent_breaks"]
        with np.load(folder/"topology.npz") as data:
            assert len(data["fiber_births"]) == obj["nedo_plies_broken"]
            assert data["fiber_edges"].max() < len(obj.data.vertices)
        counters.append((report["cuts"], stats["broken_plies"], stats["partially_torn"]))
        hashes.append([hashlib.sha256((folder/k).read_bytes()).hexdigest() for k in ("cloth.pc2", "fibers.pc2")])
    assert any(p[1] for p in counters), counters
    assert len({o["nedo_between"] for o in results}) == 1
    return dict(hashes=hashes, breaks=counters, contacts=stats["cross_object_contacts"])


def test(context, work, module, *, repeat=True):
    import importlib
    jobs = importlib.import_module(module+".jobs")
    project = work/"双层 样布.blend"
    context.preferences.filepaths.save_version = 0
    scene = context.scene
    scene.nedo_bake.cache_directory = str(work/"NeDO_Cache")
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    sources = samples(context)
    # Invalid objects must not be silently skipped.
    sources[-1].nedo_cloth.fiber_collision = False
    try:
        jobs.joint_objects(context)
    except ValueError as error:
        assert sources[-1].name in str(error)
    else:
        raise AssertionError("Accepted a material without 3D filaments")
    sources[-1].nedo_cloth.fiber_collision = True
    job = jobs.BakeJob(context, coupled=True)
    job.capture.advance(context)
    job.cancelled = True
    job.close()
    assert not job.folder.exists()
    assert scene.frame_current == 6 and abs(scene.frame_subframe-.25) < 1.e-5
    assert bpy.ops.nedo_cloth.bake(coupled=True) == {"FINISHED"}
    record = verify(context, sources)
    assert bpy.ops.nedo_cloth.source() == {"FINISHED"}
    assert set(context.selected_objects) == set(sources)
    assert context.active_object == sources[0]
    assert bpy.ops.nedo_cloth.result() == {"FINISHED"}
    assert record == verify(context, sources)
    if repeat:
        assert bpy.ops.nedo_cloth.source() == {"FINISHED"}
        context.view_layer.objects.active = sources[1]
        assert bpy.ops.nedo_cloth.bake(coupled=True) == {"FINISHED"}
        assert context.active_object["nedo_source"] == sources[1]
        context.view_layer.objects.active = next(o for o in context.selected_objects if o["nedo_source"] == sources[0])
        assert record == verify(context, sources)
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    return record


def verify_reopen(project):
    assert not hasattr(bpy.types.Object, "nedo_cloth")
    bpy.ops.wm.open_mainfile(filepath=project)
    for frame in (1, 16, 24, 5):
        bpy.context.scene.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        assert len(bpy.context.selected_objects) == 2
        for item in bpy.context.selected_objects:
            assert len(item.evaluated_get(deps).data.vertices) > len(item.data.vertices)


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    work = Path(sys.argv[sys.argv.index("--")+1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sys.path.insert(0, str(ROOT))
    import nedo_cloth
    nedo_cloth.register()
    try:
        report = test(bpy.context, work, "nedo_cloth")
    finally:
        nedo_cloth.unregister()
    verify_reopen(bpy.data.filepath)
    print("FLEXORA_JOINT_PASS", bpy.app.version_string, json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
