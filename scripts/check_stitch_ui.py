"""Blender --background --factory-startup --python-exit-code 1 --python scripts/check_stitch_ui.py"""
import json
from pathlib import Path
import sys
import tempfile

import bpy
import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth.capture import Capture  # noqa: E402
from nedo_cloth.properties import read_settings  # noqa: E402


def sample(obj):
    scene = bpy.context.scene
    cfg = read_settings(scene, obj)
    scene.frame_set(16, subframe=.25)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        capture = Capture(scene, obj, cfg, folder)
        try:
            while not capture.advance(bpy.context):
                pass
        finally:
            capture.close()
            assert (scene.frame_current, scene.frame_subframe) == (16, .25)
        job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
        assert job["settings"] == vars(cfg)
        with np.load(folder / "mesh.npz", allow_pickle=False) as data:
            arrays = dict(data)
        assert ("quads" in arrays) == ("quad_uv" in arrays) == cfg.stitch
        assert ("grip" in arrays) == cfg.grip
        for key, enabled in (("fingers", cfg.finger_collision), ("hands", cfg.grip)):
            path = folder / (key + ".npy")
            assert path.exists() == enabled
            if enabled:
                arrays[key] = np.load(path, allow_pickle=False)
                assert arrays[key].dtype == np.float32 and np.isfinite(arrays[key]).all()
                assert len(arrays[key]) == cfg.frames
        return cfg, arrays


def reject(obj, message):
    try:
        sample(obj)
    except ValueError as error:
        assert message in str(error), error
    else:
        raise AssertionError(f"Invalid input accepted ({message})")


def check_knit():
    scene = bpy.context.scene
    scene.unit_settings.scale_length = .01
    scene.cursor.location = (2, -1, 3)
    assert bpy.ops.nedo_cloth.stitch_example() == {"FINISHED"}
    obj = bpy.context.object
    o = obj.nedo_cloth
    o.refine, o.ladders = 2, .93
    cfg, arrays = sample(obj)
    assert cfg.stitch and cfg.grip and cfg.finger_collision and not cfg.net
    assert cfg.fabric == "STOCKING" and not cfg.refine and cfg.ladders == 0
    assert cfg.frames == 48 and cfg.start == 1 and cfg.stitch_detail == 1
    assert np.isclose(cfg.radius, .00030) and np.isclose(cfg.finger_margin, .0004)
    assert np.isclose(cfg.stitch_lock, .65) and np.isclose(cfg.stitch_bend, .22)
    assert np.isclose(cfg.tear_ratio, 1.49)
    assert np.isclose(cfg.finger_friction, .45) and cfg.gravity == 1.5
    quads, uv = arrays["quads"], arrays["quad_uv"]
    assert quads.shape == (36 * 48, 4) and quads.dtype == np.int32
    assert uv.shape == (36 * 48, 4, 2) and uv.dtype == np.float32
    np.testing.assert_array_equal(arrays["pin"].reshape(49, 37).sum(axis=1), [37] + 47 * [0] + [37])
    np.testing.assert_allclose(uv[..., 0], quads % 37 / 36, atol=1e-6)
    np.testing.assert_allclose(uv[..., 1], quads // 37 / 48, atol=1e-6)
    fingers = arrays["fingers"]
    assert fingers.shape[2:] == (3, 3) and fingers.shape[1] >= 10
    assert (fingers[:, :, 2, 0] > 0).all() and (fingers[:, :, 2, 0] < .025).all()
    ids = fingers[0, :, 2, 1]
    np.testing.assert_array_equal(np.unique(ids), np.arange(10))
    assert (ids == fingers[:, :, 2, 1]).all()
    assert np.abs(fingers[17, :, :2] - fingers[0, :, :2]).max() > .04
    # Disable hand pressure independently of animated collision geometry.
    o.grip, o.stitch_detail = False, 3
    obj.scale.x = -1
    cfg, changed = sample(obj)
    assert cfg.stitch_detail == 3 and not cfg.grip
    np.testing.assert_array_equal(changed["quads"], quads[:, ::-1])
    np.testing.assert_array_equal(changed["quad_uv"], uv[:, ::-1])
    np.testing.assert_allclose(changed["fingers"], fingers, atol=1e-6)
    o.finger_collision, o.grain = False, "X"
    obj.data.uv_layers.remove(obj.data.uv_layers.active)
    obj.data.update()
    cfg, changed = sample(obj)
    assert not changed["quad_uv"].any()
    np.testing.assert_allclose(changed["axis"], [-1, 0, 0], atol=1e-6)
    obj.modifiers.new("No triangles", "TRIANGULATE")
    reject(obj, "四边面")
    o.fabric = "WOVEN"
    cfg, changed = sample(obj)
    assert not cfg.stitch and not cfg.finger_collision


def check_custom():
    scene = bpy.context.scene
    assert bpy.ops.nedo_cloth.hand_example(fabric="FISHNET", gloves=False) == {"FINISHED"}
    obj = bpy.context.object
    o = obj.nedo_cloth
    assert not o.finger_collision and not o.stitch
    o.finger_collision, o.grip = True, False
    reject(obj, "手指")
    collection = bpy.data.collections.new("Fingers")
    scene.collection.children.link(collection)
    o.finger_collection = collection
    reject(obj, "集合")
    rod = bpy.data.objects.new("Middle", None)
    collection.objects.link(rod)
    rod["nedo_radius"], rod["nedo_half_length"], rod["nedo_finger_id"] = .55, 1.25, 2
    for frame, xyz in ((1, (2, 1, 3)), (48, (11, 9, -6))):
        rod.location = xyz
        rod.keyframe_insert(data_path="location", frame=frame)
    o.finger_margin_mm, o.finger_friction = .7, .25
    cfg, arrays = sample(obj)
    assert cfg.net and not cfg.grip and cfg.finger_collision
    assert np.isclose(cfg.finger_margin, .0007) and np.isclose(cfg.finger_friction, .25)
    f = arrays["fingers"]
    assert f.shape == (48, 1, 3, 3)
    np.testing.assert_allclose(f[0, 0, 2], [.0055, 2, 0], atol=1e-6)
    np.testing.assert_allclose(f[0, 0, 0], [.02, .0175, -.01], atol=1e-6)
    np.testing.assert_allclose(f[-1, 0, 1], [.11, -.0475, -.09], atol=1e-6)
    # An empty rig collection must not silently use the built-in hand.
    assert bpy.ops.nedo_cloth.hand_example(fabric="STOCKING", fingers=False) == {"FINISHED"}
    obj = bpy.context.object
    assert not obj.nedo_cloth.finger_collision and not obj.nedo_cloth.stitch
    sample(obj)
    obj.nedo_cloth.finger_collection = bpy.data.collections.new("Empty override")
    obj.nedo_cloth.finger_collision = True
    reject(obj, "集合")
    assert bpy.ops.nedo_cloth.hand_example(fabric="FISHNET") == {"FINISHED"}
    cfg, arrays = sample(bpy.context.object)
    assert cfg.net and cfg.grip and cfg.finger_collision and not cfg.stitch


def check_loose():
    mesh = bpy.data.meshes.new("Loose edge")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 2, 0)],
                     [(3, 4)], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new("Loose edge", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.nedo_cloth.fabric = "STOCKING"
    obj.nedo_cloth.stitch = True
    reject(obj, "松散边")


if __name__ == "__main__":
    nedo_cloth.register()
    try:
        check_knit()
        check_custom()
        check_loose()
        print("NEDO_STITCH_CAPTURE_PASS", bpy.app.version_string)
    finally:
        nedo_cloth.unregister()
