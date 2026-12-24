"""Headless check for live stocking contact, including standalone .blend playback."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nedo_cloth.rim_lift import attach  # noqa: E402


def run(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    context = bpy.context
    width = 0.036
    normal = Vector((0.6, 0., 0.8))
    up = Vector((0., 1., 0.))
    across = up.cross(normal)
    # If the finger is deleted, its default zero vector would be directly over
    # the centre sample. This makes an accidental contact at the origin visible.
    anchor = -width * (0.2 * normal + 0.31 * up)

    def point(x, y, h):
        return anchor + width * (across*x + up*y + normal*h)

    samples = [
        point(-0.24, 0.31, -0.03), point(0., 0.31, 0.), point(0.24, 0.31, -0.03),
        point(0., -0.04, 0.), point(0., 0.94, 0.), point(0., 0.31, -0.56),
        point(0., 0.31, -0.05),
    ]

    def garment(name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(samples, [], [])
        obj = bpy.data.objects.new(name, me)
        context.collection.objects.link(obj)
        return obj

    cloth = garment("Stocking")
    mask = cloth.data.attributes.new("flexora_tear_patch", "FLOAT", "POINT")
    mask.data.foreach_set("value", [1., 1., 1., 1., 1., 1., 0.])
    yarn = garment("Yarn")
    finger = bpy.data.objects.new("Tip", None)
    context.collection.objects.link(finger)
    finger.parent = yarn.parent = cloth
    attach(cloth, finger, anchor, normal, up, width)
    attach(yarn, finger, anchor, normal, up, width, radius=0.35*width, reach=0.48*width, strength=0.5)

    def displacements(obj):
        result = obj.evaluated_get(context.evaluated_depsgraph_get())
        assert len(result.data.vertices) == len(samples)
        delta = [(v.co - rest)/width for v, rest in zip(result.data.vertices, samples)]
        assert all(v.cross(normal).length < 1.e-5 for v in delta)
        return [v.dot(normal) for v in delta]

    def near(a, b=0.):
        assert abs(a - b) < 1.e-5, (a, b)

    for x, height, chosen in ((-0.24, 0.24, 0), (0.24, 0.16, 2)):
        finger.location = point(x, 0.31, height)
        offsets = displacements(cloth)
        near(offsets[chosen], height + 0.03)
        near(offsets[2-chosen])
        assert 0. < offsets[1] < height
        for value in offsets[3:]:
            near(value)
        near(displacements(yarn)[chosen], 0.5 * offsets[chosen])
    finger.location = point(0., 0.31, 0.21)
    near(displacements(cloth)[6])
    near(displacements(yarn)[6], 0.13)
    for x, height in ((0., -0.1), (0., 1.), (1.2, 0.20)):
        finger.location = point(x, 0.31, height)
        for offset in displacements(cloth):
            near(offset)
    finger.location = point(0., 0.31, 0.72)
    assert 0. < displacements(cloth)[1] < 0.72
    near(displacements(yarn)[1])
    # Parent movement and uniform scale must not change local contact.
    cloth.location = (0.23, -0.04, 0.13)
    cloth.rotation_euler = (0.23, -0.27, 0.73)
    cloth.scale = (1.4, 1.4, 1.4)
    for frame, h in ((1, -0.1), (8, 0.29), (16, 1.1)):
        finger.location = point(0., 0.31, h)
        finger.keyframe_insert("location", frame=frame)
    project = folder / "rim.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    bpy.ops.wm.open_mainfile(filepath=str(project), use_scripts=False)
    # No registration, handlers, scripted expressions or external cache.
    cloth = bpy.data.objects["Stocking"]
    assert not hasattr(bpy.types.Object, "nedo_cloth")
    for frame, h in ((16, 0.), (8, 0.29), (1, 0.), (8, 0.29)):
        context.scene.frame_set(frame)
        near(displacements(cloth)[1], h)
    bpy.data.objects.remove(bpy.data.objects["Tip"], do_unlink=True)
    for offset in displacements(cloth):
        near(offset)
    for v, original in zip(cloth.data.vertices, samples):
        near((v.co - original).length)
    print("RIM_PASS", bpy.app.version_string, flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Run in background Blender.")
    with TemporaryDirectory() as work:
        run(Path(work))
