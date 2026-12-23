"""Opt-in Windows x64 regression builds, installed only in a test directory."""
from hashlib import file_digest
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import zipfile


MANIFEST = Path(__file__).with_name("blender-windows.sha256")


def releases():
    result = {}
    for line in MANIFEST.read_text(encoding="ascii").splitlines():
        hit = re.fullmatch(r"([0-9a-f]{64})  (blender-(\d+\.\d+\.\d+)-windows-x64\.zip)", line)
        if not hit or hit[3] in result:
            raise ValueError(f"Invalid or duplicate Blender release: {line}")
        result[hit[3]] = hit[2], hit[1]
    return result


def checked_zip(version, directory):
    name, expected = releases()[version]
    path = directory / name
    if not path.is_file():
        directory.mkdir(parents=True, exist_ok=True)
        url = f"https://download.blender.org/release/Blender{version.rsplit('.', 1)[0]}/{name}"
        print("Downloading", url, flush=True)
        for attempt in range(3):
            try:
                with tempfile.TemporaryDirectory(dir=directory) as temp:
                    data = Path(temp) / name
                    with urllib.request.urlopen(url, timeout=120) as response, data.open("wb") as out:
                        shutil.copyfileobj(response, out, 1024 * 1024)
                    with data.open("rb") as handle:
                        if file_digest(handle, "sha256").hexdigest() != expected:
                            raise ValueError(f"Invalid SHA-256 for {name}")
                    data.replace(path)
                    return path
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
    with path.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected SHA-256 for {path}. Inspect the cache before retrying.")
    return path


def extract(version, directory, cache):
    """Use a private extraction for each run. Never trust stale unpacked binaries."""
    if os.name != "nt":
        raise RuntimeError("Portable Windows builds require Windows x64")
    path = checked_zip(version, cache)
    target = directory / path.stem
    with zipfile.ZipFile(path) as package:
        if any(not (directory / member).resolve().is_relative_to(target.resolve())
               for member in package.namelist()):
            raise ValueError("Unexpected layout in official Blender archive")
        package.extractall(directory)
    exe = target / "blender.exe"
    if not exe.is_file():
        raise FileNotFoundError(exe)
    return str(exe)
