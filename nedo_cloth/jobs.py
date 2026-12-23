"""Local job directory and isolated subprocess. Blender only imports NumPy."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import bpy

from .capture import Capture, GroupCapture
from .playback import publish, publish_group
from .properties import read_settings


def runtime_marker():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "NeDOCloth" / "python-v1.txt"


def interpreter(context):
    """Use only a user preference, a machine setting, or this checkout's own environment."""
    addon = context.preferences.addons.get(__package__)
    explicit = addon.preferences.python_path.strip() if addon else ""
    root = Path(__file__).resolve().parent
    local = root.parent / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    candidates = [explicit] if explicit else [os.environ.get("NEDO_PYTHON", "")]
    if not explicit:
        if (root.parent / "nedo" / "model.py").is_file():
            candidates.append(str(local))
        try:
            candidates.append(runtime_marker().read_text(encoding="utf-8").strip())
        except OSError:
            pass
    for name in candidates:
        if name and not name.startswith("//"):
            path = Path(name).expanduser()
            if path.is_absolute() and path.is_file():
                return path
    return None


def _directory(scene):
    specified = scene.nedo_bake.cache_directory
    if specified:
        if not bpy.data.filepath and specified.startswith("//"):
            raise ValueError("相对缓存路径需要先保存 .blend，或改用绝对路径")
        folder = Path(bpy.path.abspath(specified)).expanduser()
        if not folder.is_absolute():
            raise ValueError("缓存目录应为绝对路径或以 // 开头的工程路径")
    elif bpy.data.filepath:
        folder = Path(bpy.data.filepath).parent / "NeDO_Cache"
    else:
        folder = Path(bpy.utils.user_resource("DATAFILES", path="nedo_cloth/cache", create=True))
    folder.mkdir(exist_ok=True, parents=True)
    return Path(tempfile.mkdtemp(prefix="take_", dir=folder))


def launch(exe, folder):
    # Avoid inherited Blender Python paths and BLAS thread storms. The -I
    # interpreter ignores PYTHONPATH and the current working directory.
    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE", "VIRTUAL_ENV"):
        env.pop(key, None)
    env["OMP_NUM_THREADS"] = "1"
    env["OPENBLAS_NUM_THREADS"] = "1"
    args = [str(exe), "-I", "-B", "-u", "-X", "utf8", str(Path(__file__).with_name("worker.py")),
            "--job", str(folder), "--watch-parent"]
    with (folder / "worker.log").open("wb") as log:
        return subprocess.Popen(args, cwd=str(exe.parent), env=env, stdin=subprocess.PIPE,
                                stdout=log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def joint_objects(context):
    """Stable input order, independent of selection history and active layer."""
    selected = [obj for obj in context.selected_objects if obj.type == "MESH"]
    if len(selected) < 2 or context.active_object not in selected:
        raise ValueError("请同时选中至少两件源衣物网格，活动物体也要选中")
    items = []
    for obj in sorted(selected, key=lambda o: (o.name_full, o.library.filepath if o.library else "")):
        if obj.mode != "OBJECT" or obj.get("nedo_source") or obj.get("nedo_rungs"):
            raise ValueError(f"{obj.name} 不是可参与联合烘焙的源衣物")
        try:
            cfg = read_settings(context.scene, obj)
        except ValueError as error:
            raise ValueError(f"{obj.name} · {error}") from error
        if not cfg.fiber_collision:
            raise ValueError(f"{obj.name} 需要逐针丝袜或渔网模式，并开启微纤维和全空间独立碰撞")
        if obj.nedo_cloth.collider in selected:
            raise ValueError(f"{obj.name} 的碰撞体也被选中，请取消选择身体网格或移除重复碰撞体")
        items.append((obj, cfg))
    return items


class BakeJob:
    def __init__(self, context, *, coupled=False):
        self.exe = interpreter(context)
        if not self.exe:
            raise ValueError("找不到 NeDO 环境。请在插件偏好设置指定独立环境的 Python")
        scene = context.scene
        obj = context.active_object
        if not obj or obj.type != "MESH" or obj.mode != "OBJECT" or obj.get("nedo_source"):
            raise ValueError("请在物体模式选中源网格")
        if context.screen and context.screen.is_animation_playing:
            raise ValueError("请先暂停时间轴播放")
        items = joint_objects(context) if coupled else None
        self.settings = cfg = read_settings(scene, obj)
        self.hide_source = scene.nedo_bake.hide_source
        self.folder = _directory(scene)
        self.coupled = coupled
        self.capture = (GroupCapture(scene, obj, items, self.folder) if coupled
                        else Capture(scene, obj, cfg, self.folder))
        self.process = None
        self.timer = None
        self.message = "采样动画"
        self.fraction = 0.0
        self.cancelled = False
        self.result = None

    def step(self, context):
        if self.cancelled:
            raise InterruptedError("已取消烘焙")
        if not self.capture.done:
            t0 = time.monotonic()
            while not self.capture.advance(context):
                self.fraction = 0.15 * self.capture.index / self.settings.frames
                self.message = f"采样动画  {self.capture.index} / {self.settings.frames}"
                if time.monotonic() - t0 > .012:
                    return False
            self.message = "启动 NeDO · 首次使用需编译"
            self.process = launch(self.exe, self.folder)
            return False
        code = self.process.poll()
        if code is None:
            try:
                status = json.loads((self.folder / "progress.json").read_text(encoding="utf-8"))
                if status["phase"] == "solving":
                    f = status["frame"]
                    self.fraction = 0.15 + 0.85 * f / self.settings.frames
                    self.message = f"求解 {f}/{self.settings.frames} · 断裂 {status['cuts']}"
            except (OSError, json.JSONDecodeError):
                pass
            return False
        if code or not (self.folder / "result.json").is_file():
            reason = f"NeDO 进程退出 ({code})"
            try:
                reason = json.loads((self.folder / "error.json").read_text(encoding="utf-8"))["reason"]
            except (OSError, KeyError, json.JSONDecodeError):
                pass
            raise RuntimeError(f"{reason}  日志 {self.folder / 'worker.log'}")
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
