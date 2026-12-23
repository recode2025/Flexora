"""Blender --background --factory-startup --python-exit-code 1 --python scripts/check_fingers.py"""
from pathlib import Path
import sys
import time

import bpy
import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth.finger_capture import FingerCapture  # noqa: E402


Y_UP = np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0)))


def snapshot(capture, frame):
    bpy.context.scene.frame_set(frame)
    data = capture.sample(bpy.context.evaluated_depsgraph_get())
    assert data.shape == (capture.count, 3, 3) and data.dtype == np.float32
    assert np.isfinite(data).all() and (data[:, 2, 0] > 0).all()
    assert not data[:, 2, 2].any()
    return data


def gloves(unit):
    scene = bpy.context.scene
    scene.unit_settings.scale_length = unit
    scene.cursor.location = (.27, -.3, .51)
    assert bpy.ops.nedo_cloth.hand_example(fabric="STOCKING") == {"FINISHED"}
    cloth = bpy.context.active_object
    opts = cloth.nedo_cloth
    opts.grip = False
    capture = FingerCapture(cloth, unit)
    assert capture.count == 46
    first = snapshot(capture, 1)
    ids = first[:, 2, 1].astype(int)
    np.testing.assert_array_equal(np.bincount(ids), [5, 6, 4, 4, 4] * 2)
    # The open fingers clear the entire finite swatch, including its side
    # edges. Test the capsule spines against the XZ rectangle at 101 points.
    t = np.linspace(0., 1., 101)[:, None, None]
    origin = Y_UP @ cloth.location * unit
    points = (1-t) * first[:, 0] + t * first[:, 1] - origin
    outside = np.maximum(np.abs(points) - (.15, .2, 0.), 0.)
    clearance = np.linalg.norm(outside, axis=2) - first[:, 2, 0]
    assert clearance.min() > .001, clearance.min()
    closed = snapshot(capture, 7)
    np.testing.assert_allclose(closed[:, 2], first[:, 2], atol=1e-7)
    for shift, ctrl in ((0, opts.grip_left), (5, opts.grip_right)):
        mat = Y_UP @ np.asarray(ctrl.matrix_world.to_quaternion().to_matrix())
        center = Y_UP @ ctrl.matrix_world.translation * unit
        local = (closed[:, :2] - center) @ mat
        thumb = (local[ids == shift, :, 1] + closed[ids == shift, 2, :1]).max()
        index = (local[ids == shift+1, -1, 1] - closed[ids == shift+1, 2, 0]).min()
        np.testing.assert_allclose((thumb, index), (-.0011, .0011), atol=1e-6)
        assert np.linalg.norm(local[ids == shift+1, -1][-1, [0, 2]]) < .002
    reopened = snapshot(capture, 31)
    for offset in (0, 5):
        def spread(frame):
            return np.linalg.norm(frame[ids == offset, 1][-1] - frame[ids == offset+1, 1][-1])
        assert spread(closed) < .023 and spread(first) > .05
        np.testing.assert_allclose(spread(first), spread(reopened), atol=1e-6)
    dg = bpy.context.evaluated_depsgraph_get()
    start = time.perf_counter()
    for _ in range(100):
        capture.sample(dg)
    print("Finger sampling only (ms/frame)", round(10 * (time.perf_counter() - start), 3))
    return cloth


def manual(cloth, unit):
    scene = bpy.context.scene
    sources = bpy.data.collections.new("Capsules")
    scene.collection.children.link(sources)
    cloth.nedo_cloth.finger_collection = sources
    try:
        FingerCapture(cloth, unit)
    except ValueError:
        pass
    else:
        raise AssertionError("No finger in the explicit collection")
    obj = bpy.data.objects.new("Joint", None)
    sources.objects.link(obj)
    obj.scale = (1.5, .75, 2.)
    obj.rotation_euler.x = np.pi / 2
    obj.empty_display_size = .012 / unit
    obj["nedo_finger_id"] = 22
    obj["nedo_radius"] = .005 / unit
    for f in (1, 3):
        obj.location.y = f * .017 / unit
        obj.keyframe_insert(data_path="location", frame=f)
    capture = FingerCapture(cloth, unit)
    assert capture.count == 1
    for f in (1, 3):
        data = snapshot(capture, f)
        np.testing.assert_allclose(data[0], [(0., 0., -f*.017-.024),
                                             (0., 0., -f*.017+.024),
                                             (.0075, 22., 0.)], atol=1e-7)
    obj["nedo_half_length"] = .021 / unit
    obj.update_tag()
    updated = snapshot(capture, 1)
    np.testing.assert_allclose(np.linalg.norm(updated[0, 1] - updated[0, 0]), .084, atol=1e-6)
    obj["nedo_radius"] = -1.
    obj.update_tag()
    try:
        snapshot(capture, 1)
    except ValueError as exc:
        assert "nedo_radius" in str(exc)
    else:
        raise AssertionError("Negative radius accepted")
    bpy.data.objects.remove(obj, do_unlink=True)
    return sources


def armature(cloth, sources, unit):
    rig = bpy.data.objects.new("Hand", bpy.data.armatures.new("Hand"))
    sources.objects.link(rig)
    rig.location = (2., 3., 4.)
    rig.scale = (1., 2., 3.)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for i, name in enumerate(("DEF-f_index.01.L", "mixamorig:RightHandPinky2", "左手无名指",
                              "spine", "CTRL-f_index.01.L", "Manual")):
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = (i, 0, 0), (i, 1, 0)
        bone.use_deform = not name.startswith("CTRL")
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.pose.bones["Manual"]["nedo_finger_id"] = 12
    index = rig.pose.bones["DEF-f_index.01.L"]
    index["nedo_radius"] = .004 / unit
    for f in (1, 4):
        index.location.z = f
        index.keyframe_insert(data_path="location", frame=f)
    capture = FingerCapture(cloth, unit)
    assert capture.count == 4
    for f in (1, 4):
        data = snapshot(capture, f)
        assert sorted(data[:, 2, 1]) == [1, 3, 9, 12]
        row = data[data[:, 2, 1] == 1][0]
        np.testing.assert_allclose(row[:2], np.array(((2, 4+3*f, -3), (2, 4+3*f, -5))) * unit,
                                   atol=1e-6)
        np.testing.assert_allclose(row[2, 0], .012, atol=1e-6)


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Run this check in a fresh background Blender process")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    try:
        gloves(1.)
        garment = gloves(.01)
        group = manual(garment, .01)
        armature(garment, group, .01)
        print("NEDO_FINGER_CAPTURE_PASS", bpy.app.version_string)
    finally:
        nedo_cloth.unregister()
