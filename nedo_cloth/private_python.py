# SPDX-License-Identifier: GPL-3.0-or-later
"""Bootstrap a private Windows CPython without touching PATH or Blender Python."""
import ctypes
import errno
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen


# Pinned Astral python-build-standalone release, including venv, pip and C headers.
VERSION = "3.14.11"
URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"
       "cpython-3.14.11%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz")
DIGEST = "2f672c11688b2da2978d8cdad544ae6b8260e015a913f0890b57855da0d7a69d"
SIZE = 23771439
GPU_ERROR = "使用支持 CUDA 13 的 NVIDIA 显卡和驱动"
ARCH_ERROR = "需要计算能力 8.0 及以上的 NVIDIA 显卡"
PYTHON_ERROR = "专用 Python 不可用，请查看日志"


def check_gpu():
    """Check the worker's default device before downloading several GB. Helper process only."""
    try:
        driver = ctypes.WinDLL("nvcuda.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        version, device, major, minor = (ctypes.c_int() for _ in range(4))
        ref = ctypes.byref
        if (driver.cuInit(0) or driver.cuDriverGetVersion(ref(version))
                or version.value < 13000 or driver.cuDeviceGet(ref(device), 0)
                or driver.cuDeviceComputeCapability(ref(major), ref(minor), device)):
            raise RuntimeError(GPU_ERROR)
        if major.value < 8:
            raise RuntimeError(ARCH_ERROR)
        print(f"CUDA driver API {version.value}, GPU compute capability {major.value}.{minor.value}", flush=True)
    except (AttributeError, OSError) as exc:
        raise RuntimeError(GPU_ERROR) from exc


def _download(archive):
    print("正在下载专用 Python", flush=True)
    digest = sha256()
    received = 0
    try:
        with urlopen(URL, timeout=60) as response, archive.open("xb") as output:
            if not response.geturl().startswith("https://"):
                raise RuntimeError("专用 Python 下载失败，请检查网络后重试")
            while True:
                chunk = response.read(512 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > SIZE:
                    break
                digest.update(chunk)
                output.write(chunk)
                print("FLEXORA_DOWNLOAD", received, SIZE, flush=True)
    except (OSError, HTTPException) as exc:
        if getattr(exc, "errno", None) == errno.ENOSPC:
            raise
        print(f"Download: {exc}", flush=True)
        raise RuntimeError("专用 Python 下载失败，请检查网络后重试") from exc
    print("正在验证并解压 Python", flush=True)
    if received != SIZE or digest.hexdigest() != DIGEST:
        raise RuntimeError("专用 Python 校验失败，请重试")


def _extract(archive, directory):
    # Blender 3.6 embeds Python 3.10. Copy regular files explicitly instead of
    # relying on recent tarfile filters, and never restore links or devices.
    with tarfile.open(archive, "r:gz") as package:
        for item in package:
            parts = item.name.split("/")
            if (parts[0] != "python" or any(p in ("", ".", "..") for p in parts)
                    or ":" in item.name or "\\" in item.name):
                raise RuntimeError(PYTHON_ERROR)
            if item.isdir():
                continue
            if not item.isfile() or len(parts) < 2:
                raise RuntimeError(PYTHON_ERROR)
            path = directory.joinpath(*parts[1:])
            path.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(item) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)


def _check(directory):
    exe = directory / "python.exe"
    for path in (directory, exe):
        if not path.exists():
            raise RuntimeError(PYTHON_ERROR)
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError(PYTHON_ERROR)
    probe = ("import sys, venv, ensurepip, ssl, platform; "
             "print(platform.python_version() if sys.prefix == sys.base_prefix and sys.maxsize > 2**32 else '')")
    try:
        result = subprocess.run([str(exe), "-I", "-B", "-c", probe], cwd=directory,
                                stdout=subprocess.PIPE, timeout=30, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Python probe: {exc}", flush=True)
        raise RuntimeError(PYTHON_ERROR) from exc
    if result.returncode or result.stdout.strip() != VERSION:
        raise RuntimeError(PYTHON_ERROR)
    return exe


def prepare_python(root):
    """Publish only a verified interpreter. Caller holds the shared runtime lock."""
    root.mkdir(exist_ok=True)
    target = root / ("cpython-" + VERSION)
    if target.exists():
        return _check(target)
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        archive = Path(scratch) / "cpython.tar.gz"
        candidate = Path(scratch) / "python"
        _download(archive)
        _extract(archive, candidate)
        _check(candidate)
        candidate.rename(target)
    return target / "python.exe"
