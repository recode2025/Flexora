# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a portable, pre-torn knit swatch with two compliant wooden tools.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    --python examples/spread_demo.py -- path/to/Flexora-Spread-1.9.0.blend

Build with Blender 4.5. Add --verify immediately after -- to test an existing
file with no add-on registered. All transforms, shape keys and shaders are local.
"""

from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "mizi")]
from arch_demo import RADIUS, knit, material, swatch  # noqa: E402
from dowel import dowel  # noqa: E402


CLOTH = "03 · 双棒样布"
CONTACTS = ("flexora_spread_left", "flexora_spread_right")
SIDES = ("L", "R")
RIM = 0.018
CAP = 0.0042


def studio(scene):
    camera = bpy.data.cameras.new("Knit close-up")
    camera.type = "ORTHO"
    camera.clip_start = 0.001
    for frame, width in ((1, 0.133), (56, 0.133), (72, 0.105)):
        camera.ortho_scale = width
        camera.keyframe_insert("ortho_scale", frame=frame)
    cam = bpy.data.objects.new("Camera · 双棒", camera)
    scene.collection.objects.link(cam)
    scene.camera = cam
    look = Vector((-0.08, -0.21, 1)).normalized()
    right = Vector((0, 1, 0)).cross(look).normalized()
    cam.location = Vector((0, -0.003, 0)) + 0.23 * look
    cam.rotation_euler = (
        Matrix([right, look.cross(right), look]).transposed().to_euler()
    )

    for name, position, size, watts, tint in (
        ("Key", (-0.124, 0.08, 0.09), 0.10, 1.1, (1, 0.88, 0.73)),
        ("Fill", (0.108, -0.04, 0.15), 0.14, 0.70, (0.64, 0.85, 1)),
        ("Rim", (0.19, 0.09, 0.025), 0.083, 1.2, (0.86, 0.93, 1)),
    ):
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.size, light.color = 0.76 * watts, size, tint
        lamp = bpy.data.objects.new(name, light)
        scene.collection.objects.link(lamp)
        lamp.location = position
        lamp.rotation_euler = (-lamp.location).to_track_quat("-Z", "Y").to_euler()
    scene.world = bpy.data.worlds.new("Daylight")
    scene.world.color = (0.10, 0.14, 0.20)
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1320, 1140
    scene.render.resolution_percentage = 100
    scene.render.filepath = "//renders/spread_"


def grips(scene):
    # Start on the two lips of the 36 mm opening. A low initial load precedes
    # the stronger left pull, then the right side catches up. Offsets in mm.
    z = (RADIUS**2 - RIM**2) ** 0.5 - RADIUS
    for side, name in enumerate(("Pull.L · 左棒目标", "Pull.R · 右棒目标")):
        obj = bpy.data.objects.new(name, None)
        scene.collection.objects.link(obj)
        obj.empty_display_type = "CIRCLE"
        obj.empty_display_size = 0.005
        obj.show_in_front = True
        sign = 2 * side - 1
        origin = Vector((sign * RIM, 0, z))
        for frame, left, right in (
            (1, (0, 0, 0), (0, 0, 0)),
            (6, (0, 0, 0), (0, 0, 0)),
            (16, (-2.5, -0.2, 2), (2.5, 0.3, 2)),
            (32, (-17, -1, 5), (8, 1, 3)),
            (44, (-21, -2, 7), (16, 1, 5)),
            (52, (-21, -2, 7), (16, 1, 5)),
            (62, (-21, -2, 7), (16, 1, 5)),
            (70, (-64, -12, 15), (64, 12, 15)),
            (72, (-64, -12, 15), (64, 12, 15)),
        ):
            obj.location = origin + 0.001 * Vector((left, right)[side])
            obj.keyframe_insert("location", frame=frame)
        yield obj


def attach_tools(scene, obj):
    # The empty is a surface point. Put the centre of each spherical cap one
    # radius above it, and leave the keyed target independent of the tool.
    for sign, label, key in zip((-1, 1), SIDES, CONTACTS):
        rod = dowel(scene.collection, CAP, "Beech." + label)
        # These rods cast full shadows on the matte studio cloth.
        tree = rod.data.materials[0].node_tree
        shader = tree.nodes["Principled BSDF"]
        shader.inputs["Emission Strength"].default_value = 0.04
        output = tree.nodes["Material Output"]
        tree.links.new(shader.outputs[0], output.inputs["Surface"])
        rod.parent = obj[key]
        rod.location = (0, 0, CAP)
        rod.rotation_euler = (
            Vector((sign, sign * 0.30, 0.32)).to_track_quat("X", "Z").to_euler()
        )


def notes():
    text = bpy.data.texts.new("Read me · 打开说明.txt")
    text.write(
        "Flexora    /    01–72    /    24 fps\n\n"
        "空格播放，F12 渲染。比较第 16 帧轻拉、第 44 帧撑开和第 72 帧松手。\n"
        "修改动作时安装 Flexora，编辑 Pull.L 和 Pull.R 的位置关键帧。\n"
        "选中「03 · 双棒样布」，按 N 进入 Flexora，点「烘焙双棒逐针撕裂」。\n"
        "选中左、右棒接触点，在自定义属性中查看 force_N 和 broken。力值仅供动画参考。\n\n"
        "Press Space to play or F12 to render. Compare the light pull at 16,\n"
        "the full spread at 44 and the remaining runs at 72.\n"
        "To edit, install Flexora, key both Pull.L and Pull.R, then select\n"
        "03 · 双棒样布 and rebake with N > Flexora > 烘焙双棒逐针撕裂.\n"
        "Each solved contact stores force_N and the shared dropped stitch counts.\n"
        "Forces are illustrative values from the local animation model.\n"
    )


def make(path):
    import nedo_cloth

    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    ctx, scene = bpy.context, bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 72, 24
    scene.unit_settings.length_unit = "MILLIMETERS"
    studio(scene)
    backing = material("Lining · Apricot", (0.94, 0.395, 0.145), 0.67)
    swatch(scene, "01 · 暖色衬底", backing, 0.003)
    cloth = knit()
    cloth.diffuse_color = (0.006, 0.028, 0.042, 1)
    shader = cloth.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = cloth.diffuse_color
    shader.inputs["Sheen Weight"].default_value = 0.045
    bump = next(n for n in cloth.node_tree.nodes if n.type == "BUMP")
    bump.inputs["Strength"].default_value = 0.50
    bump.inputs["Distance"].default_value = 0.000059
    source = swatch(scene, "02 · 原始样布", cloth, 0)
    source.select_set(True)
    ctx.view_layer.objects.active = source
    source.nedo_cloth.arch_width_mm = 2 * RIM * 1000
    source.nedo_cloth.arch_length = 1.16
    source.nedo_cloth.rung_fibers = 4
    scene.frame_set(1)
    if bpy.ops.nedo_cloth.arch_tear() != {"FINISHED"}:
        raise RuntimeError("Could not seed the opening")
    obj = ctx.active_object
    obj.name = CLOTH
    source.nedo_cloth.last_take = obj.name
    (yarn,) = [child for child in obj.children if child.type == "MESH"]
    yarn.name = "04 · 梯纹和横丝"
    yarn.data.materials[0] = material("Silk · Teal", (0.038, 0.102, 0.126), 0.43)
    obj["flexora_finger"].location.z = -0.02
    controls = obj.nedo_cloth
    controls.arch_pull_a, controls.arch_pull_b = grips(scene)
    controls.arch_panel = True
    for frame, grip in ((1, 1), (52, 1), (62, 0), (72, 0)):
        controls.arch_spread_engage = grip
        controls.keyframe_insert("arch_spread_engage", frame=frame)
    if bpy.ops.nedo_cloth.animate_run() != {"FINISHED"}:
        raise RuntimeError("Could not bake the two grips")
    attach_tools(scene, obj)
    notes()
    for frame, title in (
        (1, "起始破口"),
        (16, "轻拉"),
        (32, "左侧加力"),
        (44, "双棒撑开"),
        (52, "开始松手"),
        (62, "木棒退出"),
        (72, "卸力留痕"),
    ):
        scene.timeline_markers.new(title, frame=frame)
    scene.frame_set(1)
    # Blender's factory Shading workspace remembers the builder's Documents
    # folder. Clear the whole fixed-size directory field before shortening it.
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "FILE_BROWSER" and space.params:
                    space.params.directory = b"." * len(space.params.directory)
                    space.params.directory = b"//"
    for area in ctx.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.clip_start = 0.001
            view.region_3d.view_perspective = "CAMERA"
            view.region_3d.view_camera_zoom = 8
            view.overlay.show_overlays = False
            view.shading.type = "SOLID"
            view.shading.color_type = "MATERIAL"
            view.shading.show_cavity = True
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    nedo_cloth.unregister()


def verify(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    ctx, scene = bpy.context, bpy.context.scene
    assert not bpy.data.libraries and not bpy.utils.blend_paths(absolute=True)
    obj = scene.objects[CLOTH]
    actual = [obj[key] for key in CONTACTS]
    assert ctx.active_object == obj
    assert all(
        scene.objects["Beech." + side].parent == tip for side, tip in zip(SIDES, actual)
    )
    assert (scene.frame_start, scene.frame_end, scene.render.fps) == (1, 72, 24)
    samples, drops, loads = {}, [], []
    labels = np.empty(len(obj.data.vertices), np.int32)
    obj.data.attributes["flexora_contour"].data.foreach_get("value", labels)
    for f in range(1, 73):
        scene.frame_set(f)
        for tip in actual:
            pos = world_to_camera_view(
                scene, scene.camera, tip.matrix_world.translation
            )
            if f <= 62:
                assert 0.04 < pos.x < 0.96 and 0.05 < pos.y < 0.95
            if f == 72:
                assert pos.x < -0.1 or pos.x > 1.1
        drops.append([actual[0][f"broken_{i}"] for i in range(9)])
        loads.append([tip["force_N"] for tip in actual])
        if f in (1, 16, 32, 44, 52, 62, 72):
            mesh = obj.evaluated_get(ctx.evaluated_depsgraph_get()).data
            x = np.empty((len(mesh.vertices), 3), "f")
            mesh.vertices.foreach_get("co", x.ravel())
            assert np.isfinite(x).all()
            if f <= 52:
                # The wood follows the solved contact through the full pull.
                for tip in actual:
                    gap = x[labels == 1] - np.asarray(tip.matrix_world.translation)
                    assert np.min(np.linalg.norm(gap, axis=1)) < 0.0001
            samples[f] = x
            print("FRAME", f, "dropped", drops[-1], "N", np.round(loads[-1], 4))
    assert np.all(np.diff(drops, axis=0) >= 0)
    assert sum(drops[15]) == 0 and sum(drops[31]) < sum(drops[51])
    assert len(set(drops[-1][1:])) > 1
    assert np.all(np.max(loads, axis=0) > 0) and np.isfinite(loads).all()
    assert not np.any(loads[61:]) and drops[61] == drops[-1]
    assert np.max(np.abs(samples[44] - samples[1])) > 0.005
    assert np.max(np.abs(samples[72] - samples[1])) > 0.0001
    np.testing.assert_allclose(samples[62], samples[72], atol=1e-6)
    print("SPREAD_DEMO_PASS", bpy.app.version_string)


if __name__ == "__main__":
    if not bpy.app.background or "--" not in sys.argv:
        raise RuntimeError("Use background Blender with a destination after --")
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) != 1 and not (len(args) == 2 and args[0] == "--verify"):
        raise ValueError("Pass [--verify] <scene.blend> after --")
    output = Path(args[-1]).resolve()
    if len(args) == 1:
        if output.suffix.lower() != ".blend" or output.exists():
            raise ValueError("Provide a new .blend path")
        output.parent.mkdir(parents=True, exist_ok=True)
        make(output)
    verify(output)
