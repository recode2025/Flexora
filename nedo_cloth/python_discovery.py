"""Locate a standalone interpreter for creating the NeDO virtual environment."""
import os
from pathlib import Path
import re
import subprocess


_VERSIONS = ("3.14", "3.13", "3.12")
_PROBE = (
    "import sys, venv, ensurepip; "
    "print('%d.%d' % sys.version_info[:2] if sys.maxsize > 2**32 "
    "and sys.prefix == sys.base_prefix and sys.implementation.name == 'cpython' else '')"
)


def _run(exe, *args):
    try:
        result = subprocess.run(
            [str(exe), *args], cwd=str(exe.parent), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def _on_path(*names):
    # Do not let an empty/relative PATH entry or a Windows Store stub launch a program.
    for entry in os.get_exec_path():
        directory = Path(entry.strip('"'))
        if directory.is_absolute() and directory.name.lower() != "windowsapps":
            for name in names:
                exe = directory / name
                if exe.is_file():
                    yield exe


def _candidates():
    if os.name != "nt":
        yield from _on_path(*(f"python{v}" for v in _VERSIONS), "python3", "python")
        return

    import winreg
    yield from _on_path("python.exe", "python3.exe")
    for version in _VERSIONS:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                folder = winreg.QueryValue(hive, rf"Software\Python\PythonCore\{version}\InstallPath")
                yield Path(folder) / "python.exe"
            except OSError:
                pass
        name = "Python" + version.replace(".", "")
        yield Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / name / "python.exe"
        yield Path(os.environ.get("ProgramFiles", "")) / name / "python.exe"

    # List installed interpreters only. Asking py for a missing version can trigger installation.
    for launcher in _on_path("py.exe"):
        for line in _run(launcher, "-0p").splitlines():
            fields = line.split(maxsplit=1)
            if len(fields) == 2 and fields[0].startswith("-"):
                yield Path(fields[1].strip(" *"))


def python_file(exe):
    """Preferences and old registrations can contain arbitrary filenames."""
    return (exe.is_absolute() and exe.parent.name.lower() != "windowsapps"
            and re.fullmatch(r"python(?:3(?:\.\d+)?)?(?:\.exe)?", exe.name, re.I) is not None
            and not (exe.parent.parent.name.lower() == "python"
                     and any(part.lower().startswith("blender") for part in exe.parts))
            and exe.is_file())


def find_python(preferred="", *, blender_binary=""):
    """Probe candidates outside Blender. Never override an explicit user choice."""
    blender = Path(blender_binary).resolve() if blender_binary else None
    preferred = str(preferred).strip()
    seen = set()
    candidates = [Path(preferred)] if preferred else _candidates()
    for candidate in candidates:
        try:
            exe = candidate.expanduser()
            if not python_file(exe):
                continue
            resolved = exe.resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if exe in seen or resolved == blender:
            continue
        # Bundled Python typically lives at <Blender>/<version>/python/bin/python.
        if (blender and blender.parent in resolved.parents[1:]) or (
                resolved.parent.parent.name.lower() == "python"
                and any(part.lower().startswith("blender") for part in resolved.parts)):
            continue
        seen.add(exe)
        if _run(exe, "-I", "-B", "-c", _PROBE) in _VERSIONS:
            return exe
    reason = "所选解释器不可用" if preferred else "未找到可用的解释器"
    raise RuntimeError(f"{reason}，请指定独立的 64 位 Python 3.12–3.14（需包含 venv 和 ensurepip）")
