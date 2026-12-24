"""Non-blocking runtime setup shared by the 3D Viewport and add-on preferences."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap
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
    progress = None

    def start(self, action, exe=None, preferred=""):
        self.action = action
        self.error = self.message = ""
        self.progress = self.log = None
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
            return False
        bpy.app.timers.register(_poll, first_interval=.25, persistent=True)
        return True

    def lines(self):
        try:
            with self.log.open("rb") as stream:
                stream.seek(max(0, stream.seek(0, 2) - 16384))
                return stream.read().decode("utf-8", errors="replace").splitlines()
        except OSError:
            return []

    def read_progress(self):
        # Only the latest transfer counts. Older stages can scroll out of
        # the log tail during large pip downloads, so keep the last caption.
        self.progress = None
        found = False
        for line in reversed(self.lines()):
            if line.startswith("正在"):
                self.message = line
                break
            if found:
                continue
            fields = line.split()
            if len(fields) == 3 and fields[0] == "FLEXORA_DOWNLOAD":
                done, total = fields[1:]
            elif len(fields) == 4 and fields[0] == "Progress" and fields[2] == "of":
                done, total = fields[1], fields[3]
            else:
                continue
            try:
                done, total = int(done), int(total)
            except ValueError:
                continue
            found = True
            if 0 <= done < total:
                self.progress = done / total

    def finish(self, context, code):
        self.process = None
        lines = self.lines()
        self.progress = None
        self.message = ""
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
            tail = lines[-1] if lines else ""
            # The final translated installer diagnosis can follow pip's raw errors.
            message = tail if "\u4e00" <= tail[:1] <= "\u9fff" else reason or tail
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
            status.read_progress()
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
    bl_description = "Set up Python and download PyTorch and NeDO dependencies. Verify CUDA before switching runtimes"

    @classmethod
    def poll(cls, context):
        return (not (operators.active_job or status.process) and manager.platform_supported() and _online_access()
                and not can_bake(context))

    def execute(self, context):
        prefs = context.preferences.addons[__package__].preferences
        if not status.start("install", interpreter(context), prefs.installer_python.strip()):
            self.report({"ERROR"}, status.error)
            return {"CANCELLED"}
        operators.redraw(context)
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


def _online_access():
    return getattr(bpy.app, "online_access", True)


def _draw_status(col, exe, *, compact=False):
    """Return True if the user can manage the runtime now."""
    if status.process:
        label = {"probe": "Detecting the runtime and CUDA", "install": "Installing the runtime",
                 "uninstall": "Uninstalling the runtime"}[status.action]
        col.label(text=tr(status.message or label), icon="TIME")
        if status.action == "install":
            elapsed = int(time.monotonic() - status.started)
            timer = f"{elapsed // 60:02}:{elapsed % 60:02}"
            if status.progress is not None:
                timer += f"    {status.progress:.0%}"
                if hasattr(col, "progress"):
                    col.progress(factor=status.progress, type="BAR", text=timer)
                    return False
            col.label(text=timer)
        return False
    if operators.active_job:
        col.label(text="Wait for the bake to finish before managing the runtime", icon="TIME")
        return False
    if exe and exe != status.checked:
        col.label(text="Detecting the runtime and CUDA", icon="TIME")
        if not bpy.app.timers.is_registered(_auto_check):
            bpy.app.timers.register(_auto_check, first_interval=.15)
        return False
    if exe == status.checked or (status.action == "install" and status.error):
        if status.error:
            lines = textwrap.wrap(status.error, width=32 if compact else 85)
            for index, line in enumerate(lines[:3]):
                col.label(text=line, icon="BLANK1" if index else "ERROR")
        elif status.message:
            col.label(text=status.message, icon="CHECKMARK")
    return True


def _draw_install(col, prefs):
    if not manager.platform_supported():
        col.label(text="NeDO setup unavailable here", icon="INFO")
        col.label(text="Local tools and playback still work")
        return
    if manager.supports_auto_install():
        col.label(text="Windows 10/11 x64", icon="INFO")
        if prefs and prefs.installer_python.strip():
            col.label(text="Using your Installer Python")
        else:
            col.label(text="Downloads Python and PyTorch")
    else:
        col.label(text="Linux x64 · External Python required", icon="INFO")
        col.label(text="Use 64-bit Python 3.12–3.14")
    col.label(text="NVIDIA CC 8.0+ · CUDA 13 driver")
    if not _online_access():
        col.label(text="Preferences → System", icon="PREFERENCES")
        col.label(text="Enable “Allow Online Access”")
    row = col.row()
    row.scale_y = 1.4
    row.operator("nedo_cloth.runtime_install", icon="IMPORT")


def _draw_log(col):
    if status.log and status.log.is_file():
        col.operator("wm.path_open", text="View Log", icon="TEXT").filepath = str(status.log)


def draw_launcher(layout, context):
    """Expose setup even without a selected mesh, and leave local tools usable."""
    exe = interpreter(context)
    if not status.process and exe and exe == status.checked and status.ready:
        layout.label(text="Runtime ready", icon="CHECKMARK")
        return
    box = layout.box()
    if _draw_status(box, exe, compact=True):
        addon = context.preferences.addons.get(__package__)
        _draw_install(box, addon.preferences if addon else None)
        box.operator("preferences.addon_show", text="Open Add-on Preferences", icon="PREFERENCES").module = __package__
    if status.process or status.error:
        _draw_log(box)


def draw_preferences(prefs, context):
    col = prefs.layout.column()
    exe = interpreter(context)
    if _draw_status(col, exe):
        if not exe or not status.ready:
            _draw_install(col, prefs)
            if prefs.python_path.strip() and not exe:
                col.label(text="Invalid path. Correct or clear the NeDO Runtime Python field", icon="ERROR")
        row = col.row(align=True)
        if exe:
            row.operator("nedo_cloth.runtime_check", icon="FILE_REFRESH")
        if _remove_managed(exe):
            row.operator("nedo_cloth.runtime_uninstall", icon="TRASH")
        elif exe:
            row.operator("nedo_cloth.runtime_uninstall", text="Unlink External Runtime", icon="UNLINKED")
    if status.process or exe == status.checked or status.action == "install":
        _draw_log(col)
    col.label(text="Local tears and cache playback work without the runtime.")
    col.prop(prefs, "runtime_advanced", icon="TRIA_DOWN" if prefs.runtime_advanced else "TRIA_RIGHT", emboss=False)
    if prefs.runtime_advanced:
        paths = col.column()
        paths.enabled = not (status.process or operators.active_job)
        if exe:
            paths.label(text=str(exe), icon="FILE_FOLDER")
        paths.prop(prefs, "python_path")
        paths.prop(prefs, "managed_only")
        if manager.platform_supported():
            paths.prop(prefs, "installer_python")


CLASSES = (NEDO_OT_runtime_check, NEDO_OT_runtime_install, NEDO_OT_runtime_uninstall)
