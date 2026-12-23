"""Release tests run with the standalone developer Python, no Blender required."""
import ast
from hashlib import sha256
import json
import re
import subprocess
import sys
import tomllib
import zipfile

import pytest

from nedo_cloth.runtime.settings import CHECKPOINT, WEIGHT_SHA256
from scripts import build_addon, portable_blender


@pytest.fixture
def sample_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(build_addon, "DIST", tmp_path)
    for name, (movie, _, fabrics) in build_addon.DEMOS.items():
        project = tmp_path / name
        project.mkdir()
        (project / f"{name}.blend").touch()
        (project / f"{name}.png").touch()
        (tmp_path / movie).touch()
        contact = name == "NeDO_Stitches"
        for i, fabric in enumerate(fabrics):
            take = project / "NeDO_Cache" / f"take_{i}"
            take.mkdir(parents=True)
            for file in ("cloth.pc2", "topology.npz", "hands.npy", "fingers.npy", "worker.log"):
                (take / file).touch()
            if fabric == "STOCKING" and not contact:
                (take / "rungs.pc2").touch()
            job = dict(settings=dict(grip=contact or name in {"NeDO_Grip", "NeDO_Fitted"},
                                     grip_close=5, grip_release=33))
            report = dict(fabric=fabric, start=1, frames=48, initial_vertices=8192 if contact else 1024,
                          mean_ms=2.718, fingers=dict(capsules=46, digits=10, contact_ids=[0, 2, 7]) if contact else None,
                          stitches=(dict(loops=40, segments=320, interlocks=30, released=12)
                                    if contact and fabric == "STOCKING" else None),
                          grip=dict(vertices=16+i) if job["settings"]["grip"] else None, p95_ms=4.533,
                          events=[dict(cuts=0, frame=10), dict(cuts=2, frame=14+i)])
            (take / "job.json").write_text(json.dumps(job), encoding="utf-8")
            (take / "result.json").write_text(json.dumps(report), encoding="utf-8")
    for path in build_addon.DETAILS:
        (tmp_path / path).touch()
    rows = [dict(fabric=f, initial_vertices=n, quality=q, check_device="gpu", mean_ms=8.0)
            for f, n in (("WOVEN", 825), ("STOCKING", 825), ("FISHNET", 9741))
            for q in ("PREVIEW", "BALANCED", "FINE")]
    (tmp_path / "benchmarks.json").write_text(json.dumps(dict(samples=rows)), encoding="utf-8")
    samples = [dict(fabric=f, stitch_detail=d, quality=q, finger_collision=enabled,
                    mean_ms=27.41 if enabled else 25.87, grip=True)
               for f, d in (("STOCKING", 1), ("STOCKING", 2), ("FISHNET", 1))
               for q in ("PREVIEW", "BALANCED", "FINE") for enabled in (False, True)]
    (tmp_path / "benchmarks_stitches.json").write_text(json.dumps(dict(samples=samples)), encoding="utf-8")
    return tmp_path


def test_guide_uses_real_grip_timings_and_portable_cache_files(sample_tree):
    tmp_path = sample_tree
    with zipfile.ZipFile(build_addon.sample_archive("1.2.0")) as archive:
        names = archive.namelist()
        assert "NeDO_Stitches/NeDO_Stitches.blend" in names
        assert set(build_addon.DETAILS) <= set(names)
        assert "NeDO_Grip/NeDO_Grip.blend" in names
        assert sum(n.endswith("/cloth.pc2") for n in names) == 11
        assert sum(n.endswith("/rungs.pc2") for n in names) == 4
        assert not any(n.endswith((".npy", ".log")) for n in names)

    html = build_addon.make_guide("1.2.0").read_text(encoding="utf-8")
    assert "{{" not in html
    assert "10 指中有 3 指发生过接触" in html and "30 处线圈咬合中有 12 处松脱" in html
    assert html.index("<td>丝袜</td><td>8,192</td>") < html.index("<td>丝袜</td><td>1,024</td>")
    assert "<td>丝袜</td><td>8,192</td><td>16</td><td>2.72</td><td>4.53</td>" in html
    assert "<td>丝袜 · 2 针</td><td>27.41</td><td>27.41</td><td>27.41</td><td>25.87</td>" in html
    films = json.loads(html.split("const films = ", 1)[1].split(";", 1)[0])
    assert [f["src"] for f in films] == ["NeDO_Stitches.mp4", "NeDO_Grip.mp4", "NeDO_Fitted.mp4",
                                         "NeDO_Preview.mp4", "NeDO_Sleeves.mp4"]
    for i, film in enumerate(films):
        assert f'data-film="{i}"' in html and film["poster"] in html
    assert films[0]["events"] == [dict(action="grip", frame=5), dict(fabric="STOCKING", frame=14),
                                  dict(fabric="FISHNET", frame=15), dict(action="release", frame=33)]
    # A duplicate instead of a missing material must not silently identify the wrong crack.
    path = tmp_path / "NeDO_Grip" / "NeDO_Cache" / "take_1" / "result.json"
    path.write_text(path.read_text(encoding="utf-8").replace("FISHNET", "STOCKING"), encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected sample"):
        build_addon.film_metadata("NeDO_Grip")
    # Never present a regular membrane bake as knitted yarns or contact-enabled.
    path = tmp_path / "NeDO_Stitches" / "NeDO_Cache" / "take_0" / "result.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    for missing in ("fingers", "stitches"):
        path.write_text(json.dumps({**report, missing: None}), encoding="utf-8")
        with pytest.raises(ValueError, match="finger contacts"):
            build_addon.film_metadata("NeDO_Stitches")


def test_complete_bundle_verifies_hashes_and_includes_all_local_links(sample_tree, monkeypatch):
    """Package only temporary fixtures and fake reports, never the user's dist."""
    tmp_path = sample_tree
    validation = tmp_path / "validation"
    validation.mkdir()
    monkeypatch.setattr(build_addon, "VALIDATION", validation)
    monkeypatch.setattr(sys, "argv", ["build_addon.py"])
    build_addon.main()
    version = tomllib.loads((build_addon.SOURCE / "blender_manifest.toml").read_text(encoding="utf-8"))["version"]
    records = [dict(package=p.name, sha256=sha256(p.read_bytes()).hexdigest(), precision_only=i == 1)
               for i, p in enumerate(sorted(tmp_path.glob("nedo_cloth-*.zip")))]
    assert len(records) == 2
    manifest = validation / "compatibility.json"
    matrix = dict(build=version, results=records, errors=[])
    manifest.write_text(json.dumps(matrix), encoding="utf-8")
    (validation / "benchmarks.json").write_bytes((tmp_path / "benchmarks.json").read_bytes())
    (validation / "benchmarks_stitches.json").write_bytes((tmp_path / "benchmarks_stitches.json").read_bytes())
    for name in ("contact.json", "fitted.json", "finger_contact.json"):
        (validation / name).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["build_addon.py", "--samples"])
    build_addon.main()
    prefix = f"Flexora-{version}/"
    with zipfile.ZipFile(tmp_path / f"Flexora-{version}-Bundle.zip") as bundle:
        files = {p.removeprefix(prefix) for p in bundle.namelist()}
        assert sum(p.endswith(".mp4") for p in files) == len(build_addon.DEMOS)
        for row in bundle.read(prefix + "SHA256SUMS.txt").decode("ascii").splitlines():
            digest, filename = row.split("  ", 1)
            assert sha256(bundle.read(prefix + filename)).hexdigest() == digest
        readme = bundle.read(prefix + "README_zh.md").decode("utf-8")
        assert "/releases/download/" not in readme
        assert "Flexora.html#help" in readme
        for link in re.findall(r"\]\(([^)]+)\)", readme):
            if not link.startswith(("https://", "#")):
                assert link.split("#")[0] in files
    records[1]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(matrix), encoding="utf-8")
    with pytest.raises(ValueError, match="Re-test"):
        build_addon.main()


def test_repeatable_packages_contain_the_same_official_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(build_addon, "DIST", tmp_path)
    monkeypatch.setattr(sys, "argv", ["build_addon.py"])
    build_addon.main()
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    build_addon.main()
    assert all(before[p.name] == p.read_bytes() for p in tmp_path.iterdir())
    manifest = tomllib.loads((build_addon.SOURCE / "blender_manifest.toml").read_text(encoding="utf-8"))
    stem = manifest["id"] + "-" + manifest["version"]
    with zipfile.ZipFile(tmp_path / (stem + ".zip")) as modern, \
            zipfile.ZipFile(tmp_path / (stem + "-legacy.zip")) as legacy:
        assert "blender_manifest.toml" in modern.namelist()
        assert "nedo_cloth/blender_manifest.toml" not in legacy.namelist()
        assert b"bl_info" not in modern.read("__init__.py")
        assert b"bl_info" in legacy.read("nedo_cloth/__init__.py")
        assert "engine/LICENSE" in modern.namelist() and "LICENSE" in modern.namelist()
        assert "engine/nedo/solver/solver.py" in modern.namelist()
        grab = {"grip_hands.py", "grip_tools.py", "runtime/grip_motion.py", "runtime/grasp.py"}
        assert grab <= set(modern.namelist())
        assert {"finger_capture.py", "runtime/fingers.py", "runtime/stitches.py"} <= set(modern.namelist())
        assert not any("train/" in n or "__pycache__" in n for n in modern.namelist())
        assert sha256(modern.read("engine/checkpoints/" + CHECKPOINT)).hexdigest() == WEIGHT_SHA256
        for name in modern.namelist():
            if name.endswith(".py") and not name.startswith("engine/"):
                ast.parse(modern.read(name), feature_version=(3, 10))
            if name not in {"blender_manifest.toml", "__init__.py"}:
                assert modern.read(name) == legacy.read("nedo_cloth/" + name)
    for row in (tmp_path / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        expected, filename = row.split("  ", 1)
        assert sha256((tmp_path / filename).read_bytes()).hexdigest() == expected


def test_portable_cache_rejects_mismatch_before_extracting(tmp_path):
    version = next(iter(portable_blender.releases()))
    name, digest = portable_blender.releases()[version]
    assert len(digest) == 64
    path = tmp_path / name
    path.write_bytes(b"placeholder")
    with pytest.raises(ValueError, match="SHA-256"):
        portable_blender.checked_zip(version, tmp_path)
    assert path.read_bytes() == b"placeholder"


@pytest.mark.parametrize("cancelled", [False, True])
def test_worker_observes_parent_exit_without_blocking_native_imports(cancelled):
    worker = build_addon.SOURCE / "worker.py"
    probe = ("import runpy, sys, time; runpy.run_path(sys.argv[1])['watch_parent'](); "
             "import numpy; print('ready', flush=True); time.sleep(float(sys.argv[2]))")
    with subprocess.Popen([sys.executable, "-I", "-B", "-c", probe, str(worker),
                           "10" if cancelled else "0"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            if cancelled:
                proc.stdin.close()
                assert proc.wait(timeout=5) == 2
            else:
                assert proc.wait(timeout=8) == 0
                assert proc.stdout.read().strip() == b"ready"
        finally:
            if proc.poll() is None:
                proc.kill()
