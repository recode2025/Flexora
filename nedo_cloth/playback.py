"""Build self-contained Blender playback objects without frame handlers."""
from contextlib import ExitStack
import json
import os

import bpy
import numpy as np

from .runtime.cache import HEADER, pc2_header


def _socket(group, direction):
    if hasattr(group, "interface"):
        group.interface.new_socket(name="Geometry", in_out=direction, socket_type="NodeSocketGeometry")
    else:  # Blender 3.6
        sockets = group.inputs if direction == "INPUT" else group.outputs
        sockets.new("NodeSocketGeometry", "Geometry")


def _enabled(sockets, name):
    return next(s for s in sockets if s.name == name and s.enabled)


def _thread_nodes(obj, material, radius, ladder, stitch=False):
    """Only render tubes after the simulation modifier. Their profile costs no solver DOFs."""
    ng = bpy.data.node_groups.new("NeDO · 纱线", "GeometryNodeTree")
    modifier = obj.modifiers.new("NeDO · 纱线", "NODES")
    modifier.node_group = ng
    _socket(ng, "INPUT")
    _socket(ng, "OUTPUT")
    links = ng.links

    def node(kind, x, y):
        item = ng.nodes.new(kind)
        item.location = x, y
        return item

    gin = node("NodeGroupInput", -200, 200)
    gout = node("NodeGroupOutput", 940, 200)
    curves = node("GeometryNodeMeshToCurve", 0, 200)
    links.new(gin.outputs["Geometry"], curves.inputs["Mesh"])
    if ladder:
        # Both the start and end frame live on the original edge domain.
        # The cache can be scrubbed backwards and works with the add-on disabled.
        scene = node("GeometryNodeInputSceneTime", -830, -190)
        both = node("FunctionNodeBooleanMath", -230, -100)
        both.operation = "AND"
        for i, (name, op) in enumerate((("nedo_birth", "GREATER_EQUAL"), ("nedo_break", "LESS_THAN"))):
            named = node("GeometryNodeInputNamedAttribute", -830, -390 - 200*i)
            named.data_type = "INT"
            named.inputs["Name"].default_value = name
            test = node("FunctionNodeCompare", -540, -200 - 240*i)
            test.data_type = "FLOAT"
            test.operation = op
            links.new(scene.outputs["Frame"], _enabled(test.inputs, "A"))
            links.new(_enabled(named.outputs, "Attribute"), _enabled(test.inputs, "B"))
            links.new(test.outputs["Result"], both.inputs[i])
        links.new(both.outputs[0], curves.inputs["Selection"])

    profile = node("GeometryNodeCurvePrimitiveCircle", 0, -100)
    profile.mode = "RADIUS"
    profile.inputs["Resolution"].default_value = 5 if ladder else 7
    profile.inputs["Radius"].default_value = radius
    sweep = node("GeometryNodeCurveToMesh", 235, 200)
    sweep.inputs["Fill Caps"].default_value = True
    curve = curves.outputs["Curve"]
    if stitch:
        # Interpolate the loop path for close-ups, retaining the simulated
        # knots and all open ends. The PC2 stays at solver resolution.
        rounded = node("GeometryNodeCurveSplineType", 185, 510)
        rounded.spline_type = "CATMULL_ROM"
        links.new(curve, rounded.inputs["Curve"])
        resolution = node("GeometryNodeSetSplineResolution", 405, 510)
        resolution.inputs["Resolution"].default_value = 3
        links.new(rounded.outputs["Curve"], resolution.inputs["Geometry"])
        curve = resolution.outputs["Geometry"]
    links.new(curve, sweep.inputs["Curve"])
    links.new(profile.outputs["Curve"], sweep.inputs["Profile Curve"])
    smooth = node("GeometryNodeSetShadeSmooth", 460, 200)
    links.new(sweep.outputs["Mesh"], smooth.inputs["Geometry"])
    shaded = node("GeometryNodeSetMaterial", 690, 200)
    links.new(smooth.outputs["Geometry"], shaded.inputs["Geometry"])
    if material:
        shaded.inputs["Material"].default_value = material
    links.new(shaded.outputs["Geometry"], gout.inputs["Geometry"])


def _cache(obj, path, cfg):
    count = len(obj.data.vertices)
    with path.open("rb") as handle:
        if (handle.read(HEADER.size) != pc2_header(count, cfg.frames)
                or path.stat().st_size != HEADER.size + count * 12 * cfg.frames):
            raise ValueError(f"缓存尺寸与网格不符 {path.name}")
    mod = obj.modifiers.new("NeDO · PC2", "MESH_CACHE")
    mod.cache_format = "PC2"
    name = str(path.resolve())
    if bpy.data.filepath and os.path.splitdrive(name)[0].lower() == os.path.splitdrive(bpy.data.filepath)[0].lower():
        name = bpy.path.relpath(name)
    mod.filepath = name
    mod.play_mode = "SCENE"
    mod.time_mode = "FRAME"
    mod.frame_start = cfg.start
    mod.frame_scale = 1.0
    mod.interpolation = "LINEAR"


def _make_mesh(name, vertices, edges, faces, rollback):
    me = bpy.data.meshes.new(name)
    rollback.callback(bpy.data.meshes.remove, me)
    me.from_pydata(vertices.tolist(), edges.tolist(), faces.tolist())
    me.update()
    obj = bpy.data.objects.new(name, me)
    rollback.callback(bpy.data.objects.remove, obj, do_unlink=True)
    return obj


def _weld_before_split(obj, data, cfg):
    # Until a split is visible the coincident copies should share normals.
    # Only split vertices participate, so ordinary nearby garment layers are untouched.
    if cfg.yarn:
        n = len(data["original"])
        ids = np.arange(n, len(data["vertices"]), dtype=np.int32)
    else:
        source = data["original"]
        ids = np.flatnonzero(np.bincount(source)[source] > 1)
    if len(ids):
        group = obj.vertex_groups.new(name="NeDO · 裂缝")
        group.add(ids.tolist(), 1.0, "REPLACE")
        mod = obj.modifiers.new("NeDO · 未开裂处合并", "WELD")
        mod.vertex_group = group.name
        mod.merge_threshold = 1.0e-7 / cfg.unit


def _thread_lifetimes(mesh, data):
    # from_pydata can reorder or reverse edges. Map by their endpoint pair.
    pairs = data["rung_edges"]
    edges = np.empty((len(mesh.edges), 2), np.int32)
    mesh.edges.foreach_get("vertices", edges.ravel())

    def keys(rows):
        a, b = np.sort(rows, axis=1).T
        return a.astype(np.int64) * len(mesh.vertices) + b
    original = keys(pairs)
    order = original.argsort()
    indices = order[np.searchsorted(original[order], keys(edges))]
    if len(edges) != len(pairs) or not np.array_equal(original[indices], keys(edges)):
        raise ValueError("横丝边索引不一致")
    for name, field in (("nedo_birth", "born"), ("nedo_break", "died")):
        attr = mesh.attributes.new(name, "INT", "EDGE")
        attr.data.foreach_set("value", np.ascontiguousarray(data[field][indices], np.int32))


def reveal_source(context, result):
    source = result.get("nedo_source")
    if not source or source.name not in context.view_layer.objects:
        raise ValueError("源网格不在当前视图层")
    for obj in [result, *[c for c in result.children if c.get("nedo_rungs")]]:
        obj.hide_set(True)
        obj.hide_render = True
    source.hide_set(bool(result.get("nedo_previous_hidden", False)))
    source.hide_render = bool(result.get("nedo_previous_render", False))
    if getattr(source, "is_editable", not source.library):
        source.nedo_cloth.last_take = result.name
    source.select_set(True)
    context.view_layer.objects.active = source


def reveal_result(context, source):
    result = context.view_layer.objects.get(source.nedo_cloth.last_take)
    if result is None or result.get("nedo_source") != source:
        # A user can rename either side or delete an old take.
        result = next((o for o in context.view_layer.objects if o.get("nedo_source") == source), None)
    if result is None:
        raise ValueError("该视图层中找不到上次烘焙的结果")
    for item in [result, *[c for c in result.children if c.get("nedo_rungs")]]:
        item.hide_set(False)
        item.hide_render = False
    source.hide_set(True)
    source.hide_render = True
    result.select_set(True)
    context.view_layer.objects.active = result


def publish(context, capture, hide_source):
    """Build the complete result first. Only then change source visibility."""
    folder = capture.folder
    source = capture.obj
    cfg = capture.settings
    if context.scene != capture.scene or source.name not in context.view_layer.objects:
        raise ValueError("场景已切换或源网格已移除，保留磁盘缓存")
    report = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    with np.load(folder / "topology.npz", allow_pickle=False) as data, ExitStack() as rollback:
        obj = _make_mesh(source.name + " · NeDO", data["vertices"], data["edges"], data["faces"], rollback)
        capture.appearance.apply(obj.data, data["source_tri"], data["bary"], cfg.yarn)
        _cache(obj, folder / "cloth.pc2", cfg)
        _weld_before_split(obj, data, cfg)
        material = next((m for m in capture.appearance.materials if m), None)
        if cfg.yarn:
            _thread_nodes(obj, material, cfg.radius / cfg.unit, False, cfg.stitch)
        children = []
        if "rung_vertices" in data:
            child = _make_mesh("NeDO · 抽丝", data["rung_vertices"], data["rung_edges"],
                               np.empty((0, 3), np.int32), rollback)
            _thread_lifetimes(child.data, data)
            _cache(child, folder / "rungs.pc2", cfg)
            _thread_nodes(child, material, cfg.radius / cfg.unit, True)
            child["nedo_rungs"] = True
            child.parent = obj
            children.append(child)
        obj["nedo_source"] = source
        obj["nedo_previous_hidden"] = source.hide_get()
        obj["nedo_previous_render"] = source.hide_render
        obj["nedo_cuts"] = report["cuts"]
        obj["nedo_mean_ms"] = report["mean_ms"]
        obj["nedo_frames"] = [cfg.start, cfg.start + cfg.frames - 1]
        obj["nedo_fabric"] = cfg.fabric
        if report.get("stitches"):
            obj["nedo_loops"] = report["stitches"]["loops"]
            obj["nedo_released"] = report["stitches"]["released"]
        if report.get("fingers"):
            obj["nedo_contacts"] = len(report["fingers"]["contact_ids"])
            obj["nedo_digits"] = report["fingers"]["digits"]
        for out in [obj, *children]:
            capture.scene.collection.objects.link(out)
            out.data.update()
        context.view_layer.update()
        if hide_source:
            rollback.callback(source.hide_set, source.hide_get())
            rollback.callback(setattr, source, "hide_render", source.hide_render)
            source.hide_set(True)
            source.hide_render = True
        for selected in list(context.selected_objects):
            selected.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        rollback.pop_all()
    return obj, report
