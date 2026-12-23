"""Blender --background --factory-startup --python-exit-code 1 --python scripts/check_grip_ui.py"""
from pathlib import Path
import sys
import tempfile

import bpy
from mathutils import Euler, Matrix
import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth.capture import Capture  # noqa: E402
from nedo_cloth.properties import read_settings  # noqa: E402
from nedo_cloth.runtime.grip_motion import pose  # noqa: E402
from nedo_cloth.runtime.mesh import Mesh  # noqa: E402


R = np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0)))


def capture(obj):
    scene = bpy.context.scene
    cfg = read_settings(scene, obj)
    saved = scene.frame_current, scene.frame_subframe
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        job = Capture(scene, obj, cfg, folder)
        try:
            while not job.advance(bpy.context):
                pass
        finally:
            job.close()
            assert (scene.frame_current, scene.frame_subframe) == saved
        assert (folder / "hands.npy").exists() == cfg.grip
        with np.load(folder / "mesh.npz", allow_pickle=False) as arrays:
            assert ("grip" in arrays) == cfg.grip
        mesh = Mesh.load(folder, cfg)
        for key in ("pins", "hands", "body"):
            data = getattr(mesh, key)
            if data is not None:
                setattr(mesh, key, np.array(data, copy=True))
            del data
        return mesh


def sample(fabric, unit):
    scene = bpy.context.scene
    scene.unit_settings.scale_length = unit
    scene.cursor.location = (2, -3, 1)
    assert bpy.ops.nedo_cloth.hand_example(fabric=fabric, fingers=False) == {"FINISHED"}
    obj = bpy.context.active_object
    assert obj.data.shape_keys is None
    cfg = read_settings(scene, obj)
    assert cfg.grip and cfg.start == 1 and cfg.frames == 48
    assert cfg.grip_start == 1 and cfg.grip_close == 7 and cfg.grip_release == 27 and cfg.grip_end == 31
    scene.frame_set(14, subframe=.5)
    mesh = capture(obj)
    assert mesh.grip.shape == (len(mesh.rest), 2) and mesh.grip.dtype == np.float32
    assert mesh.hands.shape == (48, 2, 3, 4) and mesh.hands.dtype == np.float32
    assert not mesh.grip[mesh.pin].any() and not mesh.grip.all(axis=1).any()
    np.testing.assert_array_equal(mesh.pin, mesh.rest[:, 1] == mesh.rest[:, 1].max())
    for col, side in enumerate((-1, 1)):
        center = np.average(mesh.rest.astype(float), axis=0, weights=mesh.grip[:, col])
        for frame in range(1, 49):
            shift, angles, scale = pose(frame, 1, 7, 27, 31, side, fabric)
            expected = R @ np.array(Euler(angles).to_matrix()) @ np.diag(scale) @ R.T
            hand = mesh.hands[frame - 1, col]
            np.testing.assert_allclose(hand[:, :3], expected, atol=2e-6)
            np.testing.assert_allclose(hand[:, 3], center + R @ shift, atol=2e-6)
    return obj


def reject(obj, phrase):
    try:
        capture(obj)
    except ValueError as exc:
        assert phrase in str(exc), exc
    else:
        raise AssertionError(f"Invalid input accepted ({phrase})")


def edited(obj):
    scene = bpy.context.scene
    o = obj.nedo_cloth
    o.grip = False
    assert capture(obj).grip is None
    o.grip = True
    o.grip_left = o.grip_right = None
    reject(obj, "控制器")
    obj.rotation_euler = (.32, -.67, 1.12)
    scene.frame_set(5, subframe=.5)
    assert bpy.ops.nedo_cloth.grip_controllers() == {"FINISHED"}
    assert scene.frame_current == 5 and scene.frame_subframe == .5
    hands = capture(obj).hands
    axis = R @ np.array(obj.rotation_euler.to_matrix())[:, 0]
    assert np.dot(hands[17, 1, :, 3] - hands[17, 0, :, 3], axis) > .15
    original_left = o.grip_left
    o.grip_right = None
    assert bpy.ops.nedo_cloth.grip_controllers() == {"FINISHED"}
    assert o.grip_left == original_left
    o.grip_right = None
    o.grip_right_group = ""
    o.grip_release = 0
    parent = bpy.data.objects.new("Parent rig", None)
    scene.collection.objects.link(parent)
    parent.rotation_euler = (.09, 1.03, -.13)
    parent.scale = (.79, 1.12, 1.3)
    o.grip_left.parent = parent
    mesh = capture(obj)
    assert not mesh.grip[:, 1].any()
    np.testing.assert_array_equal(mesh.hands[:, 1], np.tile(np.eye(3, 4), (48, 1, 1)))
    scene.frame_set(23)
    world = np.array(o.grip_left.matrix_world)
    np.testing.assert_allclose(mesh.hands[22, 0, :, :3], R @ world[:3, :3] @ R.T, atol=2e-6)
    np.testing.assert_allclose(mesh.hands[22, 0, :, 3],
                               R @ world[:3, 3] * scene.unit_settings.scale_length, atol=2e-6)
    o.grip_close = -1
    reject(obj, "夹紧帧")
    o.grip_close = o.grip_start
    o.grip_release = o.grip_end
    o.fabric = "FISHNET"
    o.net_source = "DIAMOND"
    diamond = capture(obj)
    assert len(diamond.grip) == len(obj.data.edges)
    pairs = np.unique(np.sort([e.vertices[:] for e in obj.data.edges], axis=1), axis=0)
    np.testing.assert_allclose(diamond.grip, mesh.grip[pairs].mean(axis=1))
    overlap = obj.vertex_groups.new(name="Overlap")
    overlap.add([int(np.argmax(mesh.grip[:, 0]))], .1, "REPLACE")
    o.grip_right_group = overlap.name
    o.grip_right = original_left
    reject(obj, "重叠")
    o.grip_right = None
    o.grip_right_group = ""
    obj.vertex_groups[o.grip_left_group].add([int(mesh.pin.argmax())], .7, "REPLACE")
    reject(obj, "固定组")


def side_grip():
    scene = bpy.context.scene
    scene.unit_settings.scale_length = 1.
    assert bpy.ops.nedo_cloth.hand_example(fabric="STOCKING", gloves=False) == {"FINISHED"}
    obj = bpy.context.active_object
    obj.data.transform(Matrix.Rotation(-np.pi / 2., 4, "Z"))
    obj.data.update()
    o = obj.nedo_cloth
    o.grip_left = o.grip_right = None
    o.grip_left_group = ""
    assert bpy.ops.nedo_cloth.grip_controllers() == {"FINISHED"}
    hands = capture(obj).hands
    d = R.T @ (hands[17, 1, :, 3] - hands[0, 1, :, 3])
    # Front of this garment is world -X, and its right edge is along -Y.
    assert d[0] < -.04 and d[1] < -.05, d


if __name__ == "__main__":
    nedo_cloth.register()
    try:
        sample("WOVEN", 1.)
        sample("FISHNET", .01)
        edited(sample("STOCKING", .1))
        side_grip()
        print("NEDO_HAND_CAPTURE_PASS", bpy.app.version_string)
    finally:
        nedo_cloth.unregister()
