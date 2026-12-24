"""Two compliant grips, independent runs, unhooking and portable replay."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth import run_motion  # noqa: E402


def vertices(obj, frame):
    bpy.context.scene.frame_set(frame)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    xyz = np.empty((len(evaluated.data.vertices), 3), "f")
    evaluated.data.vertices.foreach_get("co", xyz.ravel())
    return xyz


def main(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    bpy.ops.mesh.primitive_plane_add(size=0.20)
    ctx = bpy.context
    scene = ctx.scene
    source = ctx.active_object
    scene.frame_start, scene.frame_end = 5, 41
    source.nedo_cloth.arch_width_mm = 36
    assert bpy.ops.nedo_cloth.arch_tear() == {"FINISHED"}
    result = ctx.active_object
    (yarn,) = [o for o in result.children if o.type == "MESH"]
    full = vertices(result, 41)
    original = vertices(yarn, 41)
    labels = np.empty(len(full), np.int32)
    result.data.attributes["flexora_contour"].data.foreach_get("value", labels)
    assert (labels == 2).sum() >= 100
    a, b = (bpy.data.objects.new(name, None) for name in ("L", "R"))
    for controller in (a, b):
        scene.collection.objects.link(controller)
    # Object input order must not swap the actual left and right grips.
    result.nedo_cloth.arch_pull_a = b
    result.nedo_cloth.arch_pull_b = a
    a.location.x = -0.018
    b.location.x = 0.018
    # Static controllers may be keyed later. The first bake stays closed.
    assert run_motion.bake(ctx, result) == 0
    slack = vertices(result, 41)
    np.testing.assert_allclose(vertices(result, 5), slack, atol=1e-6)
    left, right = (result[key] for key in run_motion._TIPS)
    attached = bpy.data.objects.new("Dowel", None)
    scene.collection.objects.link(attached)
    attached.parent = right
    for frame, dx, gap, grip in (
        (5, 0, 0, 1),
        (16, 0.012, 0.008, 1),
        (26, 0.018, 0.021, 1),
        (30, 0.018, 0.021, 1),
        (36, 0.018, 0.021, 0),
        (41, 0.040, 0.045, 0),
    ):
        a.location.x = -0.018 - dx
        b.location.x = 0.018 + gap
        a.keyframe_insert("location", frame=frame)
        b.keyframe_insert("location", frame=frame)
        result.nedo_cloth.arch_spread_engage = grip
        result.nedo_cloth.keyframe_insert("arch_spread_engage", frame=frame)

    def bake():
        scene.frame_set(11, subframe=0.25)
        assert bpy.ops.nedo_cloth.animate_run() == {"FINISHED"}
        assert scene.frame_current == 11 and abs(scene.frame_subframe - 0.25) < 1e-6

    bake()
    closed = vertices(result, 5)
    np.testing.assert_allclose(closed, slack, atol=1e-6)
    assert np.max(abs(closed - full)) > 0.003
    assert left == result["flexora_spread_left"] and right == attached.parent
    assert left["broken"] == right["broken"] == 0
    assert left["force_N"] == right["force_N"] == 0
    # Each pair of side-threads shrinks to its centreline before any slip.
    for i in range(3, 11):
        assert np.max(abs(closed[labels == i] - full[labels == i])) > 0.00004
    assert np.max(abs(vertices(yarn, 5) - original)) > 0.003
    pulled = vertices(result, 26)
    assert left["force_N"] > 0 and right["force_N"] > 0
    assert a.location.x < left.location.x < 0 < right.location.x < b.location.x
    assert np.max(np.abs(pulled[labels == 1] - closed[labels == 1])) > 0.012
    np.testing.assert_allclose(
        attached.matrix_world.translation, right.location, atol=1e-6
    )
    final = vertices(result, 41)
    counts = [left[f"broken_{i}"] for i in range(9)]
    assert len(set(counts[1:])) > 1
    assert 0 < sum(counts) == left["broken"] == right["broken"]
    assert left["force_N"] == right["force_N"] == 0
    assert np.max(abs(final[labels == 2] - closed[labels == 2])) > 0.002
    np.testing.assert_allclose(vertices(result, 36), final, atol=1e-6)
    np.testing.assert_allclose(right.location, b.location, atol=1e-6)
    np.testing.assert_allclose(left.location, a.location, atol=1e-6)
    # Distinct run lengths and a remaining closed portion after release.
    assert np.max(abs(final[labels >= 3] - closed[labels >= 3])) > 0.00005
    assert np.max(abs(final[labels >= 3] - full[labels >= 3])) > 0.00005
    front = (labels == 2) & (full[:, 1] > -0.016)
    lower = (labels == 2) & (full[:, 1] < -0.043)
    mid = vertices(result, 16)
    assert np.max(abs(mid[front] - closed[front])) > 0.002
    assert np.max(abs(mid[lower] - closed[lower])) < 0.0002
    finger = result["flexora_finger"]
    finger.location.z += 0.008
    lifted = vertices(result, 16)
    assert (lifted[labels == 1, 2] - mid[labels == 1, 2]).max() > 0.004
    np.testing.assert_allclose(lifted[lower], mid[lower], atol=1e-6)
    finger.location.z -= 0.008
    result.nedo_cloth.arch_spread_strength = 4
    bake()
    scene.frame_set(41)
    assert left["broken"] < sum(counts)
    result.nedo_cloth.arch_spread_strength = 1
    bake()
    np.testing.assert_allclose(vertices(result, 16), mid, atol=1e-6)
    before = result.data, yarn.data
    original_animate = run_motion._animate

    def fail_second(obj, *args):
        if obj == yarn:
            raise RuntimeError("intentional")
        original_animate(obj, *args)

    with patch.object(run_motion, "_animate", fail_second):
        try:
            run_motion.bake(ctx, result)
        except RuntimeError as exc:
            assert "intentional" in str(exc)
        else:
            raise AssertionError("Expected rollback")
    assert (result.data, yarn.data) == before
    np.testing.assert_allclose(vertices(result, 16), mid, atol=1e-6)
    previous = left.animation_data.action, right.animation_data.action
    publish = run_motion._publish

    def fail_tip(obj, name, *args):
        publish(obj, name, *args)
        if name == "flexora_spread_right":
            raise RuntimeError("tip failure")

    counts_before = (len(bpy.data.actions), len(bpy.data.objects), len(bpy.data.meshes))
    with patch.object(run_motion, "_publish", fail_tip):
        try:
            run_motion.bake(ctx, result)
        except RuntimeError as exc:
            assert "tip failure" in str(exc)
        else:
            raise AssertionError("Expected a complete rollback")
    assert (result.data, yarn.data) == before
    assert previous == (left.animation_data.action, right.animation_data.action)
    assert counts_before == (
        len(bpy.data.actions),
        len(bpy.data.objects),
        len(bpy.data.meshes),
    )
    # The relative targets on a rotated and scaled garment must solve
    # identically when the scene unit changes by the reciprocal factor.
    scene.unit_settings.scale_length = 0.01
    result.scale = (100, 100, 100)
    result.rotation_euler.z = 0.4
    a.parent = b.parent = result
    bake()
    np.testing.assert_allclose(vertices(result, 26), pulled, atol=1e-6)
    scene.frame_set(41)
    assert left["broken"] == sum(counts)
    project = folder / "standalone.blend"
    name = result.name
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    nedo_cloth.unregister()
    bpy.ops.wm.open_mainfile(filepath=str(project), use_scripts=False)
    result = bpy.data.objects[name]
    for frame, expected in ((41, final), (5, closed), (16, mid), (26, pulled)):
        np.testing.assert_allclose(vertices(result, frame), expected, atol=1e-6)
    print("FLEXORA_RUN_MOTION_PASS", bpy.app.version_string)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        main(Path(folder))
