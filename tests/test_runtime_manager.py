"""Manage only temporary environments, without downloading dependencies or needing Blender."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

import setup_runtime
from nedo_cloth import runtime_manager as manager


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "用户 data"))
    monkeypatch.delenv("NEDO_PYTHON", raising=False)
    monkeypatch.setattr(manager, "ADDON", tmp_path / "addon")
    manager.ADDON.mkdir()
    for script in ("setup_runtime.py", "worker.py"):
        (manager.ADDON / script).touch()
    manager.base().mkdir(parents=True)


def make_env(folder):
    exe = folder / manager.EXE
    exe.parent.mkdir(parents=True)
    exe.touch()
    (folder / "pyvenv.cfg").write_text("home = test")
    return exe


def test_interpreter_precedence_and_bad_paths(tmp_path, monkeypatch):
    custom = make_env(tmp_path / "custom")
    override = make_env(tmp_path / "override")
    local = make_env(tmp_path / ".venv")
    shared = make_env(manager.runtime_dir())
    (tmp_path / "nedo").mkdir()
    (tmp_path / "nedo/model.py").touch()
    manager.runtime_marker().write_text(str(shared), encoding="utf-8")
    monkeypatch.setenv("NEDO_PYTHON", str(override))
    assert manager.interpreter_path(str(custom)) == custom
    assert manager.interpreter_path() == override
    assert manager.interpreter_path(managed_only=True) == shared
    for invalid in ("//file", "python.exe", str(tmp_path / "missing"), str(manager.ADDON / "worker.py")):
        assert manager.interpreter_path(invalid) is None
    override.unlink()
    assert manager.interpreter_path() == local
    local.unlink()
    assert manager.interpreter_path() == shared
    manager.runtime_marker().write_bytes(b"\xff\xff")
    assert manager.interpreter_path() is None


def test_install_and_remove_only_managed_files(monkeypatch, tmp_path):
    python = Path(sys.executable)
    monkeypatch.setenv("PYTHONHOME", "Blender")
    monkeypatch.setenv("PIP_TARGET", str(tmp_path))
    cache = manager.base() / "cache.pc2"
    cache.touch()

    def install(args, *, cwd, env):
        assert args == [str(python), *manager.FLAGS, str(manager.ADDON / "setup_runtime.py"),
                        "--env", str(manager.runtime_dir())]
        assert "PYTHONHOME" not in env and "PIP_TARGET" not in env
        assert env["PIP_CONFIG_FILE"] == os.devnull and cwd == python.parent
        exe = make_env(manager.runtime_dir())
        manager.runtime_marker().write_text(str(exe), encoding="utf-8")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", install)
    manager.install(python)
    assert manager.managed()
    manager.uninstall()
    assert not manager.runtime_dir().exists() and not manager.runtime_marker().exists()
    assert cache.is_file()


def test_existing_default_and_external_registration(tmp_path, monkeypatch):
    exe = make_env(manager.runtime_dir())
    external = make_env(tmp_path / ".venv")
    manager.runtime_marker().write_text(str(external), encoding="utf-8")
    assert not manager.managed()
    with pytest.raises(RuntimeError):
        manager.uninstall()

    def verify(args, **kwargs):
        assert args[-1] == "--verify-only"
        return subprocess.CompletedProcess(args, 1)

    monkeypatch.setattr(subprocess, "run", verify)
    with pytest.raises(SystemExit):
        manager.install(Path(sys.executable))
    assert manager.interpreter_path() == external and exe.exists()
    # Recognize the old release's registered shared venv.
    manager.runtime_marker().write_text(str(exe), encoding="utf-8")
    assert manager.managed()
    manager.uninstall()
    assert external.is_file()


def test_failed_install_can_be_removed_without_losing_previous_registration(tmp_path, monkeypatch):
    exe = make_env(tmp_path / "external")
    manager.runtime_marker().write_text(str(exe), encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 1))
    with pytest.raises(SystemExit):
        manager.install(Path(sys.executable))
    assert manager.managed()
    manager.uninstall()
    assert manager.interpreter_path() == exe and exe.is_file()


def test_unrelated_folder_and_concurrent_changes_are_rejected():
    folder = manager.runtime_dir()
    folder.mkdir()
    unrelated = folder / "project.blend"
    unrelated.touch()
    with pytest.raises(RuntimeError):
        manager.install(Path(sys.executable))
    with pytest.raises(RuntimeError):
        manager.uninstall()
    with manager._exclusive(), pytest.raises(RuntimeError, match="其他 Blender"):
        manager.uninstall()
    assert unrelated.exists()


def test_redirected_target_is_never_removed(tmp_path, monkeypatch):
    exe = make_env(manager.runtime_dir())
    manager.runtime_marker().write_text(str(exe), encoding="utf-8")
    monkeypatch.setattr(manager, "_redirected", lambda path: path == manager.runtime_dir())
    with pytest.raises(RuntimeError, match="重定向"):
        manager.uninstall()
    assert exe.exists()


@pytest.mark.parametrize("code, output", [(1, b"NEDO_READY\n"), (0, b""), (0, b"NEDO_READY\n")])
def test_bundled_installer_requires_worker_handshake(monkeypatch, code, output):
    exe = make_env(manager.runtime_dir())
    marker = manager.runtime_marker()
    marker.write_text("previous")
    (manager.ADDON / "runtime_manager.py").touch()
    monkeypatch.setattr(setup_runtime, "ROOT", manager.ADDON)
    monkeypatch.setattr(setup_runtime, "BASE", manager.base())
    monkeypatch.setattr(sys, "argv", ["setup_runtime.py", "--verify-only"])

    def probe(args, **kwargs):
        assert args[0] == str(exe)
        assert args[-2:] == [str(manager.ADDON / "worker.py"), "--probe"]
        return subprocess.CompletedProcess(args, code, output)

    monkeypatch.setattr(subprocess, "run", probe)
    if code or not output:
        with pytest.raises(SystemExit):
            setup_runtime.main()
        assert manager.registered_path() == "previous"
    else:
        setup_runtime.main()
        assert manager.registered_path() == str(exe)
