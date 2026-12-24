"""Local job directory and isolated subprocess. Blender only imports NumPy."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

import bpy

from .capture import Capture, GroupCapture
from .playback import publish, publish_group
from .properties import read_settings
from .runtime_manager import interpreter_path, isolated_env, FLAGS

from .i18n import tr


def interpreter(context):
    """Use only a user preference, a machine setting, or this checkout's own environment."""
    addon = context.preferences.addons.get(__package__)
    if addon:
        prefs = addon.preferences
        return interpreter_path(prefs.python_path.strip(), prefs.managed_only)
    return interpreter_path()


def _directory(scene):
    specified = scene.nedo_bake.cache_directory
    if specified:
        if not bpy.data.filepath and specified.startswith("//"):
            raise ValueError(tr("Save the .blend file first or use an absolute cache path"))
        folder = Path(bpy.path.abspath(specified)).expanduser()
        if not folder.is_absolute():
            raise ValueError(tr("Use an absolute cache path or a project path starting with //"))
    elif bpy.data.filepath:
        folder = Path(bpy.data.filepath).parent / "NeDO_Cache"
    else:
        folder = Path(bpy.utils.user_resource("DATAFILES", path="nedo_cloth/cache", create=True))
    folder.mkdir(exist_ok=True, parents=True)
    return Path(tempfile.mkdtemp(prefix="take_", dir=folder))


def launch(exe, folder):
    # Avoid inherited Blender Python paths and BLAS thread storms. The -I
    # interpreter ignores PYTHONPATH and the current working directory.
    args = [str(exe), *FLAGS, str(Path(__file__).with_name("worker.py")),
            "--job", str(folder), "--watch-parent"]
    with (folder / "worker.log").open("wb") as log:
        return subprocess.Popen(args, cwd=str(exe.parent), env=isolated_env(), stdin=subprocess.PIPE,
                                stdout=log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def joint_objects(context):
    """Stable input order, independent of selection history and active layer."""
    selected = [obj for obj in context.selected_objects if obj.type == "MESH"]
    if len(selected) < 2 or context.active_object not in selected:
        raise ValueError(tr("Select at least two source garments including the active object"))
    items = []
    for obj in sorted(selected, key=lambda o: (o.name_full, o.library.filepath if o.library else "")):
        if obj.mode != "OBJECT" or obj.get("nedo_source") or obj.get("nedo_rungs"):
            raise ValueError(tr("{obj_name} is not a source garment for a joint bake").format(obj_name=obj.name))
        try:
            cfg = read_settings(context.scene, obj)
        except ValueError as error:
            raise ValueError(f"{obj.name} · {tr(str(error))}") from error
        if not cfg.fiber_collision:
            raise ValueError(tr("For {obj_name}, use individual stitches or fishnet with microfibers and full 3D collisions").format(obj_name=obj.name))
        if obj.nedo_cloth.collider in selected:
            raise ValueError(tr("Deselect the collider for {obj_name} or remove the duplicate collider").format(obj_name=obj.name))
        items.append((obj, cfg))
    return items


class BakeJob:
    def __init__(self, context, *, coupled=False):
        self.exe = interpreter(context)
        if not self.exe:
            raise ValueError(tr("Install the NeDO runtime in the add-on preferences or choose an existing one"))
        scene = context.scene
        obj = context.active_object
        if not obj or obj.type != "MESH" or obj.mode != "OBJECT" or obj.get("nedo_source"):
            raise ValueError(tr("Select the source mesh in Object Mode"))
        if context.screen and context.screen.is_animation_playing:
            raise ValueError(tr("Pause timeline playback first"))
        items = joint_objects(context) if coupled else None
        self.settings = cfg = read_settings(scene, obj)
        self.hide_source = scene.nedo_bake.hide_source
        self.folder = _directory(scene)
        self.coupled = coupled
        self.capture = (GroupCapture(scene, obj, items, self.folder) if coupled
                        else Capture(scene, obj, cfg, self.folder))
        self.process = None
        self.timer = None
        self.message = tr("Sampling animation")
        self.fraction = 0.0
        self.cancelled = False
        self.result = None

    def step(self, context):
        if self.cancelled:
            raise InterruptedError(tr("Bake cancelled"))
        if not self.capture.done:
            t0 = time.monotonic()
            while not self.capture.advance(context):
                self.fraction = 0.15 * self.capture.index / self.settings.frames
                self.message = tr("Sampling animation  {self_capture_index} / {self_settings_frames}").format(self_capture_index=self.capture.index, self_settings_frames=self.settings.frames)
                if time.monotonic() - t0 > .012:
                    return False
            self.message = tr("Starting NeDO · Compiling on first use")
            self.process = launch(self.exe, self.folder)
            return False
        code = self.process.poll()
        if code is None:
            try:
                status = json.loads((self.folder / "progress.json").read_text(encoding="utf-8"))
                if status["phase"] == "solving":
                    f = status["frame"]
                    self.fraction = 0.15 + 0.85 * f / self.settings.frames
                    self.message = tr("Solving {f}/{self_settings_frames} · {cuts} cuts").format(f=f, self_settings_frames=self.settings.frames, cuts=status['cuts'])
            except (OSError, json.JSONDecodeError):
                pass
            return False
        if code or not (self.folder / "result.json").is_file():
            reason = tr("NeDO exited with code {code}").format(code=code)
            try:
                reason = json.loads((self.folder / "error.json").read_text(encoding="utf-8"))["reason"]
            except (OSError, KeyError, json.JSONDecodeError):
                pass
            raise RuntimeError(tr("{reason}  Log file {log}").format(reason=tr(reason), log=self.folder / 'worker.log'))
        self.result = (publish_group if self.coupled else publish)(context, self.capture, self.hide_source)
        # Some foreground dependency-graph refreshes snap the current
        # frame to its integer part when the PC2 modifier is activated.
        # Keep a user scrub to a different frame during the solve intact.
        frame, subframe = self.capture.old_frame
        if subframe and context.scene.frame_current == frame and not context.scene.frame_subframe:
            context.scene.frame_set(frame, subframe=subframe)
        self.fraction = 1.0
        return True

    def close(self):
        if self.process:
            # On Windows the venv launcher and the actual Python process are
            # distinct. Closing this pipe signals the actual worker, including
            # when Blender exits unexpectedly. Wait for its maps to be freed.
            self.process.stdin.close()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        self.capture.close()
        # Remove only this job's transient files. Finished takes and logs
        # remain independent, including when the source is baked again.
        folders = [item.folder for item in self.capture.items] if self.coupled else []
        for folder in [*folders, self.folder]:
            for name in ("pins.npy", "body.npy", "hands.npy", "fingers.npy", "mesh.npz",
                         "progress.json", "progress.part", "cloth.pc2.part", "rungs.pc2.part",
                         "fibers.pc2.part", "rung_fibers.pc2.part", "result.part", "error.part", "cancel"):
                try:
                    (folder / name).unlink(missing_ok=True)
                except OSError:
                    pass
            if not self.process:
                try:
                    (folder / "job.json").unlink(missing_ok=True)
                    folder.rmdir()
                except OSError:
                    pass
