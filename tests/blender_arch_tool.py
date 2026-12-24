"""Self-contained arch, real mesh cut-outs and live finger tracking in Blender."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth import arch_tool  # noqa: E402


def coordinates(obj):
    ctx = bpy.context
    ctx.view_layer.update()
    evaluated = obj.evaluated_get(ctx.evaluated_depsgraph_get()).data
    out = np.empty(3 * len(evaluated.vertices), "f")
    evaluated.vertices.foreach_get("co", out)
    return out.reshape(-1, 3)


def curved_case(context):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=.047, depth=.24, end_fill_type="NOTHING")
    source = context.active_object
    source.scale = (-1.02, 1.1, 1.0)
    # Use a different chord centre and front axis, and an existing finger.
    context.scene.cursor.location = (.003, -.052, .001)
    external = bpy.data.objects.new("Finger", None)
    context.scene.collection.objects.link(external)
    external.location = (.002, -.051, .010)
    opts = source.nedo_cloth
    opts.arch_finger = external
    opts.arch_width_mm = 31
    opts.arch_roll = .14
    opts.rung_fibers = 6
    assert bpy.ops.nedo_cloth.arch_tear() == {"FINISHED"}
    obj = context.active_object
    assert obj["flexora_finger"] == external and external.parent is None
    child, = obj.children
    assert child["flexora_plies"] == 6
    assert not obj.data.validate(verbose=True)
    anchor = Vector(obj["flexora_anchor"])
    normal = Vector(obj["flexora_normal"])
    assert normal.y < -.97
    tree = BVHTree.FromObject(obj, context.evaluated_depsgraph_get())
    # A ray through the open mouth must hit the intact back of the stocking.
    hit, _, _, distance = tree.ray_cast(anchor + .02 * normal, -normal)
    assert hit and distance > .11, distance
    initial = coordinates(obj)
    external.location.y -= .01
    diff = coordinates(obj) - initial
    assert np.max(-diff[:, 1]) > .009
    assert np.max(abs(diff[initial[:, 1] > 0])) < 1e-7
    assert bpy.ops.nedo_cloth.source() == {"FINISHED"}
    assert not external.hide_get()

    # Reject an oversized patch without leaving partial output objects.
    opts.arch_finger = None
    opts.arch_width_mm = 250

    def counts():
        return tuple(len(ids) for ids in (bpy.data.objects, bpy.data.meshes, bpy.data.node_groups))

    before = counts()
    try:
        arch_tool.create(context, source)
    except ValueError as exc:
        assert "破口" in str(exc) or "tear" in str(exc).lower()
    else:
        raise AssertionError("Oversized tear should fail")
    assert counts() == before and not source.hide_get() and not source.hide_render
    assert context.active_object == source and opts.last_take == obj.name


def main(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    context = bpy.context
    curved_case(context)
    bpy.ops.mesh.primitive_plane_add(size=0.20)
    source = context.active_object
    source.scale = (1.2, 1.3, 1.0)
    source.location = (0.1, -0.2, 0.4)
    context.scene.cursor.location = source.location
    source.data.materials.append(bpy.data.materials.new("knit"))
    source.material_slots[0].link = "OBJECT"
    source.material_slots[0].material = bpy.data.materials.new("override")
    source.data.color_attributes.new("TestTint", "FLOAT_COLOR", "POINT")
    tint = source.data.color_attributes["TestTint"]
    for entry in tint.data:
        entry.color = (0.2, 0.4, 0.8, 1.0)
    for entry in source.data.color_attributes.new("Weave", "BYTE_COLOR", "CORNER").data:
        entry.color_srgb = (0.2, 0.4, 0.8, 1.0)
    source.nedo_cloth.arch_width_mm = 36
    assert bpy.ops.nedo_cloth.arch_tear() == {"FINISHED"}
    result = context.active_object
    assert result == context.active_object and result["nedo_source"] == source
    assert source.hide_get() and source.hide_render
    assert len(source.data.vertices) == 4 and len(source.data.polygons) == 1
    finger = result["flexora_finger"]
    yarn, = (o for o in result.children if o.type == "MESH")
    assert yarn["nedo_rungs"] and len(yarn.data.polygons) > 100
    assert result.data.materials[0] == source.material_slots[0].material == yarn.data.materials[0]
    assert result.data.uv_layers.active and yarn.data.uv_layers.active
    mesh = result.data
    print("MESH", len(mesh.vertices), len(mesh.polygons), flush=True)
    assert not mesh.validate(verbose=True)
    assert all(v.normal.z > 0.98 for v in mesh.vertices)
    expected = np.array([0.2, 0.4, 0.8, 1.0])
    for piece in (mesh, yarn.data):
        assert np.allclose([c.color[:] for c in piece.color_attributes["TestTint"].data], expected)
        colors = np.empty(4 * len(piece.loops), "f")
        piece.color_attributes["Weave"].data.foreach_get("color_srgb", colors)
        assert np.allclose(colors.reshape(-1, 4), expected, atol=0.008)
    uv = mesh.uv_layers.active.data
    local = source.matrix_world.inverted()
    for i, loop in enumerate(mesh.loops):
        xyz = local @ mesh.vertices[loop.vertex_index].co
        assert np.allclose(uv[i].uv, np.array(xyz[:2]) / 0.2 + 0.5, atol=1e-4)
    markers = np.asarray([v.value for v in mesh.attributes["flexora_contour"].data])
    print("CONTOURS", np.bincount(markers), flush=True)
    assert (markers == 1).sum() >= 100 and (markers == 2).sum() >= 100
    tree = BVHTree.FromObject(result, context.evaluated_depsgraph_get())

    def open_at(x, y):
        origin = Vector(result["flexora_anchor"]) + Vector((x * 0.036, y * 0.036, 0.1))
        return tree.ray_cast(origin, (0, 0, -1))[0] is None

    assert open_at(0., 0.1) and open_at(-0.26, -0.35)
    assert not open_at(.1, -.4) and not open_at(-.26, .45)
    baseline = coordinates(result)
    yarn_start = coordinates(yarn)
    start = finger.location.copy()
    finger.location.z += 0.010
    lift = (coordinates(result) - baseline)[:, 2]
    assert lift.max() > .009
    assert (coordinates(yarn) - yarn_start)[:, 2].max() > .009
    assert lift[baseline[:, 1] < source.location.y].max() < 1.e-7
    finger.location.x += .021
    across = (coordinates(result) - baseline)[:, 2]
    assert np.argmax(across) != np.argmax(lift) and across.max() > .009
    finger.location = start
    assert np.allclose(coordinates(result), baseline)
    assert bpy.ops.nedo_cloth.source() == {"FINISHED"}
    assert source == context.active_object and not source.hide_get()
    assert result.hide_get() and yarn.hide_get() and finger.hide_get()
    assert bpy.ops.nedo_cloth.result() == {"FINISHED"}
    assert result == context.active_object and not result.hide_get()
    assert not yarn.hide_get() and not finger.hide_get()
    filename = folder / "arch.blend"
    name = result.name
    bpy.ops.wm.save_as_mainfile(filepath=str(filename))
    nedo_cloth.unregister()
    bpy.ops.wm.open_mainfile(filepath=str(filename))
    result = bpy.data.objects[name]
    result["flexora_finger"].location.z += .01
    assert (coordinates(result) - baseline)[:, 2].max() > .009
    print("ARCH_PASS", bpy.app.version_string, flush=True)


if __name__ == "__main__":
    assert bpy.app.background
    with TemporaryDirectory() as work:
        main(Path(work))
