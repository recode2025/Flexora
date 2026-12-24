# SPDX-License-Identifier: GPL-3.0-or-later
"""Project a Flexora run onto the original animated stocking in Blender 5.2."""

import sys
from pathlib import Path
from math import sin, cos
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pinch import insert  # noqa: E402
from fit import ease  # noqa: E402

scene = bpy.context.scene
FIRST = 949
LAST = 996
ATTR = "FlexoraBind"


def world(ob):
    xyz = np.empty(len(ob.data.vertices) * 3, "f")
    ob.data.vertices.foreach_get("co", xyz)
    mat = np.array(ob.matrix_world)
    return (xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]).astype("f")


def evaluated(o):
    return o.evaluated_get(bpy.context.evaluated_depsgraph_get())


def bind(o):
    # Bind before the final Subdivision Surface. The original UV and both
    # point color attributes are never written, and the rig still drives the mesh.
    scene.frame_set(LAST)
    subsurf = o.modifiers[-1]
    assert subsurf.type == "SUBSURF" and subsurf.show_viewport
    before = world(evaluated(o))
    subsurf.show_viewport = False
    try:
        position = world(evaluated(o))
    finally:
        subsurf.show_viewport = True
    assert len(position) == len(o.data.vertices)
    o.data = o.data.copy()
    attribute = o.data.attributes.new(ATTR, "FLOAT_VECTOR", "POINT")
    attribute.data.foreach_set("vector", position.ravel())
    o.data.update()
    bpy.context.view_layer.update()
    ev = evaluated(o)
    rest = np.empty_like(before)
    ev.data.attributes[ATTR].data.foreach_get("vector", rest.ravel())
    print(
        "BIND",
        len(position),
        "max vertex motion",
        abs(world(ev) - before).max(),
        "max bind error",
        np.max(np.abs(rest - before)),
        flush=True,
    )
    assert np.allclose(before, world(ev), atol=1e-6)


def effect(o, atlas):
    original = o.material_slots[0].material
    assert original.name == "StockingWhite"
    mat = original.copy()
    mat.name = "StockingWhite · Flexora"
    o.material_slots[0].material = mat
    tree = mat.node_tree
    mix = tree.nodes["Mix Shader"]
    factor = mix.inputs[0]
    original_factor = factor.links[0].from_socket
    g = bpy.data.node_groups.new("Flexora · 贴合抽丝", "ShaderNodeTree")
    for name, default, maximum in [
        ("原织纹", 1, 1),
        ("撕裂", 1, 1),
        ("横丝", 1, 1),
        ("帧", 0, 47),
    ]:
        p = g.interface.new_socket(
            name=name, in_out="INPUT", socket_type="NodeSocketFloat"
        )
        p.min_value, p.max_value, p.default_value = 0, maximum, default
    g.interface.new_socket(name="混合", in_out="OUTPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket(name="透光", in_out="OUTPUT", socket_type="NodeSocketFloat")

    def node(kind, x, y):
        n = g.nodes.new(kind)
        n.location = (x * 220, y * 205)
        return n

    def wire(a, b):
        if isinstance(a, (int, float)):
            b.default_value = a
        else:
            g.links.new(a, b)

    def math(op, a, b, x, y, clamp=False):
        n = node("ShaderNodeMath", x, y)
        n.operation = op
        n.use_clamp = clamp
        wire(a, n.inputs[0])
        if b is not None:
            wire(b, n.inputs[1])
        return n.outputs[0]

    attr = node("ShaderNodeAttribute", 0, 2)
    attr.attribute_name = ATTR
    coords = node("ShaderNodeSeparateXYZ", 1, 2)
    wire(attr.outputs["Vector"], coords.inputs[0])
    x, y, z = coords.outputs
    cols = node("NodeGroupInput", 3, -2)
    frame = math("ROUND", cols.outputs["帧"], None, 4, -2)
    dx = math("SUBTRACT", 0.095, x, 2, 3)
    dy = math("SUBTRACT", y, 0.228, 2, 2)
    theta = math("ARCTAN2", dx, dy, 3, 3)
    u = math("MULTIPLY", theta, 0.4, 4, 3)
    u = math("ADD", u, 0.5, 5, 3, True)
    v = math("SUBTRACT", z, 0.16, 3, 1)
    v = math("DIVIDE", v, 0.13, 4, 1, True)
    # Sample inside the empty borders to avoid bleeding from adjacent frames.
    u = math("ADD", math("MULTIPLY", u, 0.998, 6, 3), 0.001, 7, 3)
    v = math("ADD", math("MULTIPLY", v, 0.998, 6, 1), 0.001, 7, 1)
    col = math("MODULO", frame, 8, 6, -1)
    row = math("DIVIDE", frame, 8, 5, -2)
    row = math("FLOOR", row, None, 6, -2)
    row = math("SUBTRACT", 5, row, 7, -2)
    u = math("DIVIDE", math("ADD", u, col, 8, 3), 8, 9, 3)
    v = math("DIVIDE", math("ADD", v, row, 8, 1), 6, 9, 1)
    vec = node("ShaderNodeCombineXYZ", 10, 2)
    wire(u, vec.inputs[0])
    wire(v, vec.inputs[1])
    mask = node("ShaderNodeTexImage", 11, 2)
    mask.image = bpy.data.images.load(str(atlas), check_existing=False)
    mask.image.colorspace_settings.name = "Non-Color"
    mask.image.pack()
    mask.image.name = "Flexora · Run 01–48"
    mask.extension = "CLIP"
    mask.interpolation = "Linear"
    wire(vec.outputs[0], mask.inputs[0])
    split = node("ShaderNodeSeparateColor", 13, 2)
    wire(mask.outputs["Color"], split.inputs[0])
    open_with_threads, edge, open_plain = split.outputs
    ins = node("NodeGroupInput", 13, 0)
    base, strength, thread = ins.outputs[:3]
    raw = math("SUBTRACT", open_plain, open_with_threads, 14, 3)
    raw = math("MULTIPLY", raw, thread, 15, 3)
    opening = math("SUBTRACT", open_plain, raw, 16, 3)
    rim = math("MULTIPLY", edge, thread, 14, 1)
    keep = math("SUBTRACT", 1, opening, 17, 0, True)
    rim = math("MULTIPLY", rim, 0.88, 15, 1)
    rim = math("MULTIPLY", rim, keep, 18, 0)
    shadow = math("MULTIPLY", edge, opening, 17, -2)
    shadow = math("MULTIPLY", shadow, thread, 18, -2)
    shadow = math("MULTIPLY", shadow, strength, 19, -2)
    shadow = math("MULTIPLY", shadow, 1.15, 20, -2)
    diff = math("SUBTRACT", 1, base, 14, 0, True)
    white = math("MULTIPLY", rim, diff, 16, 1)
    removed = math("MULTIPLY", opening, base, 17, 3)
    delta = math("SUBTRACT", white, removed, 18, 2)
    delta = math("MULTIPLY", delta, strength, 19, 2)
    result = math("ADD", base, delta, 20, 2)
    # Remove the second copy of the knit directly under the lifted panel.
    # Once the two meet, the fitted material carries both weave and run.
    lift = math("SUBTRACT", frame, 6, 13, -5)
    lift = math("DIVIDE", lift, 6, 14, -5, True)
    drop = math("SUBTRACT", 35, frame, 13, -6)
    drop = math("DIVIDE", drop, 4, 14, -6, True)
    airborne = math("MULTIPLY", lift, drop, 15, -5)
    across = math("ABSOLUTE", theta, None, 15, -7)
    along = math("SUBTRACT", z, 0.224, 15, -8)
    along = math("ABSOLUTE", along, None, 16, -8)
    along = math("MULTIPLY", along, 23, 17, -8)
    x2 = math("MULTIPLY", across, across, 16, -7)
    y2 = math("MULTIPLY", along, along, 17, -9)
    d2 = math("ADD", x2, y2, 17, -7)
    dist = math("SQRT", d2, None, 18, -7)
    fade = math("SUBTRACT", 0.9, dist, 19, -7)
    fade = math("MULTIPLY", fade, 2.5, 20, -7, True)
    coverage = math("MULTIPLY", fade, airborne, 21, -5)
    # Reveal the fitted fray as the thin layer opens between the fingers.
    expose = math("SUBTRACT", frame, 17, 19, -12)
    expose = math("DIVIDE", expose, 7, 20, -12, True)
    expose = math("MULTIPLY", expose, 0.85, 21, -12)
    density = math("SUBTRACT", 1, expose, 22, -12)
    coverage = math("MULTIPLY", coverage, density, 21, -6)
    coverage = math("SUBTRACT", 1, coverage, 22, -5)
    result = math("MULTIPLY", result, coverage, 23, 2)
    shade = math("MULTIPLY", shadow, coverage, 23, -2)
    # Under the thin lifted mesh and through the opening the foundation
    # receives less diffuse light than through intact white yarn.
    attenuation = math("MULTIPLY", opening, strength, 22, -10)
    attenuation = math(
        "MAXIMUM", attenuation, math("SUBTRACT", 1, coverage, 22, -9), 23, -9
    )
    attenuation = math("MULTIPLY", attenuation, 0.24, 24, -9)
    shade = math("ADD", shade, attenuation, 24, -2)
    shade = math("MINIMUM", shade, 0.75, 25, -5)
    light = math("SUBTRACT", 1, shade, 25, -2, True)
    out = node("NodeGroupOutput", 26, 2)
    wire(result, out.inputs[0])
    wire(light, out.inputs[1])
    run = tree.nodes.new("ShaderNodeGroup")
    run.node_tree = g
    run.width = 225
    run.name = "Flexora"
    run.label = "Flexora · 贴合抽丝"
    top = max(n.location.y for n in tree.nodes)
    run.location = Vector((mix.location.x - 360, top + 420))
    run.use_custom_color = True
    run.color = (0.12, 0.40, 0.36)
    tree.links.new(original_factor, run.inputs[0])
    tree.links.new(run.outputs[0], factor)
    skin = tree.nodes["Principled BSDF.001"].inputs["Base Color"]
    shadow_node = tree.nodes.new("ShaderNodeVectorMath")
    shadow_node.operation = "SCALE"
    shadow_node.label = "Flexora · 裂口内接触阴影"
    shadow_node.location = run.location + Vector((300, 0))
    tree.links.new(skin.links[0].from_socket, shadow_node.inputs[0])
    tree.links.new(run.outputs[1], shadow_node.inputs["Scale"])
    tree.links.new(shadow_node.outputs[0], skin)
    for node in tree.nodes:
        node.select = node == run
    tree.nodes.active = run
    for i in range(48):
        run.inputs["帧"].default_value = i
        run.inputs["帧"].keyframe_insert("default_value", frame=FIRST + i)
    return run


def camera():
    data = bpy.data.cameras.new("Flexora · Detail")
    shot = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(shot)
    scene.camera = shot
    data.lens = 85
    data.clip_start = 0.004
    for i in range(48):
        turn = ease(i, 13, 31)
        push = ease(i, 26, 47)
        lead = ease(i, 16, 27) * (1 - ease(i, 31, 42))
        target = Vector(
            (
                0.095 + 0.007 * lead + 0.006 * push,
                0.266 + 0.009 * (1 - turn),
                0.224 - 0.015 * push + 0.012 * (1 - push) * ease(i, 20, 28),
            )
        )
        radius = (
            0.421 - 0.097 * ease(i, 0, 12) + 0.11 * turn + 0.045 * lead - 0.025 * push
        )
        theta = 0.003 + 0.037 * turn + 0.095 * push
        direction = Vector((sin(theta), cos(theta), -0.382 + 0.442 * turn)).normalized()
        shot.location = target + float(radius) * direction
        shot.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        shot.rotation_euler.rotate_axis("Z", -0.06 - 0.276 * push)
        shot.keyframe_insert("location", frame=FIRST + i)
        shot.keyframe_insert("rotation_euler", frame=FIRST + i)
    return shot


def main():
    if not bpy.app.background:
        raise RuntimeError(
            "Use Blender in background mode with a copy of WhiteStocking_MIZI.blend"
        )
    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) < 3:
        raise ValueError("Expected -- TAKE MASK.png NEW_DIRECTORY [all|FRAME ...]")
    atlas = Path(args[1]).resolve()
    folder = Path(args[2]).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    o = bpy.data.objects["body_base"]
    insert(Path(args[0]).resolve(), FIRST)
    bind(o)
    run = effect(o, atlas)
    camera()
    scene.render.fps = 12
    scene.render.fps_base = 1
    scene.use_preview_range = True
    scene.frame_preview_start = FIRST
    scene.frame_preview_end = LAST
    scene.render.resolution_x = 1536
    scene.render.resolution_y = 816
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.use_border = False
    # The original scene's 512 EEVEE samples, color management and lights stay intact.
    scene.render.use_file_extension = True
    scene.frame_set(FIRST + 27)
    scene.render.filepath = "//frames/"
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.region_3d.view_perspective = "CAMERA"
            view.region_3d.view_camera_zoom = 0
            view.region_3d.view_camera_offset = (0, 0)
            view.overlay.show_overlays = False
            view.shading.type = "MATERIAL"
            view.shading.use_scene_world = True
            view.shading.use_scene_lights = True
    bpy.ops.wm.save_as_mainfile(
        filepath=str(folder / "WhiteStocking_MIZI-Flexora.blend"), compress=True
    )
    requested = args[3:] or ["28"]
    items = (
        ([f"{i:03d}" for i in range(1, 49)] + ["i48", "p48"])
        if requested == ["all"]
        else requested
    )
    for item in items:
        frame = int(item.lstrip("ip"))
        if not 1 <= frame <= 48:
            raise ValueError(
                "Use frame numbers 1–48, i48 for intact, p48 without threads."
            )
        scene.frame_set(FIRST + frame - 1)
        run.inputs["撕裂"].default_value = float(not item.startswith("i"))
        run.inputs["横丝"].default_value = float(not item.startswith("p"))
        prefix = item[0] if item.startswith(("i", "p")) else ""
        scene.render.filepath = str(folder / (f"{prefix}{frame:03d}.png"))
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
