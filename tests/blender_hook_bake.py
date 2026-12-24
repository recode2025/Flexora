"""Verify two-way fingertip baking, ladder layering and portable playback."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth import hook_bake  # noqa: E402


def verts(obj, f):
    ctx = bpy.context
    ctx.scene.frame_set(f)
    mesh = obj.evaluated_get(ctx.evaluated_depsgraph_get()).data
    xyz = np.empty(len(mesh.vertices) * 3, "f")
    mesh.vertices.foreach_get("co", xyz)
    return xyz.reshape(-1, 3)


def curved(context):
    scene = context.scene
    scene.unit_settings.scale_length = 0.01
    scene.frame_start = 1
    scene.frame_end = 38
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=64, radius=4.7, depth=22, end_fill_type="NOTHING"
    )
    source = context.active_object
    scene.cursor.location = (0, -4.7, 0)
    source.nedo_cloth.arch_height = 0.29
    target = bpy.data.objects.new("Animated pad", None)
    scene.collection.objects.link(target)
    source.nedo_cloth.arch_finger = target
    assert bpy.ops.nedo_cloth.arch_tear() == {"FINISHED"}
    obj = context.active_object
    controls = obj.nedo_cloth
    for frame, height, engage in (
        (1, 2.7, 0),
        (5, 0, 0),
        (9, 0, 1),
        (17, 2.6, 1),
        (23, 2.6, 1),
        (27, 0, 0),
        (38, 0, 0),
    ):
        controls.hook_engage = engage
        controls.keyframe_insert("hook_engage", frame=frame)
        target.location = (-0.7, -4.64 - height, 0.89)
        target.keyframe_insert("location", frame=frame)
    assert bpy.ops.nedo_cloth.bake_hook() == {"FINISHED"}
    actual = obj["flexora_hook_tip"]
    initial = verts(obj, 1)
    assert actual["force_N"] == 0 and actual["broken"] == 0
    peak = verts(obj, 17)
    assert actual["force_N"] > 0 and actual.location.y > target.location.y
    assert (initial[:, 1] - peak[:, 1]).max() > 1
    final = verts(obj, 38)
    assert actual["broken"] > 3 and actual["force_N"] == 0
    assert np.max(final[:, 2] - initial[:, 2]) > 0.1
    np.testing.assert_allclose(
        final[initial[:, 1] > 0], initial[initial[:, 1] > 0], atol=1e-6
    )
    # Existing references to the solved tip must survive a clear and rebake.
    attached = bpy.data.objects.new("Finger", None)
    scene.collection.objects.link(attached)
    attached.parent = actual
    assert bpy.ops.nedo_cloth.clear_hook() == {"FINISHED"}
    scene.frame_set(17)
    np.testing.assert_allclose(
        attached.matrix_world.translation, target.location, atol=1e-6
    )
    assert bpy.ops.nedo_cloth.bake_hook() == {"FINISHED"}
    assert obj["flexora_hook_tip"] == actual and attached.parent == actual
    np.testing.assert_allclose(verts(obj, 17), peak, atol=1e-5)
    assert attached.matrix_world.translation.y > target.location.y
    assert bpy.ops.nedo_cloth.clear_hook() == {"FINISHED"}
    print("FLEXORA_HOOK_CURVED_PASS", bpy.app.version_string, flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)


def main(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    curved(bpy.context)
    bpy.ops.mesh.primitive_plane_add(size=0.2)
    ctx = bpy.context
    scene = ctx.scene
    scene.frame_start, scene.frame_end = 3, 44
    assert bpy.ops.nedo_cloth.arch_tear() == {"FINISHED"}
    result = ctx.active_object
    (yarn,) = (o for o in result.children if o.type == "MESH")
    base = verts(result, 3)
    yarn_base = verts(yarn, 3)
    finger = result["flexora_finger"]
    for f, h in ((3, 0), (10, 0.007), (21, 0.025), (26, 0.025), (33, 0), (44, 0)):
        finger.location = (-0.007, 0.011, h)
        finger.keyframe_insert("location", frame=f)
    live = verts(result, 21)

    def bake():
        scene.frame_set(11, subframe=0.25)
        assert bpy.ops.nedo_cloth.bake_hook() == {"FINISHED"}
        assert scene.frame_current == 11 and abs(scene.frame_subframe - 0.25) < 1e-6

    bake()
    actual = result["flexora_hook_tip"]
    print(
        "response",
        result["flexora_hook_peak"],
        result["flexora_hook_breaks"],
        actual.name,
    )
    assert result["flexora_hook_breaks"] > 3 and result["flexora_hook_peak"] > 0
    initial = verts(result, 3)
    loaded = verts(result, 21)
    print(
        "LOADED",
        loaded[:, 2].max(),
        actual.location,
        actual["force_N"],
        actual["broken"],
    )
    assert 0 < actual.location.z < finger.location.z
    assert actual["force_N"] > 0 and actual["broken"] > 0
    final = verts(result, 44)
    print(
        "FINAL",
        final[:, 2].max(),
        (final - base)[:, 1].max(),
        actual.location,
        actual["force_N"],
        actual["broken"],
    )
    np.testing.assert_allclose(initial, base, atol=1.0e-6)
    assert loaded[:, 2].max() > 0.006
    assert (final - base)[:, 1].max() > 0.001
    assert verts(yarn, 21)[:, 2].max() > 0.005
    assert (verts(yarn, 44) - yarn_base)[:, 1].max() > 0.001
    np.testing.assert_allclose(final[base[:, 1] < 0], base[base[:, 1] < 0], atol=1.0e-6)

    # Check a real hole through the cloth boundary after withdrawal.
    def hits(f):
        scene.frame_set(f)
        tree = BVHTree.FromObject(result, ctx.evaluated_depsgraph_get())
        return sum(
            tree.ray_cast((x, y, 0.06), (0, 0, -1))[0] is not None
            for x in np.linspace(-0.012, -0.003, 20)
            for y in np.linspace(0.011, 0.019, 20)
        )

    assert hits(3) > hits(44) + 5

    def counts():
        return tuple(
            len(ids)
            for ids in (
                bpy.data.actions,
                bpy.data.objects,
                bpy.data.meshes,
                bpy.data.node_groups,
                bpy.data.shape_keys,
                result.data.attributes,
            )
        )

    before = counts()
    bake()
    print("counts", before, counts())
    assert counts() == before and actual == result["flexora_hook_tip"]
    np.testing.assert_allclose(verts(result, 21), loaded, atol=1.0e-6)
    fill = hook_bake._offset

    def fail(context, part, *args):
        if part == yarn:
            raise RuntimeError("intentional")
        return fill(context, part, *args)

    with patch.object(hook_bake, "_offset", fail):
        try:
            hook_bake.bake(ctx, result)
        except RuntimeError as exc:
            assert "intentional" in str(exc)
        else:
            raise AssertionError("Expected rollback")
    assert counts() == before
    np.testing.assert_allclose(verts(result, 21), loaded, atol=1.0e-6)
    assert bpy.ops.nedo_cloth.clear_hook() == {"FINISHED"}
    np.testing.assert_allclose(verts(result, 21), live, atol=1.0e-6)
    np.testing.assert_allclose(verts(result, 44), base, atol=1.0e-6)
    print("cleared", counts())
    bake()
    left, right = (bpy.data.objects.new(name, None) for name in ("L", "R"))
    for ctrl in (left, right):
        scene.collection.objects.link(ctrl)
    controls = result.nedo_cloth
    controls.arch_pull_a, controls.arch_pull_b = left, right
    for f, x in ((3, 0.01), (13, 0.06), (21, 0.06), (32, 0.01)):
        right.location.x = x
        right.keyframe_insert("location", frame=f)
    assert bpy.ops.nedo_cloth.animate_run() == {"FINISHED"}
    both = verts(result, 21)
    # The spreaders now contribute an in-plane stretch as well as opening
    # the ladder. The simultaneous fingertip lift must still play on top.
    assert (both[:, 0] - loaded[:, 0]).max() > 0.015
    np.testing.assert_allclose(both[:, 2], loaded[:, 2], atol=3.0e-4)
    relaxed = verts(result, 44)
    assert result["flexora_spread_left"]["broken"] > 0
    assert result["flexora_spread_left"]["force_N"] == 0
    closed = verts(result, 3)
    assert np.max(abs(closed - initial)) > 0.002
    assert np.max(abs(relaxed[base[:, 1] < 0] - closed[base[:, 1] < 0])) > 0.001
    bake()
    np.testing.assert_allclose(verts(result, 21), both, atol=1.0e-6)
    np.testing.assert_allclose(verts(result, 3), closed, atol=1.0e-6)
    filename = folder / "hook.blend"
    name = result.name
    bpy.ops.wm.save_as_mainfile(filepath=str(filename), compress=True)
    nedo_cloth.unregister()
    bpy.ops.wm.open_mainfile(filepath=str(filename), use_scripts=False)
    result = bpy.data.objects[name]
    for f, geometry in ((44, relaxed), (3, closed), (21, both)):
        np.testing.assert_allclose(verts(result, f), geometry, atol=1.0e-6)
    print("FLEXORA_HOOK_PASS", bpy.app.version_string, flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        main(Path(folder))
