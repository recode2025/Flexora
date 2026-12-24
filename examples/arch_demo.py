# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the standalone Flexora arch swatch from the source checkout.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    --python examples/arch_demo.py -- path/to/Flexora-Arch-1.9.0.blend

Use Blender 4.5 for a file readable in 4.5 and later. No external assets,
installed extension, CUDA runtime or cache is needed.
"""

from math import cos, pi, sin
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402


def material(name, color, roughness, metal=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    return mat


def knit():
    mat = material("01 · Petrol jersey", (0.028, 0.073, 0.102), 0.58)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Sheen Weight"].default_value = 0.11
    coords = nodes.new("ShaderNodeTexCoord")
    coords.location = -1580, 0
    uv = nodes.new("ShaderNodeSeparateXYZ")
    uv.location = -1380, 0
    links.new(coords.outputs["UV"], uv.inputs[0])

    def math(op, a, b, x, y):
        node = nodes.new("ShaderNodeMath")
        node.operation = op
        node.location = x * 175, y * 210
        links.new(a, node.inputs[0])
        if isinstance(b, float):
            node.inputs[1].default_value = b
        elif b is not None:
            links.new(b, node.inputs[1])
        return node.outputs[0]

    # Bend the courses at the wales in UV space, so the knit follows the lift.
    col = math("MULTIPLY", uv.outputs[0], 2 * pi * 322, -7, 1)
    row = math("MULTIPLY", uv.outputs[1], 2 * pi * 338, -7, -1)
    wale = math("COSINE", col, None, -6, 1)
    bow = math("MULTIPLY", wale, 1.9, -5, 0)
    course = math("SINE", math("ADD", row, bow, -4, -1), None, -3, -1)
    texture = math("ADD", wale, course, -2, 0)
    bump = nodes.new("ShaderNodeBump")
    bump.location = -150, -100
    bump.inputs["Strength"].default_value = 0.38
    bump.inputs["Distance"].default_value = 0.000033
    links.new(texture, bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


RADIUS = 0.14


def swatch(scene, name, material, depth):
    radius = RADIUS - depth
    cols, rows = (128, 92) if not depth else (64, 12)
    positions, uv, quads = [], [], []
    for j in range(rows):
        for i in range(cols):
            u, v = i / (cols - 1), j / (rows - 1)
            angle = (u - 0.5) * 2.08
            positions.append(
                (radius * sin(angle), 0.28 * (v - 0.5), radius * cos(angle) - RADIUS)
            )
            uv.append((u, v))
            if i and j:
                p = len(positions) - 1
                quads.append((p - cols - 1, p - cols, p, p - 1))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(positions, [], quads)
    mesh.materials.append(material)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
    layer = mesh.uv_layers.new(name="Knit")
    layer.data.foreach_set("uv", np.array(uv, "f")[quads].ravel())
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    return ob


def pearl(parent, name, size, material, offset=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=size, segments=40, ring_count=20)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    obj.location = offset
    obj.data.materials.append(material)
    obj.data.polygons.foreach_set("use_smooth", np.ones(len(obj.data.polygons), bool))


def grips(scene):
    brass = material("03 · Brass", (0.92, 0.456, 0.105), 0.21, 0.69)
    for side, label in [(-1, "L"), (1, "R")]:
        ctrl = bpy.data.objects.new("Grip." + label + " · 抓点", None)
        ctrl.empty_display_size = 0.003
        scene.collection.objects.link(ctrl)
        for frame, x in [
            (1, 0.021),
            (6, 0.021),
            (30, 0.040),
            (36, 0.040),
            (46, 0.021),
            (96, 0.021),
        ]:
            ctrl.location = (side * x, 0, (RADIUS**2 - x**2) ** 0.5 - RADIUS + 0.0012)
            ctrl.keyframe_insert("location", frame=frame)
        pearl(ctrl, "Brass." + label, 0.00185, brass)
        yield ctrl


def indicators(scene, finger, actual):
    """Ring at the requested pose, bead at the solved, compliant fingertip."""
    ring = material("06 · Coral", (1.0, 0.11, 0.025), 0.24)
    ring.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (
        0.76,
        0.07,
        0.01,
        1.0,
    )
    ring.node_tree.nodes["Principled BSDF"].inputs[
        "Emission Strength"
    ].default_value = 0.42
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.00215, minor_radius=0.00021, major_segments=56, minor_segments=12
    )
    hoop = bpy.context.object
    hoop.name = "Coral · 目标环"
    hoop.parent = finger
    hoop.location = (0, 0, 0)
    hoop.data.materials.append(ring)
    hoop.constraints.new("COPY_ROTATION").target = scene.camera
    pearl(
        actual,
        "Mint · 实际接触点",
        0.00142,
        material("07 · Mint", (0.073, 0.90, 0.62), 0.22, 0.13),
    )
    for marker in (hoop, bpy.context.object):
        for frame, scale in ((1, 0), (49, 0), (55, 1), (86, 1), (89, 0)):
            marker.scale = (scale,) * 3
            marker.keyframe_insert("scale", frame=frame)


def studio(scene):
    cam = bpy.data.objects.new("Camera · Knit study", bpy.data.cameras.new("Detail"))
    cam.data.type = "ORTHO"
    cam.data.clip_start = 0.001
    scene.collection.objects.link(cam)
    scene.camera = cam
    for frame, yaw, scale, y in [
        (1, 10, 0.152, -0.006),
        (39, 10, 0.152, -0.006),
        (66, 46, 0.110, 0.003),
        (80, 46, 0.110, 0.003),
        (96, 10, 0.152, -0.006),
    ]:
        angle = yaw * pi / 180
        direction = Vector((-sin(angle), -0.36, cos(angle))).normalized()
        cam.location = Vector((0, y, 0)) + 0.25 * direction
        right = Vector((0, 1, 0)).cross(direction).normalized()
        up = direction.cross(right)
        cam.rotation_euler = Matrix([right, up, direction]).transposed().to_euler()
        cam.data.ortho_scale = scale
        cam.keyframe_insert("location", frame=frame)
        cam.keyframe_insert("rotation_euler", frame=frame)
        cam.data.keyframe_insert("ortho_scale", frame=frame)
    for name, position, size, power, color in [
        ("Key", (-0.106, 0.134, 0.107), 0.12, 1.3, (1, 0.86, 0.68)),
        ("Fill", (0.132, -0.055, 0.14), 0.17, 0.75, (0.63, 0.83, 1)),
        ("Edge", (0.26, 0.08, -0.04), 0.17, 1.55, (0.58, 0.81, 1)),
    ]:
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy, lamp.size, lamp.color = 0.63 * power, size, color
        ob = bpy.data.objects.new(name, lamp)
        scene.collection.objects.link(ob)
        ob.location = position
        ob.rotation_euler = (-ob.location).to_track_quat("-Z", "Y").to_euler()
    scene.world = bpy.data.worlds.new("Porcelain")
    scene.world.color = (0.24, 0.26, 0.29)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1248, 1080
    scene.render.resolution_percentage = 100
    scene.render.filepath = "//renders/arch_"


def make(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    context, scene = bpy.context, bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 96, 24
    studio(scene)
    swatch(
        scene,
        "01 · 暖色内衬",
        material("02 · Apricot", (0.94, 0.41, 0.21), 0.67),
        0.003,
    )
    original = swatch(scene, "02 · 原始样布", knit(), 0)
    original.select_set(True)
    context.view_layer.objects.active = original
    original.nedo_cloth.arch_width_mm = 36
    original.nedo_cloth.arch_radius_mm = 18
    original.nedo_cloth.rung_fibers = 4
    scene.frame_set(1)
    if bpy.ops.nedo_cloth.arch_tear() != {"FINISHED"}:
        raise RuntimeError("Could not build arch")
    obj = context.active_object
    obj.name = "03 · 拱形破口"
    obj["nedo_source"].nedo_cloth.last_take = obj.name
    (threads,) = [o for o in obj.children if o.type == "MESH"]
    threads.name = "04 · 梯纹和横丝"
    threads.data.materials[0] = material("05 · Silk", (0.011, 0.032, 0.051), 0.44)
    obj.nedo_cloth.arch_pull_a, obj.nedo_cloth.arch_pull_b = grips(scene)
    finger = obj["flexora_finger"]
    finger.name = "Tip · 指尖目标"
    finger.empty_display_size = 0.0026
    for frame, pos, engage in [
        (1, (-10, 6, -7), 0),
        (46, (-10, 6, -7), 0),
        (54, (-10, 7, 0), 0),
        (59, (-10, 9, 4), 1),
        (66, (-10, 10, 12), 1),
        (70, (-10, 10, 12), 1),
        (80, (-2, 12, 26), 1),
        (82, (-2, 12, 26), 1),
        (88, (-2, 8, 0), 0),
        (96, (-2, 6, -7), 0),
    ]:
        finger.location = Vector(pos) * 0.001
        finger.keyframe_insert("location", frame=frame)
        obj.nedo_cloth.hook_engage = engage
        obj.nedo_cloth.keyframe_insert("hook_engage", frame=frame)
    for item in list(context.selected_objects):
        item.select_set(False)
    context.view_layer.objects.active = obj
    obj.select_set(True)
    if bpy.ops.nedo_cloth.animate_run() != {"FINISHED"}:
        raise RuntimeError("Could not animate run")
    if bpy.ops.nedo_cloth.bake_hook() != {"FINISHED"}:
        raise RuntimeError("Could not bake the hooked stitches")
    actual = obj["flexora_hook_tip"]
    actual.name = "Response · 受力指尖"
    indicators(scene, finger, actual)
    for item in list(context.selected_objects):
        item.select_set(False)
    context.view_layer.objects.active = obj
    obj.select_set(True)
    for frame, name in [
        (1, "初始"),
        (30, "拉开"),
        (46, "松手留痕"),
        (54, "橙色目标环 · 薄荷色受力指尖"),
        (66, "轻抬 12 mm"),
        (80, "横移 8 mm · 续撕"),
        (96, "移开留孔"),
    ]:
        scene.timeline_markers.new(name, frame=frame)
    scene.frame_set(1)
    for area in context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.region_3d.view_perspective = "CAMERA"
            view.region_3d.view_camera_zoom = 0
            view.clip_start = 0.001
            view.overlay.show_overlays = False
            view.shading.type = "SOLID"
            view.shading.color_type = "MATERIAL"
            view.shading.show_cavity = True
    # Blender's factory Shading workspace remembers the builder's Documents
    # folder. Clear the whole fixed-size directory field before shortening it.
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params:
                    space.params.directory = b"." * len(space.params.directory)
                    space.params.directory = b"//"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    nedo_cloth.unregister()


def verify(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    ctx = bpy.context
    scene = ctx.scene
    obj = scene.objects["03 · 拱形破口"]
    assert not bpy.data.libraries and not any(
        i.source == "FILE" for i in bpy.data.images
    )

    def opening():
        from mathutils.bvhtree import BVHTree

        tree = BVHTree.FromObject(obj, ctx.evaluated_depsgraph_get())
        return sum(
            tree.ray_cast((x, y, 0.05), (0, 0, -1))[0] is None
            for x in np.linspace(-0.014, 0.006, 52)
            for y in np.linspace(0.009, 0.020, 24)
        )

    target = obj["flexora_finger"]
    actual = obj["flexora_hook_tip"]
    ring = scene.objects["Coral · 目标环"]
    bead = scene.objects["Mint · 实际接触点"]
    assert ring.parent == target and bead.parent == actual
    peaks, drops = {}, {}
    for frame in (1, 30, 46, 54, 66, 70, 72, 74, 76, 78, 80, 82, 88, 96, 1):
        scene.frame_set(frame)
        mesh = obj.evaluated_get(ctx.evaluated_depsgraph_get()).data
        xyz = np.empty(len(mesh.vertices) * 3, "f")
        mesh.vertices.foreach_get("co", xyz)
        pts = xyz.reshape(-1, 3)
        # During the two-grip pull the tallest point of the uncut sleeve
        # can be outside the shot. Verify the active rim in camera space.
        labels = np.empty(len(pts), dtype=np.int32)
        mesh.attributes["flexora_contour"].data.foreach_get("value", labels)
        rim = pts[labels == 1]
        peak = Vector(rim[rim[:, 2].argmax()])
        peaks[frame] = peak
        drops[frame] = actual["broken"]
        screen = world_to_camera_view(scene, scene.camera, peak)
        assert 0 < screen.x < 1 and 0 < screen.y < 1
        grip = obj["flexora_spread_left"]
        released = int(grip["broken"])
        if frame == 46:
            before = opening()
            retained = released
        if frame == 96:
            after = opening()
        if frame >= 46:
            assert released == retained > 0 and grip["force_N"] < 1e-6
        elif frame == 1:
            assert released == 0
        elif frame == 30:
            assert released > 0 and grip["force_N"] > 0
        offset = (target.location - actual.location).length
        for marker, parent in ((ring, target), (bead, actual)):
            assert (
                marker.matrix_world.translation - parent.matrix_world.translation
            ).length < 1e-6
        if frame == 80:
            assert offset > 0.0002 and actual["force_N"] > 0
        print(
            "FRAME",
            frame,
            "peak_mm",
            tuple(round(v * 1000, 2) for v in peak),
            "tip_mm",
            tuple(round(v * 1000, 3) for v in actual.location),
            "force_N",
            round(actual["force_N"], 4),
            "drops",
            drops[frame],
            flush=True,
        )
    print("OPEN", before, after, "PEAK_FORCE", obj["flexora_hook_peak"], flush=True)
    assert peaks[66].z > 0.007 and peaks[80].z > 0.015
    assert peaks[80].x - peaks[66].x > 0.003 and peaks[96].z < 0.002
    assert drops[66] == 0 and drops[96] >= drops[80] > 0 and after > before + 10
    print("ARCH_DEMO_PASS", bpy.app.version_string)


if __name__ == "__main__":
    if not bpy.app.background or "--" not in sys.argv:
        raise RuntimeError("Run in background Blender with a new output path after --")
    output = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    if output.suffix.lower() != ".blend" or output.exists():
        raise ValueError("Provide a new .blend path")
    output.parent.mkdir(parents=True, exist_ok=True)
    make(output)
    verify(output)
