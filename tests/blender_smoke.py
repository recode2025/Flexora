"""Run inside an isolated Blender profile. See scripts/blender_matrix.py."""
import argparse
import importlib
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

import addon_utils
import bpy
import numpy as np


def runtime_controls(module, context, folder):
    """Exercise the packaged preferences without a network, a real interpreter or user settings."""
    ui = importlib.import_module(module + ".runtime_ui")
    prefs = context.preferences.addons[module].preferences
    view = context.preferences.view
    previous_language, previous_translation = view.language, view.use_translate_interface
    buttons, props, labels = [], [], []

    def operator(op, **kw):
        buttons.append(op)
        return SimpleNamespace()

    layout = SimpleNamespace(column=lambda: layout, box=lambda: layout, row=lambda **kw: layout,
                             prop=lambda data, key, **kw: props.append(key),
                             label=lambda text, **kw: labels.append(text), operator=operator)

    def draw(panel=False):
        buttons.clear()
        props.clear()
        labels.clear()
        if panel:
            ui.draw_launcher(layout, context)
        else:
            ui.draw_preferences(SimpleNamespace(layout=layout, managed_only=prefs.managed_only,
                                                runtime_advanced=prefs.runtime_advanced,
                                                installer_python=prefs.installer_python,
                                                python_path=prefs.python_path), context)
        return set(buttons)

    install = "nedo_cloth.runtime_install"
    remove = "nedo_cloth.runtime_uninstall"
    with patch.dict(os.environ, LOCALAPPDATA=str(folder), NEDO_PYTHON=""), \
            patch.object(ui.manager, "platform_supported", return_value=True) as supported, \
            patch.object(ui.manager, "supports_auto_install", return_value=True), \
            patch.object(ui.subprocess, "Popen") as launch:
        try:
            view.language, view.use_translate_interface = "en_US", True
            assert draw() == {install}
            assert "installer_python" not in props and "python_path" not in props
            prefs.runtime_advanced = True
            assert draw() == {install} and {"installer_python", "python_path"} <= set(props)
            prefs.runtime_advanced = False
            assert install in draw(panel=True) and "Downloads Python and PyTorch" in labels
            assert bpy.ops.nedo_cloth.runtime_install.poll() == getattr(bpy.app, "online_access", True)
            supported.return_value = False
            assert not bpy.ops.nedo_cloth.runtime_install.poll() and install not in draw(panel=True)
            supported.return_value = True
            with patch.object(ui, "_online_access", return_value=False):
                assert install in draw() and "Preferences → System" in labels
                assert not bpy.ops.nedo_cloth.runtime_install.poll()
            launch.assert_not_called()
            with patch.object(ui, "_online_access", return_value=True):
                assert bpy.ops.nedo_cloth.runtime_install() == {"FINISHED"}
                launch.assert_called_once()
                assert launch.call_args.args[0][-3:] == ["install", "", bpy.app.binary_path]
                assert not bpy.ops.nedo_cloth.runtime_install.poll() and install not in draw(panel=True)
                bpy.app.timers.unregister(ui._poll)
                launch.return_value.poll.return_value = None
                log = ui.status.log
                log.write_text("正在下载专用 Python\nFLEXORA_DOWNLOAD 5 20\n", encoding="utf8")
                assert ui._poll() and ui.status.progress == .25
                assert install not in draw() and any("25%" in label for label in labels)
                assert "Downloading private Python" in labels
                view.language = "zh_CN" if bpy.app.version < (4, 0, 0) else "zh_HANS"
                assert install not in draw(panel=True) and "正在下载专用 Python" in labels
                assert bpy.app.translations.pgettext_iface("Install Runtime", "Operator") == "一键安装计算环境"
                view.language = "en_US"
                log.write_text("FLEXORA_DOWNLOAD 20 20\n正在安装 PyTorch CUDA 13\n", encoding="utf8")
                assert ui._poll() and ui.status.progress is None
                # A long package download can push its stage marker out of the 16 KiB tail.
                log.write_text("Progress 1 of 100\n" * 1200 + "Progress 60 of 100\n", encoding="utf8")
                assert ui._poll() and ui.status.progress == .6
                assert install not in draw(panel=True) and "Installing PyTorch for CUDA 13" in labels
                log.write_text("Progress 60 of 100\nProgress 100 of 100\n", encoding="utf8")
                assert ui._poll() and ui.status.progress is None
                log.write_text("专用 Python 下载失败，请检查网络后重试\n", encoding="utf8")
                launch.return_value.poll.return_value = 1
                assert ui._poll() is None and not ui.status.ready
                assert ui.status.error == "Python download failed. Check your connection and retry"
                assert {install, "wm.path_open"} <= draw(panel=True)
                assert bpy.ops.nedo_cloth.runtime_install.poll()
            ui.unregister()
            external = folder / "external" / ui.manager.EXE
            external.parent.mkdir(parents=True)
            external.touch()
            prefs.python_path = str(external)
            assert not draw() and bpy.app.timers.is_registered(ui._auto_check)
            bpy.app.timers.unregister(ui._auto_check)
            ui.status.checked, ui.status.ready = external, True
            assert draw() == {"nedo_cloth.runtime_check", remove}
            assert install not in draw(panel=True) and "Runtime ready" in labels
            assert not bpy.ops.nedo_cloth.runtime_install.poll()
            with patch.object(ui.operators, "active_job", object()):
                assert not draw()
                assert not bpy.ops.nedo_cloth.runtime_uninstall.poll()
                assert not bpy.ops.nedo_cloth.runtime_check.poll()
            with patch.object(ui.status, "process", object()), patch.object(ui.status, "action", "probe"):
                assert not draw() and not bpy.ops.nedo_cloth.bake.poll()
            ui.status.ready = False
            assert install in draw() and not bpy.ops.nedo_cloth.bake.poll()
            op = SimpleNamespace(exe=external, remove=False)
            assert ui.NEDO_OT_runtime_uninstall.execute(op, context) == {"FINISHED"}
            assert draw() == {install} and external.exists() and not prefs.python_path
        finally:
            view.language, view.use_translate_interface = previous_language, previous_translation
            prefs.python_path = ""
            prefs.managed_only = False
            prefs.runtime_advanced = False
            ui.unregister()


def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--precision", action="store_true")
    parser.add_argument("--joint", action="store_true")
    parser.add_argument("--demo", type=Path, action="append", default=[])
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.gpu = args.gpu or args.precision or args.joint
    return args


def coords(mesh):
    x = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    if x.size:
        mesh.vertices.foreach_get("co", x)
    return x.reshape(-1, 3)


def playback(obj, first, last, wire):
    mod = obj.modifiers[0]
    assert mod.type == "MESH_CACHE"
    path = Path(bpy.path.abspath(mod.filepath))
    x = np.fromfile(path, dtype="<f4", offset=32).reshape(last - first + 1, -1, 3)
    assert np.isfinite(x).all() and np.max(np.abs(x)) < 15, "Diverged"
    assert np.max(np.abs(x[-1] - x[0])) > 1e-4
    for m in list(obj.modifiers)[1:]:
        m.show_viewport = False
    try:
        for i in (last, first + 1, (first + last) // 2, first):
            bpy.context.scene.frame_set(i)
            evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            np.testing.assert_allclose(coords(evaluated.data), x[i-first], atol=2e-6,
                                       err_msg=f"PC2 mismatch at frame {i}")
    finally:
        for m in list(obj.modifiers)[1:]:
            m.show_viewport = True
    bpy.context.scene.frame_set(first)
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    if wire:
        assert len(mesh.polygons) > 0 and len(mesh.vertices) > len(obj.data.vertices)
    else:
        assert len(mesh.polygons) == len(obj.data.polygons)
        assert len(mesh.vertices) < len(obj.data.vertices), "Pre-tear seam is open"
    assert all(m is None or not m.is_evaluated for m in obj.data.materials)
    return path


def cpu_fixture(module, source, context, folder):
    """Run the packaged I/O and fracture paths without requiring a GPU in CI."""
    capture = importlib.import_module(module + ".capture")
    fracture = importlib.import_module(module + ".runtime.fracture")
    cache = importlib.import_module(module + ".runtime.cache")
    bridge = importlib.import_module(module + ".playback")
    model = importlib.import_module(module + ".runtime.mesh")
    props = importlib.import_module(module + ".properties")
    cfg = props.read_settings(context.scene, source)
    folder.mkdir()
    cap = capture.Capture(context.scene, source, cfg, folder)
    while not cap.advance(context):
        pass
    mesh = model.Mesh.load(folder, cfg)
    top = (fracture.Net if cfg.net else fracture.Surface)(mesh, cfg)
    spool = cache.FrameSpool(folder)
    try:
        for i in range(cfg.frames):
            pos = top.rest.copy()
            pos[:, 0] *= 1 + i / cfg.frames
            if i == cfg.frames // 2:
                top.advance(pos, 1 / cfg.fps, 16, cfg.start + i)
                pos = fracture.interpolate_new(pos, top.births)
            if i > cfg.frames // 2:
                pos[len(mesh.rest):, 2] += .003
            spool.append(pos)
        spool.publish(top, cfg.unit)
    finally:
        spool.close()
    report = {"frames": cfg.frames, "cuts": int(top.broken.sum()), "mean_ms": 0}
    (folder / "result.json").write_text(json.dumps(report))
    return bridge.publish(context, cap, True)[0]


def reject_topology_changes(module, context, folder):
    capture = importlib.import_module(module + ".capture")
    props = importlib.import_module(module + ".properties")
    assert bpy.ops.nedo_cloth.example(fabric="WOVEN") == {"FINISHED"}
    source = context.active_object
    mod = source.modifiers.new("Topology test", "SUBSURF")
    cfg = props.read_settings(context.scene, source)
    mod.show_viewport = False
    mod.keyframe_insert(data_path="show_viewport", frame=cfg.start)
    mod.show_viewport = True
    mod.keyframe_insert(data_path="show_viewport", frame=cfg.start + 1)
    folder.mkdir()
    context.scene.frame_set(cfg.start + 4, subframe=.5)
    cap = capture.Capture(context.scene, source, cfg, folder)
    try:
        assert not cap.advance(context)
        try:
            cap.advance(context)
        except ValueError as exc:
            assert "拓扑" in str(exc) or "topology" in str(exc).lower(), exc
        else:
            raise AssertionError("Animated topology change was not rejected")
    finally:
        cap.close()
    assert context.scene.frame_current == cfg.start + 4 and context.scene.frame_subframe == .5
    bpy.data.objects.remove(source, do_unlink=True)


def diamond_input(module, context, folder):
    capture = importlib.import_module(module + ".capture")
    model = importlib.import_module(module + ".runtime.mesh")
    props = importlib.import_module(module + ".properties")
    scene = context.scene
    scene.unit_settings.scale_length = .01
    assert bpy.ops.nedo_cloth.example(fabric="WOVEN", columns=10, rows=12) == {"FINISHED"}
    source = context.active_object
    source.nedo_cloth.fabric = "FISHNET"
    source.nedo_cloth.net_source = "DIAMOND"
    cfg = props.read_settings(scene, source)
    folder.mkdir()
    cap = capture.Capture(scene, source, cfg, folder)
    while not cap.advance(context):
        pass
    mesh = model.Mesh.load(folder, cfg)
    assert len(mesh.rest) == 10*13 + 11*12 and len(mesh.edges) == 10*12*4
    assert mesh.pin.sum() == 24 and mesh.weak.max() > .25
    np.testing.assert_allclose(mesh.pins[0], mesh.rest[mesh.pin], atol=1e-6)
    assert np.isclose(np.abs(mesh.rest[:, 0]).max(), .15, atol=1e-6)
    assert np.abs(mesh.pins[-1, :, 0]).max() > .17
    scene.unit_settings.scale_length = 1.
    bpy.data.objects.remove(source, do_unlink=True)


def armature_input(module, context, folder):
    """Independent, rigged pin driver and animated body must use evaluated data."""
    capture = importlib.import_module(module + ".capture")
    model = importlib.import_module(module + ".runtime.mesh")
    props = importlib.import_module(module + ".properties")
    scene = context.scene
    scene.frame_set(scene.frame_start)
    bpy.ops.object.armature_add(location=(0, 0, 0), enter_editmode=False)
    rig = context.active_object
    pose = rig.pose.bones[0]
    for i, travel in ((0, 0.), (3, .02)):
        pose.location.x = travel
        pose.keyframe_insert(data_path="location", frame=scene.frame_start + i)
    data = bpy.data.meshes.new("Sleeve patch")
    data.from_pydata([(-.1, 0., 0.), (.1, 0., 0.), (.1, 0., .2), (-.1, 0., .2)], [],
                     [(0, 1, 2, 3)])
    data.update()
    source = bpy.data.objects.new("Garment", data)
    scene.collection.objects.link(source)
    pins = source.vertex_groups.new(name="Cuff")
    pins.add([2, 3], .5, "REPLACE")
    pins.add([0, 1], .49, "REPLACE")
    driver = bpy.data.objects.new("Rigged driver", data.copy())
    scene.collection.objects.link(driver)
    driver.vertex_groups.new(name=pose.name).add([0, 1, 2, 3], 1., "REPLACE")
    driver.modifiers.new("Pose", "ARMATURE").object = rig
    body = driver.copy()
    scene.collection.objects.link(body)
    body.location.y = .05
    source.nedo_cloth.pin_group = pins.name
    source.nedo_cloth.pin_driver = driver
    source.nedo_cloth.collider = body
    scene.nedo_bake.scene_range = False
    scene.nedo_bake.start = scene.frame_start
    scene.nedo_bake.end = scene.frame_start + 3
    cfg = props.read_settings(scene, source)
    folder.mkdir()
    cap = capture.Capture(scene, source, cfg, folder)
    while not cap.advance(context):
        pass
    mesh = model.Mesh.load(folder, cfg)
    assert mesh.pins.shape == (4, 2, 3) and mesh.body.shape == (4, 4, 3)
    np.testing.assert_allclose(mesh.pins[0], mesh.rest[[2, 3]], atol=1e-6)
    np.testing.assert_allclose(mesh.pins[-1], mesh.pins[0] + [.02, 0, 0], atol=1e-6)
    np.testing.assert_allclose(mesh.body[-1], mesh.rest + [.02, 0, -.05], atol=1e-6)
    for item in (source, body, driver, rig):
        bpy.data.objects.remove(item, do_unlink=True)


def precision_report(report, stitch):
    fingers = report["fingers"]
    assert fingers["capsules"] >= 10 and fingers["digits"] == 10, fingers
    assert fingers["contact_ids"] and set(fingers["contact_ids"]) <= set(range(10)), fingers
    extra = {"fingers": fingers}
    if stitch:
        knit = report["stitches"]
        assert knit["segments"] > knit["loops"] > 0, knit
        assert knit["interlocks"] > 0 and 0 < knit["released"] <= knit["interlocks"], knit
        extra["stitches"] = knit
    return extra


def verify_demo(filename):
    assert bpy.ops.wm.open_mainfile(filepath=str(filename)) == {"FINISHED"}
    assert not hasattr(bpy.types.Object, "nedo_cloth")
    results = [obj for obj in bpy.data.objects if obj.get("nedo_source")]
    assert len(results) == (3 if filename.stem == "NeDO_Study" else 2)
    precision = filename.stem in ("NeDO_Stitches", "Flexora_Fibers", "Flexora_Spatial", "Flexora_Layers")
    if precision:
        assert {obj["nedo_fabric"] for obj in results} == {"STOCKING", "FISHNET"}
    for obj in results:
        assert obj["nedo_cuts"] > 0
        assert obj.modifiers[0].filepath.startswith("//")
        assert Path(bpy.path.abspath(obj.modifiers[0].filepath)).is_file()
        path = playback(obj, 1, 48, precision or obj["nedo_fabric"] == "FISHNET")
        if precision:
            assert not len(obj.data.polygons) and not any(child.get("nedo_rungs") for child in obj.children)
            report = json.loads((path.parent / "result.json").read_text(encoding="utf-8"))
            precision_report(report, obj["nedo_fabric"] == "STOCKING")
            if filename.stem == "Flexora_Layers":
                stats = report["fiber_collision"]
                assert stats["objects"] == 2 and stats["cross_object_contacts"] > 0
                assert len({item["nedo_group"] for item in results}) == 1
                assert stats["broken_plies"] == obj["nedo_plies_broken"] > 0
            if filename.stem in {"Flexora_Spatial", "Flexora_Layers"}:
                assert report["fiber_collision"]["particles"] == len(obj.data.vertices)
                assert obj["nedo_fiber_particles"] == len(obj.data.vertices)
            if filename.stem in {"Flexora_Fibers", "Flexora_Spatial", "Flexora_Layers"}:
                assert path.name == "fibers.pc2" and (path.parent / "cloth.pc2").is_file()
                assert report["fibers"]["geometry"] and report["fibers"]["count"] == 4
                assert report["fingers"]["swept_edges"] and report["fibers"]["max_slip_mm"] > 0.
        elif obj["nedo_fabric"] == "STOCKING":
            child = next(o for o in obj.children if o.get("nedo_rungs"))
            assert Path(bpy.path.abspath(child.modifiers[0].filepath)).is_file()
            bpy.context.scene.frame_set(31)
            geo = child.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            assert len(geo.polygons) > 0 and np.isfinite(coords(geo)).all()
    return filename.name


def main():
    args = cli()
    context = bpy.context
    scene = context.scene
    if bpy.app.version < (4, 2, 0):
        assert bpy.ops.preferences.addon_install(filepath=str(args.package)) == {"FINISHED"}
        module = "nedo_cloth"
    else:
        module = "bl_ext.user_default.nedo_cloth"
    assert bpy.ops.preferences.addon_enable(module=module) == {"FINISHED"}
    addon = importlib.import_module(module)
    assert Path(addon.__file__).resolve().is_relative_to(args.work.resolve()), addon.__file__
    assert "torch" not in sys.modules and "warp" not in sys.modules
    assert hasattr(bpy.types.Object, "nedo_cloth")
    runtime_controls(module, context, args.work / "runtime-test")
    scene.frame_start = 7
    scene.frame_end = 64
    scene.render.fps = 24
    scene.render.fps_base = 1
    scene.nedo_bake.cache_directory = str(args.work / "caches")
    scene.nedo_bake.quality = "BALANCED"
    # Force project-relative cache paths and test reopening without the add-on.
    project = args.work / "roundtrip.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    reject_topology_changes(module, context, args.work / "invalid")
    diamond_input(module, context, args.work / "diamond")
    armature_input(module, context, args.work / "armature")
    cases, results = [], []
    # Keep five historical cases unchanged. Exercise the two new contact
    # presets with real solver output, never the synthetic CPU fixture.
    plans = [] if args.precision else [
        ("STOCKING", "stretch"), ("FISHNET", "stretch"), ("WOVEN", "stretch"),
        ("STOCKING", "grip"), ("FISHNET", "grip")]
    if args.gpu:
        plans.extend((("STOCKING", "contact"), ("FISHNET", "contact")))
    hand_locale = None
    for i, (kind, motion) in enumerate(plans):
        handheld, fingers = motion != "stretch", motion == "contact"
        stitch = fingers and kind == "STOCKING"
        wire = stitch or kind == "FISHNET"
        if handheld and hand_locale is None:
            # Localized node names must not break the procedural gloves.
            view = context.preferences.view
            for language in ("zh_HANS", "zh_CN"):
                try:
                    view.language = language
                    break
                except TypeError:
                    continue
            view.use_translate_new_dataname = True
            hand_locale = view.language
        if stitch:
            status = bpy.ops.nedo_cloth.stitch_example(columns=36, rows=48, gloves=True, fingers=True,
                                                       microfibers=True, fiber_collision=True)
        elif handheld:
            status = bpy.ops.nedo_cloth.hand_example(fabric=kind, fingers=fingers, microfibers=fingers,
                                                      fiber_collision=fingers)
        else:
            status = bpy.ops.nedo_cloth.example(fabric=kind)
        assert status == {"FINISHED"}
        source = context.active_object
        obj = source.nedo_cloth
        assert obj.stitch == stitch and obj.finger_collision == fingers
        assert obj.microfibers == fingers and obj.fiber_collision == fingers
        obj.fiber_geometry = fingers and kind == "FISHNET"
        if handheld:
            assert obj.grip and obj.grip_left and obj.grip_right and source.data.shape_keys is None
            for ctrl in (obj.grip_left, obj.grip_right):
                assert len(ctrl.children) == 1 and ctrl.children[0].data.shape_keys
        if not wire:
            color = source.data.color_attributes.new("Swatch", "FLOAT_COLOR", "POINT")
            color.data.foreach_set("color", np.full(len(color.data) * 4, .7, np.float32))
            source.data.uv_layers.new(name="SecondUV")
            source.data.uv_layers[0].active = True
        before = coords(source.data)
        original_material = source.data.materials[0]
        start, end = scene.nedo_bake.start, scene.nedo_bake.end
        scene.frame_set(start + 4, subframe=.25)
        start_time = time.monotonic()
        if args.gpu:
            assert bpy.ops.nedo_cloth.bake() == {"FINISHED"}
            result = context.active_object
        else:
            result = cpu_fixture(module, source, context, args.work / (kind + str(i)))
        elapsed = time.monotonic() - start_time
        assert scene.frame_current == start + 4 and abs(scene.frame_subframe - .25) < 1e-6
        assert source.hide_get() and source.hide_render and result != source
        assert result.get("nedo_source") == source and result["nedo_cuts"] > 0
        assert result.data.materials[0] == original_material
        np.testing.assert_array_equal(coords(source.data), before)
        if not wire:
            assert len(result.data.polygons) == len(source.data.polygons) * 2
            assert len(result.data.uv_layers) == 2 and result.data.uv_layers.active.name == "UVMap"
            assert len(result.data.color_attributes["Swatch"].data) == len(result.data.loops)
            assert np.isclose(result.data.color_attributes["Swatch"].data[0].color[0], .7, atol=.004)
        if wire:
            assert not len(result.data.polygons) and not any(c.get("nedo_rungs") for c in result.children)
        elif kind == "STOCKING":
            assert len(result.children) == 1
            child = result.children[0]
            birth = min(v.value for v in child.data.attributes["nedo_birth"].data)
            scene.frame_set(start)
            assert not len(child.evaluated_get(context.evaluated_depsgraph_get()).data.polygons)
            scene.frame_set(birth)
            # Rungs can be coincident on the exact birth frame. Verify lifetime data too.
            assert all(a.value <= b.value for a, b in zip(child.data.attributes["nedo_birth"].data,
                                                           child.data.attributes["nedo_break"].data))
        assert result.modifiers[0].filepath.startswith("//")
        path = playback(result, start, end, wire)
        details = {}
        if args.gpu:
            report = json.loads((path.parent / "result.json").read_text(encoding="utf-8"))
            assert report["engine"] == "zhojyu/nedo" and report["cuts"] == result["nedo_cuts"]
            assert not (path.parent / "body.npy").exists()
            assert not (path.parent / "fingers.npy").exists()
            if fingers:
                details = precision_report(report, stitch)
                assert report["fingers"]["swept_edges"]
                fs = report["fibers"]
                assert fs["count"] == 4 and fs["sliding_segments"] > 0
                assert fs["max_slip_mm"] > 0 and fs["friction_work_j"] > 0
                assert fs["geometry"] == obj.fiber_geometry
                assert result["nedo_fiber_count"] == 4 and result["nedo_slip_mm"] > 0
                assert (path.name == "fibers.pc2") == obj.fiber_geometry
                assert (path.parent / "cloth.pc2").is_file()
                assert (path.parent / "fibers.pc2").is_file() == obj.fiber_geometry
                details["fibers"] = fs
                spatial = report["fiber_collision"]
                assert spatial["particles"] == result["nedo_fiber_particles"]
                assert spatial["cross_segment"] and spatial["same_segment"] and spatial["swept"]
                assert spatial["finger_contacts"] and spatial["pairs_tested"] >= spatial["contacts"]
                assert spatial["independent_breaks"]
                assert spatial["broken_plies"] == result["nedo_plies_broken"] >= 4*report["cuts"]
                details["fiber_collision"] = spatial
            else:
                assert report["fibers"] is None and report["fiber_collision"] is None
            if handheld:
                assert not (path.parent / "hands.npy").exists()
                assert report["grip"]["vertices"] > 0
                onset = next(e["frame"] for e in report["events"] if e["cuts"])
                assert obj.grip_close < onset < obj.grip_release
        cases.append((result.name, start, end, wire))
        results.append(dict(fabric=kind, grip=handheld, finger_collision=fingers, stitch=stitch,
                            cuts=result["nedo_cuts"], mean_ms=result["nedo_mean_ms"],
                            wall_seconds=elapsed, vertices=len(result.data.vertices), **details))
        print("CASE", results[-1], flush=True)
        assert bpy.ops.nedo_cloth.source() == {"FINISHED"}
        assert context.active_object == source and not source.hide_get() and not source.hide_render
        assert bpy.ops.nedo_cloth.result() == {"FINISHED"}
        assert context.active_object == result and not result.hide_get() and source.hide_render
        assert all(not c.hide_get() and not c.hide_render for c in result.children)
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    joint = None
    if args.joint:
        import runpy
        helper = runpy.run_path(str(Path(__file__).with_name("blender_joint.py")))
        directory = args.work/"joint"
        directory.mkdir()
        context.scene.nedo_bake.self_collision = False
        joint = helper["test"](context, directory, module)
        joint_file = bpy.data.filepath
    for _ in range(2):
        addon_utils.disable(module, default_set=True)
        assert not hasattr(bpy.types.Object, "nedo_cloth")
        assert bpy.ops.preferences.addon_enable(module=module) == {"FINISHED"}
        assert hasattr(bpy.types.Object, "nedo_cloth")
    addon_utils.disable(module, default_set=True)
    if joint:
        helper["verify_reopen"](joint_file)
    bpy.ops.wm.open_mainfile(filepath=str(project))
    assert not hasattr(bpy.types.Object, "nedo_cloth")
    for name, start, end, wire in cases:
        playback(bpy.data.objects[name], start, end, wire)
    demos = [verify_demo(filename) for filename in args.demo]
    summary = {"version": bpy.app.version_string, "build": bpy.app.build_hash.decode(),
               "python": sys.version.split()[0], "numpy": np.__version__, "gpu": args.gpu,
               "armature_sampling_verified": True, "hand_locale": hand_locale, "precision_only": args.precision,
               "cases": results, "samples": demos}
    if joint:
        summary["joint_rebake"] = joint
    if args.gpu:
        summary.update(gpu_device=report["gpu"], engine=report["engine"], revision=report["revision"])
    if "npr" in Path(bpy.app.binary_path).parent.name.lower().split("-"):
        summary["variant"] = "NPR"
    print("NEDO_MATRIX_PASS " + json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
