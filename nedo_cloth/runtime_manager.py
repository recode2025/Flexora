"""Shared runtime paths and the out-of-process installer/uninstaller. Standard library only."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys


ADDON = Path(__file__).resolve().parent
EXE = "Scripts/python.exe" if os.name == "nt" else "bin/python"
FLAGS = ["-I", "-B", "-u", "-X", "utf8"]
OWNER = ".nedo-runtime-v1"

if __name__ == "__main__":
    sys.path.insert(0, str(ADDON))
    from python_discovery import find_python, python_file
    from private_python import prepare_python, check_gpu
else:
    from .python_discovery import find_python, python_file
    from .private_python import prepare_python, check_gpu


def supports_auto_install():
    return (sys.platform == "win32" and sys.maxsize > 2**32
            and platform.machine().lower() in ("amd64", "x86_64")
            and sys.getwindowsversion().major >= 10)


def platform_supported():
    return supports_auto_install() or (sys.platform == "linux" and sys.maxsize > 2**32
                                       and platform.machine().lower() == "x86_64")


def base():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "NeDOCloth"


def runtime_dir():
    return base() / "runtime-v1"


def runtime_marker():
    return base() / "python-v1.txt"


def registered_path():
    try:
        return runtime_marker().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def interpreter_path(explicit="", managed_only=False):
    """Only preferences, system settings and a developer checkout can select an executable."""
    if explicit:
        names = [explicit]
    elif managed_only:
        registered = registered_path()
        names = [registered] if Path(registered) == runtime_dir() / EXE and managed() else []
    else:
        names = [os.environ.get("NEDO_PYTHON", "")]
        if (ADDON.parent / "nedo" / "model.py").is_file():
            names.append(str(ADDON.parent / ".venv" / EXE))
        names.append(registered_path())
    for name in names:
        if name and not name.startswith("//"):
            try:
                path = Path(name).expanduser()
                if python_file(path):
                    return path
            except (RuntimeError, OSError, ValueError):
                pass
    return None


def isolated_env():
    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE", "VIRTUAL_ENV",
                "PIP_TARGET", "PIP_PREFIX", "PIP_USER", "PIP_ROOT"):
        env.pop(key, None)
    env["OMP_NUM_THREADS"] = env["OPENBLAS_NUM_THREADS"] = "1"
    env["PIP_CONFIG_FILE"] = os.devnull
    return env


def _redirected(path):
    # Blender 3.6 uses Python 3.10, before Path.is_junction existed.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0)
                                              & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _check_location():
    folder = runtime_dir()
    if (not folder.is_absolute() or ".." in folder.parts
            or any(_redirected(p) for p in (base(), folder, folder / OWNER, folder / "pyvenv.cfg",
                                            (folder / EXE).parent, folder / EXE, folder / ".flexora",
                                            base() / "runtime.lock"))):
        raise RuntimeError("计算环境路径包含链接或重定向，已停止操作")


def managed():
    """Never infer ownership from a custom interpreter, a project .venv or a bare directory."""
    folder = runtime_dir()
    try:
        _check_location()
        if (folder / OWNER).is_file():
            return (folder / OWNER).read_text(encoding="utf-8") == "NeDO Cloth v1"
        # v1.2.0's standalone installer predates the ownership file.
        return (folder / "pyvenv.cfg").is_file() and Path(registered_path()) == folder / EXE
    except (OSError, RuntimeError, UnicodeError):
        return False


@contextmanager
def _exclusive():
    """Serialize changes across Blender versions. The OS releases the lock on exit."""
    _check_location()
    base().mkdir(exist_ok=True, parents=True)
    with (base() / "runtime.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("其他 Blender 正在管理计算环境，请稍后再试") from None
        yield


def install(python=None):
    setup = ADDON / "setup_runtime.py"
    if not setup.is_file() and (ADDON.parent / "nedo" / "model.py").is_file():
        setup = ADDON.parent / "setup_runtime.py"
    if not setup.is_file() or not (ADDON / "worker.py").is_file():
        raise RuntimeError("缺少内置安装脚本或求解器，请重新安装插件")
    with _exclusive():
        folder = runtime_dir()
        folder.mkdir(exist_ok=True)
        verify = any(folder.iterdir()) and not managed()
        if verify:
            if not (folder / "pyvenv.cfg").is_file() or not python_file(folder / EXE):
                raise RuntimeError(f"目录已被其他文件占用，未修改 {folder}")
        else:
            (folder / OWNER).write_text("NeDO Cloth v1", encoding="utf-8")
        if python is None:
            if not supports_auto_install():
                raise RuntimeError("此平台不支持一键安装")
            # Reconnect a legacy installation without writing inside it.
            python = folder / EXE if verify else prepare_python(folder / ".flexora")
        args = [str(python), *FLAGS, str(setup), "--env", str(folder)]
        if verify:
            args.append("--verify-only")
        result = subprocess.run(args, cwd=python.parent, env=isolated_env())
        if result.returncode or interpreter_path(managed_only=True) != folder / EXE:
            raise SystemExit(result.returncode or 1)


def uninstall():
    """The deletion target is fixed, never taken from the registration or preferences."""
    with _exclusive():
        if not managed():
            raise RuntimeError("没有可安全卸载的 NeDO 计算环境")
        folder = runtime_dir()
        shutil.rmtree(folder)
        if Path(registered_path()) == folder / EXE:
            runtime_marker().unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["uninstall"]:
            uninstall()
        elif len(sys.argv) == 4 and sys.argv[1] == "install":
            if not platform_supported():
                raise RuntimeError("此平台不支持一键安装")
            if supports_auto_install():
                print("正在检查显卡与驱动", flush=True)
                check_gpu()
            if sys.argv[2].strip() or not supports_auto_install():
                print("正在查找独立 Python", flush=True)
                install(find_python(sys.argv[2], blender_binary=sys.argv[3]))
            else:
                install()
        else:
            raise SystemExit("Invalid runtime operation")
    except (OSError, RuntimeError) as error:
        message = "存储空间不足，请释放磁盘空间后重试" if getattr(error, "errno", None) == errno.ENOSPC else str(error)
        raise SystemExit(message)
