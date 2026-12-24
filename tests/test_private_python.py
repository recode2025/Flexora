"""Test the one-click bootstrap with a small in-memory archive, without network or CUDA."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile

import pytest

from nedo_cloth import private_python as bootstrap
from nedo_cloth import runtime_manager as manager


class Response(BytesIO):
    def geturl(self):
        return bootstrap.URL


def archive(name="python/python.exe", link=False):
    payload = BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as package:
        item = tarfile.TarInfo(name)
        if link:
            item.type = tarfile.SYMTYPE
            item.linkname = "../outside"
        package.addfile(item)
    return payload.getvalue()


def test_download_and_reuse(monkeypatch, tmp_path):
    payload = archive()
    monkeypatch.setattr(bootstrap, "SIZE", len(payload))
    monkeypatch.setattr(bootstrap, "DIGEST", sha256(payload).hexdigest())
    monkeypatch.setattr(bootstrap, "urlopen", lambda *a, **kw: Response(payload))

    def probe(args, **kwargs):
        assert Path(args[0]).is_file() and "-I" in args
        return subprocess.CompletedProcess(args, 0, stdout=bootstrap.VERSION + "\n")

    monkeypatch.setattr(subprocess, "run", probe)
    exe = bootstrap.prepare_python(tmp_path)
    assert exe.is_file() and exe.parent.parent == tmp_path
    monkeypatch.setattr(bootstrap, "urlopen", lambda *a, **kw: pytest.fail("redownload"))
    assert bootstrap.prepare_python(tmp_path) == exe


@pytest.mark.parametrize("payload", [b"wrong", b"tiny", b"excess"])
def test_bad_archive_never_extracted(monkeypatch, tmp_path, payload):
    monkeypatch.setattr(bootstrap, "SIZE", 5)
    monkeypatch.setattr(bootstrap, "urlopen", lambda *a, **kw: Response(payload))
    monkeypatch.setattr(bootstrap, "_extract", lambda *a: pytest.fail("unverified archive"))
    with pytest.raises(RuntimeError, match="校验"):
        bootstrap.prepare_python(tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("name, link", [
    ("python/../outside", False), ("C:/outside", False), ("python/redirect", True),
    ("python/x\\..\\outside", False), ("/outside", False),
])
def test_extraction_rejects_non_regular_members(tmp_path, name, link):
    path = tmp_path / "archive.tar.gz"
    path.write_bytes(archive(name, link))
    with pytest.raises(RuntimeError):
        bootstrap._extract(path, tmp_path / "target")
    assert not (tmp_path / "outside").exists()


@pytest.mark.parametrize("driver,major,expected", [
    (13000, 8, None), (13050, 12, None), (12090, 8, bootstrap.GPU_ERROR), (13000, 7, bootstrap.ARCH_ERROR),
])
def test_gpu_preflight(monkeypatch, driver, major, expected):
    class Driver:
        def cuInit(self, flags):
            return 0

        def cuDriverGetVersion(self, result):
            result._obj.value = driver
            return 0

        def cuDeviceGet(self, result, index):
            return 0

        def cuDeviceComputeCapability(self, high, low, device):
            high._obj.value = major
            return 0

    monkeypatch.setattr(bootstrap.ctypes, "WinDLL", lambda *a, **kw: Driver(), raising=False)
    if expected is None:
        bootstrap.check_gpu()
    else:
        with pytest.raises(RuntimeError, match=expected):
            bootstrap.check_gpu()


def test_missing_gpu_driver(monkeypatch):
    def missing(*args, **kw):
        raise OSError("No driver")

    monkeypatch.setattr(bootstrap.ctypes, "WinDLL", missing, raising=False)
    with pytest.raises(RuntimeError, match=bootstrap.GPU_ERROR):
        bootstrap.check_gpu()


def test_private_install_does_not_probe_system_python(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(manager, "supports_auto_install", lambda: True)
    monkeypatch.setattr(manager, "find_python", lambda *a: pytest.fail("system Python lookup"))
    root = manager.runtime_dir()
    private_exe = root / ".flexora" / "cpython" / "python.exe"

    def download(dest):
        assert dest == root / ".flexora"
        assert manager.managed()
        private_exe.parent.mkdir(parents=True)
        private_exe.touch()
        return private_exe

    def setup(args, **kwargs):
        assert Path(args[0]) == private_exe
        exe = root / manager.EXE
        exe.parent.mkdir()
        exe.touch()
        manager.runtime_marker().write_text(str(exe), encoding="utf8")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(manager, "prepare_python", download)
    monkeypatch.setattr(subprocess, "run", setup)
    manager.install()
    assert manager.interpreter_path(managed_only=True) == root / manager.EXE
    manager.uninstall()
    assert not root.exists() and not manager.runtime_marker().exists()
