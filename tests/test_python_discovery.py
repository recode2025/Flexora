"""Exercise discovery without installing or launching any system interpreter."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from nedo_cloth import python_discovery as discovery


def _file(directory, name="python.exe"):
    directory.mkdir(parents=True, exist_ok=True)
    exe = directory / name
    exe.touch()
    return exe


def test_search_ignores_working_directory_store_and_blender(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _file(tmp_path)
    store = _file(tmp_path / "WindowsApps")
    bundled = _file(tmp_path / "Blender 5.2" / "5.2" / "python" / "bin")
    old = _file(tmp_path / "Python311")
    good = _file(tmp_path / "Python 314")
    path = ["", ".", "WindowsApps", store.parent, bundled.parent, old.parent, old.parent, good.parent]
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, path)))
    monkeypatch.setattr(discovery, "_candidates", lambda: discovery._on_path("python.exe"))
    checked = []

    def probe(cmd, **kwargs):
        assert cmd[1:4] == ["-I", "-B", "-c"]
        assert kwargs["timeout"] and kwargs["cwd"] == str(Path(cmd[0]).parent)
        checked.append(Path(cmd[0]))
        return subprocess.CompletedProcess(cmd, 0, "3.14\n" if checked[-1] == good else "3.11\n")

    monkeypatch.setattr(subprocess, "run", probe)
    assert discovery.find_python() == good
    assert checked == [old, good]
    with pytest.raises(RuntimeError, match="所选"):
        discovery.find_python(old)
    assert checked == [old, good, old]


def test_explicit_path_must_be_standalone_and_respond(tmp_path, monkeypatch):
    blender = tmp_path / "portable" / "blender.exe"
    bundled = _file(blender.parent / "5.2" / "python" / "bin")
    dead = _file(tmp_path / "Python314")

    def timeout(cmd, **kwargs):
        assert cmd[0] == str(dead)
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    for exe in (dead, bundled, tmp_path / "missing.exe", "python.exe"):
        with pytest.raises(RuntimeError, match="64 位 Python"):
            discovery.find_python(exe, blender_binary=blender)


@pytest.mark.parametrize("bits,virtual,expected", [(32, False, ""), (64, True, ""), (64, False, "3.12")])
def test_probe_checks_word_size_and_virtual_environment(bits, virtual, expected, monkeypatch, capsys):
    with monkeypatch.context() as patch:
        patch.setattr(sys, "version_info", (3, 12, 0))
        patch.setattr(sys, "maxsize", 2 ** (bits - 1) - 1)
        patch.setattr(sys, "prefix", "venv" if virtual else sys.base_prefix)
        exec(discovery._PROBE)
    assert capsys.readouterr().out.strip() == expected


@pytest.mark.skipif(os.name != "nt", reason="Windows registry and Python launcher")
def test_windows_registry_and_launcher(tmp_path, monkeypatch):
    import winreg
    launcher = _file(tmp_path, "py.exe")
    registered = _file(tmp_path / "Registered")
    launched = _file(tmp_path / "Python 313")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(winreg, "QueryValue", lambda *args: str(registered.parent))

    def listed(exe, *args):
        assert exe == launcher and args == ("-0p",)
        return f" -V:3.13  *      {launched}"

    monkeypatch.setattr(discovery, "_run", listed)
    candidates = set(discovery._candidates())
    assert {registered, launched} <= candidates
