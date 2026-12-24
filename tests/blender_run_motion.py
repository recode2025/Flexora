"""Headless check of hand-distance driven ladder motion and portable replay."""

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
    result.nedo_cloth.arch_pull_a = a
    result.nedo_cloth.arch_pull_b = b
    # Static controllers may be keyed later. The first bake stays closed.
    assert run_motion.bake(ctx, result) == 0.0
    slack = vertices(result, 41)
    np.testing.assert_allclose(vertices(result, 5), slack, atol=1e-6)
    for frame, value in (
        (5, 0.015),
        (16, 0.040),
        (26, 0.060),
        (30, 0.060),
        (41, 0.015),
    ):
        b.location.x = value
        b.keyframe_insert("location", frame=frame)

    def bake():
        scene.frame_set(11, subframe=0.25)
        assert bpy.ops.nedo_cloth.animate_run() == {"FINISHED"}
        assert scene.frame_current == 11 and abs(scene.frame_subframe - 0.25) < 1e-6

    bake()
    closed = vertices(result, 5)
    np.testing.assert_allclose(closed, slack, atol=1e-6)
    assert np.max(abs(closed - full)) > 0.003
    np.testing.assert_allclose(closed[labels == 1], full[labels == 1], atol=1e-6)
    assert np.max(abs(vertices(yarn, 5) - original)) > 0.003
    np.testing.assert_allclose(vertices(result, 41), full, atol=1e-6)
    np.testing.assert_allclose(vertices(yarn, 41), original, atol=1e-6)
    front = (labels == 2) & (full[:, 1] > -0.016)
    lower = (labels == 2) & (full[:, 1] < -0.043)
    mid = vertices(result, 16)
    assert np.max(abs(mid[front] - closed[front])) > 0.002
    np.testing.assert_allclose(mid[lower], closed[lower], atol=1e-6)
    finger = result["flexora_finger"]
    finger.location.z += 0.008
    lifted = vertices(result, 16)
    assert (lifted[labels == 1, 2] - mid[labels == 1, 2]).max() > 0.004
    np.testing.assert_allclose(lifted[lower], mid[lower], atol=1e-6)
    finger.location.z -= 0.008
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
    project = folder / "standalone.blend"
    name = result.name
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    nedo_cloth.unregister()
    bpy.ops.wm.open_mainfile(filepath=str(project), use_scripts=False)
    result = bpy.data.objects[name]
    for frame, expected in ((41, full), (5, closed), (16, mid)):
        np.testing.assert_allclose(vertices(result, frame), expected, atol=1e-6)
    print("FLEXORA_RUN_MOTION_PASS", bpy.app.version_string)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        main(Path(folder))
