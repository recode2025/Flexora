"""Non-blocking runtime management in Blender preferences."""
import os
from pathlib import Path
import subprocess
import sys
import time

import bpy

from . import operators, runtime_manager as manager
from .i18n import tr
from .jobs import interpreter


class RuntimeStatus:
    process = None
    action = ""
    checked = None
    ready = False
    message = ""
    error = ""
    log = None

    def start(self, action, exe=None, preferred=""):
        self.action = action
        self.error = self.message = ""
        self.started = time.monotonic()
        self.target = exe
        if action == "probe":
            command = [str(exe), *manager.FLAGS, str(manager.ADDON / "worker.py"), "--probe"]
        else:
            command = [sys.executable, *manager.FLAGS, str(manager.ADDON / "runtime_manager.py"), action]
            if action == "install":
                command.extend([preferred, bpy.app.binary_path])
        try:
            manager.base().mkdir(exist_ok=True, parents=True)
            self.log = manager.base() / f"{action}-{os.getpid()}.log"
            with self.log.open("wb") as stream:
                self.process = subprocess.Popen(command, cwd=manager.ADDON, env=manager.isolated_env(),
                                                stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, ValueError) as exc:
            self.error = tr(str(exc))
            if action == "probe":
                self.checked, self.ready = exe, False
            return
        bpy.app.timers.register(_poll, first_interval=.25, persistent=True)

    def lines(self):
        try:
            with self.log.open("rb") as stream:
                stream.seek(max(0, stream.seek(0, 2) - 16384))
                return stream.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            return []

    def finish(self, context, code):
        self.process = None
        lines = self.lines()
        if self.action == "probe":
            self.checked = self.target
            self.ready = code == 0 and "NEDO_READY" in lines
        elif self.action == "install" and code == 0:
            prefs = context.preferences.addons[__package__].preferences
            prefs.python_path = ""
            self.checked = manager.runtime_dir() / manager.EXE
            prefs.managed_only = manager.interpreter_path() != self.checked
            self.ready = True
        elif self.action == "uninstall" and code == 0:
            prefs = context.preferences.addons[__package__].preferences
            if Path(prefs.python_path.strip()) == manager.runtime_dir() / manager.EXE:
                prefs.python_path = ""
            self.checked, self.ready = None, False
            self.message = tr("Runtime removed. Baked caches preserved")
            return
        if code or not self.ready:
            reason = next((s for s in reversed(lines) if s.startswith(("ERROR: ", "ModuleNotFoundError: "))), None)
            message = reason or (lines[-1] if lines else "")
            self.error = self.error or (tr(message.removeprefix("ERROR: ")) if message else
                                        tr("Operation failed with exit code {code}").format(code=code))
        else:
            device = next((s.split(" / ")[1] for s in lines if s.startswith("NeDO / ")), "")
            self.message = tr("Runtime ready  {device}").format(device=device).rstrip()


status = RuntimeStatus()


def can_bake(context):
    exe = interpreter(context)
    return bool(exe and not status.process and (exe != status.checked or status.ready))


def _poll():
    code = status.process.poll()
    if code is None:
        if status.action == "probe" and time.monotonic() - status.started > 120:
            status.process.kill()
            status.error = tr("Check timed out. Check Python and your graphics driver")
        elif status.action == "install":
            # The external setup script logs these stage markers in Chinese.
            stage = next((tr(s) for s in reversed(status.lines()) if s.startswith("正在")), "")
            if stage and status.message != stage:
                status.message = stage
                operators.redraw(bpy.context)
        return .5
    status.finish(bpy.context, code)
    operators.redraw(bpy.context)
    return None


def _auto_check():
    exe = interpreter(bpy.context)
    if exe and exe != status.checked and not (status.process or operators.active_job):
        status.start("probe", exe)
        operators.redraw(bpy.context)


def unregister():
    global status
    for callback in (_poll, _auto_check):
        if bpy.app.timers.is_registered(callback):
            bpy.app.timers.unregister(callback)
    # Let a user-requested installation complete independently, even on exit.
    if status.process and status.action == "probe" and status.process.poll() is None:
        status.process.terminate()
    status = RuntimeStatus()


class NEDO_OT_runtime_check(bpy.types.Operator):
    bl_idname = "nedo_cloth.runtime_check"
    bl_label = "Check Again"
    bl_description = "Check dependencies, CUDA and model weights in a separate process"

    @classmethod
    def poll(cls, context):
        return not (operators.active_job or status.process) and bool(interpreter(context))

    def execute(self, context):
        status.start("probe", interpreter(context))
        return {"FINISHED"}


class NEDO_OT_runtime_install(bpy.types.Operator):
    bl_idname = "nedo_cloth.runtime_install"
    bl_label = "Install Runtime"
    bl_description = "Download PyTorch and other dependencies, then switch to the shared NeDO runtime after verification"

    @classmethod
    def poll(cls, context):
        return (not (operators.active_job or status.process) and getattr(bpy.app, "online_access", True)
                and not can_bake(context))

    def execute(self, context):
        prefs = context.preferences.addons[__package__].preferences
        status.start("install", interpreter(context), prefs.installer_python.strip())
        return {"FINISHED"}


class NEDO_OT_runtime_uninstall(bpy.types.Operator):
    bl_idname = "nedo_cloth.runtime_uninstall"
    bl_label = "Uninstall Runtime"
    bl_description = "Remove the managed runtime or unlink an external Python installation. Keep all baked caches"
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return not (operators.active_job or status.process) and bool(interpreter(context) or manager.managed())

    def invoke(self, context, event):
        self.exe = interpreter(context)
        self.remove = _remove_managed(self.exe)
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        if self.remove:
            self.layout.label(text="Stop bakes in other Blender sessions before removing this shared runtime.", icon="ERROR")
            self.layout.label(text=str(manager.runtime_dir()))
        else:
            self.layout.label(text="Unlink this external runtime. Python and all files will remain in place.", icon="INFO")
            self.layout.label(text=str(self.exe))
        self.layout.label(text="Baked caches will be preserved.")

    def execute(self, context):
        exe = interpreter(context)
        if (operators.active_job or status.process or not hasattr(self, "remove")
                or exe != self.exe or self.remove != _remove_managed(exe)):
            self.report({"WARNING"}, tr("Confirm which runtime to remove"))
            return {"CANCELLED"}
        if self.remove:
            status.start("uninstall")
        else:
            prefs = context.preferences.addons[__package__].preferences
            prefs.python_path = ""
            prefs.managed_only = True
            status.checked = status.log = None
            status.ready, status.error = False, ""
            status.message = tr("External runtime unlinked. All files preserved")
            operators.redraw(context)
        return {"FINISHED"}


def _remove_managed(exe):
    return (exe is None or exe == manager.runtime_dir() / manager.EXE) and manager.managed()


def draw_preferences(prefs, context):
    col = prefs.layout.column()
    exe = interpreter(context)
    busy = bool(status.process)
    current = not status.checked or exe == status.checked
    paths = col.column()
    paths.enabled = not busy
    paths.prop(prefs, "python_path")
    if prefs.managed_only:
        paths.prop(prefs, "managed_only")
    if exe:
        col.label(text=str(exe), icon="FILE_FOLDER")
    if busy:
        label = {"probe": "Detecting the runtime and CUDA", "install": "Installing the runtime",
                 "uninstall": "Uninstalling the runtime"}[status.action]
        col.label(text=status.message or label, icon="TIME")
    elif operators.active_job:
        col.label(text="Wait for the bake to finish before managing the runtime", icon="TIME")
    elif exe and exe != status.checked:
        col.label(text="Detecting the runtime and CUDA", icon="TIME")
        if not bpy.app.timers.is_registered(_auto_check):
            bpy.app.timers.register(_auto_check, first_interval=.15)
    else:
        if current and status.error:
            col.label(text=status.error[:110], icon="ERROR")
        elif current and status.message:
            col.label(text=status.message, icon="CHECKMARK")
        if not exe or not status.ready:
            if prefs.python_path.strip() and not exe:
                col.label(text="Invalid path. Correct or clear the NeDO Runtime Python field", icon="ERROR")
            elif not exe:
                col.label(text="No usable runtime found", icon="INFO")
            col.label(text="Use standalone 64-bit Python 3.12–3.14. Leave blank to search automatically.")
            col.prop(prefs, "installer_python")
            col.label(text="Setup downloads PyTorch and other large packages, then switches to the shared runtime.")
            if not getattr(bpy.app, "online_access", True):
                col.label(text="Enable online access in Preferences → System before installing", icon="INFO")
            col.operator("nedo_cloth.runtime_install", icon="IMPORT")
        row = col.row(align=True)
        if exe:
            row.operator("nedo_cloth.runtime_check", icon="FILE_REFRESH")
        if _remove_managed(exe):
            row.operator("nedo_cloth.runtime_uninstall", icon="TRASH")
        elif exe:
            row.operator("nedo_cloth.runtime_uninstall", text="Unlink External Runtime", icon="UNLINKED")
    if (busy or current) and status.log and status.log.is_file():
        col.operator("wm.path_open", text="View Log", icon="TEXT").filepath = str(status.log)
    col.label(text="New NeDO bakes require an NVIDIA GPU and a CUDA 13 driver. Cache playback works without CUDA.")


CLASSES = (NEDO_OT_runtime_check, NEDO_OT_runtime_install, NEDO_OT_runtime_uninstall)
