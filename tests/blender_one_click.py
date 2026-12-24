"""Exercise the packaged Windows installer in an isolated Blender profile.

Run with a host Python and --package ZIP --work NEW_DIRECTORY. By default
only check that the operator is available, without starting a download.
--install opts into a real download and CUDA bake. Use --check or
--uninstall later with the same directory and package.
"""

import argparse
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", type=Path,
                        default=Path("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"))
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--pip-cache", type=Path, help="Optional reusable pip cache outside the test profile")
    operations = parser.add_mutually_exclusive_group()
    for action in ("install", "check", "uninstall"):
        operations.add_argument("--" + action, dest="action", action="store_const", const=action)
    args = parser.parse_args()
    work = args.work.resolve()
    package = args.package.resolve(strict=True)
    digest = sha256(package.read_bytes()).hexdigest()
    stamp = work / "one-click.sha256"
    if args.action in ("check", "uninstall"):
        if stamp.read_text("ascii") != digest:
            parser.error("Use the same test profile and ZIP as the original installation")
    else:
        work.mkdir(parents=True, exist_ok=False)
        stamp.write_text(digest, encoding="ascii")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("BLENDER_", "PYTHON", "NEDO_", "CONDA", "PIP_", "VIRTUAL_ENV", "TRITON_"))}
    for key, subdir in {
        "BLENDER_USER_CONFIG": "config", "BLENDER_USER_SCRIPTS": "scripts",
        "BLENDER_USER_EXTENSIONS": "extensions", "BLENDER_USER_DATAFILES": "data",
        "BLENDER_USER_RESOURCES": "user", "LOCALAPPDATA": "local", "APPDATA": "roaming",
        "USERPROFILE": "home", "HOME": "home", "TEMP": "tmp", "TMP": "tmp", "TMPDIR": "tmp",
    }.items():
        path = work / subdir
        path.mkdir(exist_ok=True)
        env[key] = str(path)
    windows = Path(env["SYSTEMROOT"])
    env["PATH"] = os.pathsep.join(map(str, [windows / "System32", windows, windows / "System32/wbem"]))
    if args.pip_cache:
        env["PIP_CACHE_DIR"] = str(args.pip_cache.resolve())
    base = [str(args.blender.resolve(strict=True)), "--background", "--factory-startup",
            "--disable-autoexec", "-noaudio"]
    legacy = package.name.endswith("-legacy.zip")
    if not legacy and args.action not in ("check", "uninstall"):
        subprocess.run(base + ["--offline-mode", "--command", "extension", "install-file", "-r",
                               "user_default", "--no-prefs", str(package)], env=env, cwd=work, check=True)
    mode = "--offline-mode" if args.action in ("check", "uninstall") else "--online-mode"
    if not legacy:
        base.append(mode)
    subprocess.run(base + ["--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                           "--", str(package), str(work), args.action or "dry-run"], env=env, cwd=work, check=True)


def wait(ui):
    import bpy

    # Background Blender does not run timers while a Python script is active.
    if bpy.app.timers.is_registered(ui._poll):
        bpy.app.timers.unregister(ui._poll)
    stage = None
    while ui.status.process is not None:
        delay = ui._poll()
        if ui.status.message and stage != ui.status.message:
            stage = ui.status.message
            print(stage, flush=True)
        if delay:
            time.sleep(delay)
    if ui.status.error:
        raise RuntimeError(f"{ui.status.error} (see {ui.status.log})")


def in_blender():
    import bpy

    work = Path(sys.argv[-2]).resolve()
    action = sys.argv[-1]
    module = "bl_ext.user_default.nedo_cloth"
    assert Path(os.environ["LOCALAPPDATA"]) == work / "local"
    assert not os.environ.get("NEDO_PYTHON") and not shutil.which("python")
    if bpy.app.version < (4, 2, 0):
        module = "nedo_cloth"
        if action in ("dry-run", "install"):
            assert bpy.ops.preferences.addon_install(filepath=sys.argv[-3]) == {"FINISHED"}
    assert bpy.ops.preferences.addon_enable(module=module) == {"FINISHED"}
    ui = importlib.import_module(module + ".runtime_ui")
    assert Path(ui.__file__).resolve().is_relative_to(work)
    manager = ui.manager
    assert manager.base().resolve() == work / "local" / "NeDOCloth"
    assert not bpy.context.preferences.addons[module].preferences.python_path
    runtime = manager.runtime_dir() / manager.EXE
    ops = bpy.ops.nedo_cloth
    if action == "uninstall":
        assert manager.managed() and manager.runtime_dir().resolve().is_relative_to(work)
        # A background process cannot interact with the confirmation dialog.
        obj = SimpleNamespace(exe=ui.interpreter(bpy.context), remove=True)
        assert obj.exe in (None, runtime)
        assert ui.NEDO_OT_runtime_uninstall.execute(obj, bpy.context) == {"FINISHED"}
        wait(ui)
        assert not manager.runtime_dir().exists() and not manager.registered_path()
        assert not list(manager.base().rglob("python.exe"))
        if (work / "install.json").exists():
            assert list((work / "caches").rglob("cloth.pc2"))
        print("ONE_CLICK_UNINSTALL_PASS", flush=True)
        return
    if action in ("dry-run", "install"):
        assert getattr(bpy.app, "online_access", True) and ops.runtime_install.poll()
        assert not ui.interpreter(bpy.context) and not manager.registered_path()
        if action == "dry-run":
            print("ONE_CLICK_DRY_RUN_PASS", bpy.app.version_string, flush=True)
            return
        assert action == "install"
        assert ops.runtime_install() == {"FINISHED"}
        assert not ops.runtime_install.poll()
        wait(ui)
        assert ui.status.ready and ui.interpreter(bpy.context) == runtime
        assert bpy.ops.preferences.addon_disable(module=module) == {"FINISHED"}
        assert bpy.ops.preferences.addon_enable(module=module) == {"FINISHED"}
        ui = importlib.import_module(module + ".runtime_ui")
    assert manager.managed() and Path(manager.registered_path()) == runtime
    assert ui.interpreter(bpy.context) == runtime and ops.runtime_check() == {"FINISHED"}
    wait(ui)
    assert ui.status.ready and not ops.runtime_install.poll()
    version, prefix = subprocess.check_output(
        [str(runtime), *manager.FLAGS, "-c", "import sys; print(sys.version.split()[0]); print(sys.base_prefix)"]
    ).decode("utf8").splitlines()
    assert Path(prefix).resolve().is_relative_to(manager.base()), prefix
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.nedo_bake.cache_directory = str(work / "caches")
    scene.nedo_bake.quality = "BALANCED"
    assert ops.example(fabric="WOVEN") == {"FINISHED"}
    assert ops.bake() == {"FINISHED"}
    result = bpy.context.active_object
    cache = Path(bpy.path.abspath(result.modifiers[0].filepath)).resolve()
    assert cache.is_relative_to(work) and cache.stat().st_size > 32
    report = json.loads((cache.parent / "result.json").read_text("utf8"))
    assert report["engine"] == "zhojyu/nedo" and report["gpu"]
    assert report["frames"] == 48 and report["cuts"] == result["nedo_cuts"] > 0
    assert "torch" not in sys.modules and "warp" not in sys.modules
    summary = dict(blender=bpy.app.version_string, package_sha256=(work / "one-click.sha256").read_text("ascii"),
                   private_python=version, runtime=ui.status.message, gpu=report["gpu"],
                   frames=report["frames"], cuts=report["cuts"], cache_bytes=cache.stat().st_size)
    (work / f"{action}.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print("ONE_CLICK_PASS", summary, flush=True)


if __name__ == "__main__":
    if "bpy" in sys.modules:
        in_blender()
    else:
        launch()
