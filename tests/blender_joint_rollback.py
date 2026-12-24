"""A failed third output must leave all of the source garments intact."""
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

import bpy

ROOT = Path(__file__).resolve().parents[1]


def inventory(context):
    return ([sorted((item.name, item.as_pointer()) for item in data)
             for data in (bpy.data.objects, bpy.data.meshes, bpy.data.node_groups)],
            {o.name: (o.hide_get(), o.hide_render, o.select_get()) for o in context.view_layer.objects},
            context.active_object.name)


def check(context, folder):
    from nedo_cloth import jobs, playback
    scene = context.scene
    scene.nedo_bake.cache_directory = str(folder / "三层 检查")
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"三层 测试.blend"))
    fixture = runpy.run_path(str(Path(__file__).with_name("blender_joint.py")))
    sources = fixture["samples"](context)
    bpy.ops.nedo_cloth.example(fabric="FISHNET", columns=9, rows=12)
    middle = context.active_object
    middle.name = "中间层 · 只显示中心线"
    props = middle.nedo_cloth
    props.fiber_count, props.fiber_twist = 5, 6.
    props.microfibers = props.fiber_collision = True
    props.tearing = props.fiber_geometry = False
    props.radius_mm = .31
    sources.append(middle)
    for obj in sources:
        obj.select_set(True)
    context.view_layer.objects.active = sources[1]
    scene.frame_set(6, subframe=.25)
    checked = []

    def inspect(ctx, capture, hide):
        before = inventory(ctx)
        # Provide an incomplete *copy* of the last output only.
        item = capture.items[-1]
        actual = item.folder
        stub = folder / "incomplete"
        stub.mkdir()
        for name in ("result.json", "topology.npz"):
            shutil.copyfile(actual/name, stub/name)
        cache = "fibers.pc2" if item.settings.fiber_geometry else "cloth.pc2"
        with (actual/cache).open("rb") as handle:
            (stub/cache).write_bytes(handle.read(32))
        item.folder = stub
        try:
            playback.publish_group(ctx, capture, hide)
        except ValueError as error:
            assert "缓存尺寸" in str(error) or "cache size" in str(error).lower(), str(error)
        else:
            raise AssertionError("Accepted an incomplete final PC2")
        finally:
            item.folder = actual
        ctx.view_layer.update()
        assert inventory(ctx) == before
        checked.append(True)
        return playback.publish_group(ctx, capture, hide)

    original = jobs.publish_group
    jobs.publish_group = inspect
    try:
        assert bpy.ops.nedo_cloth.bake(coupled=True) == {"FINISHED"}
    finally:
        jobs.publish_group = original
    assert checked == [True]
    outputs = list(context.selected_objects)
    assert len(outputs) == 3 and len({o["nedo_group"] for o in outputs}) == 1
    assert context.active_object["nedo_source"] == sources[1]
    for obj in outputs:
        path = Path(bpy.path.abspath(obj.modifiers[0].filepath))
        stats = json.loads((path.parent/"result.json").read_text(encoding="utf8"))
        assert stats["fiber_collision"]["cross_object_contacts"] > 0
        if obj["nedo_source"] == middle:
            assert path.name == "cloth.pc2" and stats["cuts"] == 0
            assert not (path.parent/"fibers.pc2").exists()
        else:
            assert path.name == "fibers.pc2"
    assert bpy.ops.nedo_cloth.source() == {"FINISHED"}
    assert set(context.selected_objects) == set(sources)
    assert all(not o.hide_get() and not o.hide_render for o in sources)
    assert bpy.ops.nedo_cloth.result() == {"FINISHED"}
    assert set(context.selected_objects) == set(outputs)
    return stats["fiber_collision"]["cross_object_contacts"]


def main():
    if not bpy.app.background:
        raise RuntimeError("Use --background --factory-startup")
    sys.path.insert(0, str(ROOT))
    import nedo_cloth
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    try:
        with tempfile.TemporaryDirectory(prefix="FlexoraRollback_") as tmp:
            try:
                contacts = check(bpy.context, Path(tmp))
            finally:
                bpy.ops.wm.read_factory_settings(use_empty=True)
    finally:
        nedo_cloth.unregister()
    print("FLEXORA_ROLLBACK_PASS", bpy.app.version_string, contacts)


if __name__ == "__main__":
    main()
