"""Release tests run with the standalone developer Python, no Blender required."""
import ast
from hashlib import sha256
import io
import json
import re
import subprocess
import sys
import tomllib
import zipfile

import pytest

from nedo_cloth.runtime.settings import CHECKPOINT, WEIGHT_SHA256
from scripts import blender_matrix, build_addon, portable_blender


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
    fibers = [dict(fabric=f, stitch_detail=d, quality="BALANCED", finger_collision=True, grip=True,
                   swept_contact=swept, microfibers=bool(count), fiber_count=count or 4,
                   mean_ms=10.00 + run + count + int(swept))
              for f, d in (("STOCKING", 1), ("STOCKING", 2), ("FISHNET", 1))
              for swept, count in ((False, 0), (True, 0), (True, 4), (True, 8)) for run in range(2)]
    report = dict(fiber_comparison=True, repeats=2, gpu="Test & Device", first_measured_frame=3,
                  frames=48, samples=fibers)
    (tmp_path / "benchmarks_fibers.json").write_text(json.dumps(report), encoding="utf-8")
    return tmp_path


def test_pages_matches_the_addon_release():
    version = tomllib.loads((build_addon.SOURCE / "blender_manifest.toml").read_text(encoding="utf-8"))["version"]
    docs = build_addon.ROOT / "docs"
    page = (docs / "index.html").read_text(encoding="utf-8")
    assert f'data-release="{version}"' in page
    for asset in ("player.js", "media/mizi.jpg", "media/mizi.mp4", "media/mizi-spread.png", "media/mizi-lift.png"):
        assert (docs / asset).is_file()
        revision = r"(?:&amp;ui=\d+)?" if asset == "player.js" else ""
        assert re.search(f'"{re.escape(asset)}[?]v={re.escape(version)}{revision}"', page)
        assert f'"{asset}"' not in page
    for download in (f"nedo_cloth-{version}.zip", f"nedo_cloth-{version}-legacy.zip"):
        assert f"/releases/download/v{version}/{download}" in page
    # Keep the published demo with its original simulation data across installer-only releases.
    assert "/releases/download/v1.9.0/Flexora-MIZI-1.9.0.mp4" in page
    assert "Install Runtime" in page and "一键安装计算环境" in page
    assert "setup_runtime.py" not in page
    guide = (docs / "wiki/WhiteStocking-MIZI.html").read_text(encoding="utf-8")
    assert f"?v={version}&amp;scene=mizi" in guide
    assert f"media/mizi-spread.png?v={version}" in guide


def test_wiki_translations_share_sections_and_keep_links_in_language():
    root = build_addon.ROOT
    guides = root / "docs/wiki"
    names = {p.stem for p in (root / "wiki").glob("*.md") if not p.stem.endswith("-zh")}
    assert {"Home", "First-bake", "Arch-tear", "Panel", "Recipes", "WhiteStocking-MIZI", "Troubleshooting"} <= names
    for name in names:
        filename = "index" if name == "Home" else name
        sections = []
        for suffix, alternate, language in (("", "-zh", "en"), ("-zh", "", "zh-CN")):
            source = (root / "wiki" / f"{name}{suffix}.md").read_text(encoding="utf8")
            page = (guides / f"{filename}{suffix}.html").read_text(encoding="utf8")
            assert f'<html lang="{language}">' in page
            assert f"]({name}{alternate}.md)" in source.splitlines()[2]
            assert f'href="{filename}{alternate}.html"' in page
            article = page.split("<article>", 1)[1].split("</article>", 1)[0]
            sections.append(re.findall(r'<(h[123]) id="([^"]+)"', article))
            assert sections[-1] and source.splitlines()[0][2:] in article
            for target in re.findall(r'href="([\w-]+\.html)"', article):
                assert target.endswith("-zh.html") == bool(suffix)
                assert (guides / target).is_file()
            for image in re.findall(r'<img [^>]*src="([^"?]+)', article):
                assert (guides / image).is_file()
            if not suffix:
                assert not re.search(r"[\u4e00-\u9fff]", article)
        assert sections[0] == sections[1], name


def test_historical_downloads_only_change_in_rebuilt_bundles():
    doc = b"1.5.0 [demo](../dist/Flexora-Samples-1.5.0.zip) Flexora-1.5.0-Bundle.zip"
    assert build_addon.offline_readme(doc, "1.6.0") == doc.replace(b"../dist/", b"")
    assert build_addon.offline_readme(doc, "1.6.0", samples=True) == (
        b"1.5.0 [demo](Flexora-Samples-1.6.0.zip) Flexora-1.6.0-Bundle.zip")


def test_guide_uses_real_grip_timings_and_portable_cache_files(sample_tree):
    tmp_path = sample_tree
    detail = tmp_path / "NeDO_Grip" / "NeDO_Cache" / "take_0" / "rung_fibers.pc2"
    detail.write_bytes(b"filaments")
    detail.with_suffix(".pc2.part").touch()
    with zipfile.ZipFile(build_addon.sample_archive("1.3.0")) as archive:
        names = archive.namelist()
        assert "NeDO_Stitches/NeDO_Stitches.blend" in names
        info = archive.read("README.txt").decode("utf-8-sig")
        assert "https://github.com/recode2025/Flexora" in info and "1.0–1.2" in info
        assert set(build_addon.DETAILS) <= set(names)
        assert "NeDO_Grip/NeDO_Grip.blend" in names
        assert sum(n.endswith("/cloth.pc2") for n in names) == 11
        assert sum(n.endswith("/rungs.pc2") for n in names) == 4
        assert archive.read(detail.relative_to(tmp_path).as_posix()) == b"filaments"
        assert not any(n.endswith((".npy", ".log", ".part")) for n in names)

    html = build_addon.make_guide("1.3.0").read_text(encoding="utf-8")
    assert "{{" not in html and "https://github.com/recode2025/Flexora" in html
    assert "Test &amp; Device" in html
    assert "<td>渔网</td><td>10.50</td><td>11.50</td><td>15.50</td><td>19.50</td>" in html
    assert "10 指中有 3 指发生过接触" in html and "30 处线圈咬合中有 12 处松脱" in html
    assert html.index("<td>丝袜</td><td>8,192</td>") < html.index("<td>丝袜</td><td>1,024</td>")
    assert "<td>丝袜</td><td>8,192</td><td>16</td><td>2.72</td><td>4.53</td>" in html
    assert "<td>丝袜 · 2 针</td><td>27.41</td><td>27.41</td><td>27.41</td><td>25.87</td>" in html
    films = json.loads(html.split("const films = ", 1)[1].split(";", 1)[0])
    assert [f["version"] for f in films] == ["1.2", "1.1", "1.1", "1.0", "1.0"]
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


def test_guide_rejects_incomplete_fiber_comparisons(sample_tree):
    report = sample_tree / "benchmarks_fibers.json"
    data = json.loads(report.read_text(encoding="utf-8"))
    data["samples"].pop()
    report.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Incomplete fiber benchmark"):
        build_addon.fiber_benchmarks()


@pytest.mark.parametrize("with_fibers,spatial", [(False, False), (True, False), (True, True)])
def test_complete_bundle_verifies_hashes_and_includes_all_local_links(sample_tree, monkeypatch, with_fibers, spatial):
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
    (validation / "benchmarks_fibers.json").write_bytes((tmp_path / "benchmarks_fibers.json").read_bytes())
    for name in ("contact.json", "fitted.json", "finger_contact.json"):
        (validation / name).write_text("{}", encoding="utf-8")
    if with_fibers:
        (validation / "fiber_contact.json").write_text("{}", encoding="utf-8")
        gallery = tmp_path / "Flexora_Fibers"
        gallery.mkdir()
        (tmp_path / build_addon.FIBER_MOVIE).touch()
        for name in ("Flexora_Fibers.blend", "Flexora_Fibers.blend1", "other.png", *build_addon.FIBER_IMAGES):
            (gallery / name).touch()
        for i in range(2):
            take = gallery / "NeDO_Cache" / f"take_{i}"
            take.mkdir(parents=True)
            for item in ("job.json", "result.json", "topology.npz", "worker.log", "cloth.pc2", "custom.pc2"):
                (take / item).touch()
            base = tmp_path / "NeDO_Stitches" / "NeDO_Cache" / f"take_{i}"
            (take / "job.json").write_bytes((base / "job.json").read_bytes())
            report = json.loads((base / "result.json").read_text(encoding="utf-8"))
            report["fibers"] = {"geometry": True}
            (take / "result.json").write_text(json.dumps(report), encoding="utf-8")
        with pytest.raises(ValueError, match="complete fiber bakes"):
            build_addon.fiber_archive(version)
        for i in range(2):
            (gallery / "NeDO_Cache" / f"take_{i}" / "fibers.pc2").touch()
    if spatial:
        root = tmp_path / build_addon.SPATIAL_DEMO
        root.mkdir()
        for name in ("Flexora_Spatial.blend", *build_addon.SPATIAL_IMAGES):
            (root / name).touch()
        (tmp_path / build_addon.SPATIAL_MOVIE).touch()
        for take in (gallery / "NeDO_Cache").glob("take_*"):
            target = root / "NeDO_Cache" / take.name
            target.mkdir(parents=True)
            for name in ("job.json", "topology.npz", "cloth.pc2", "fibers.pc2"):
                (target / name).write_bytes((take / name).read_bytes())
            report = json.loads((take / "result.json").read_text(encoding="utf-8"))
            report["fiber_collision"] = {"particles": 100}
            (target / "result.json").write_text(json.dumps(report), encoding="utf-8")
        (validation / "spatial_stress.json").write_text("{}", encoding="utf-8")
        fake_caches = [dict(take=f"take_{i}", fabric=f, lanes=4, frames=48, segments=12,
                            segment_frames_overlapping=0, sha256=sha256(b"").hexdigest())
                       for i, f in enumerate(("STOCKING", "FISHNET"))]
        tests = [dict(pairs=10, uncorrected=10, detected=10, remaining=0, overlapping_endpoints=0)]
        fingers = [dict(take=item["take"], fabric=item["fabric"], fiber_segment_frames=576, fiber_inside=0)
                   for item in fake_caches]
        (validation / "spatial_contact.json").write_text(json.dumps(dict(caches=fake_caches, sweeps=tests)))
        (validation / "spatial_fingers.json").write_text(json.dumps(dict(samples=fingers)))
        data = json.loads((tmp_path / "benchmarks_fibers.json").read_text(encoding="utf-8"))
        data["spatial_comparison"] = True
        data["samples"] = [dict(item, spatial=enabled) for item in data["samples"] if item["microfibers"]
                           for enabled in (False, True)]
        (validation / "benchmarks_spatial.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["build_addon.py", "--samples"])
    build_addon.main()
    prefix = f"Flexora-{version}/"
    with zipfile.ZipFile(tmp_path / f"Flexora-{version}-Bundle.zip") as bundle:
        files = {p.removeprefix(prefix) for p in bundle.namelist()}
        assert sum(p.endswith(".mp4") for p in files) == len(build_addon.DEMOS) + int(with_fibers) + int(spatial)
        assert {"Flexora.html", f"Flexora-Samples-{version}.zip", f"nedo_cloth-{version}.zip",
                f"nedo_cloth-{version}-legacy.zip"} <= files
        page = bundle.read(prefix + "Flexora.html").decode("utf-8")
        assert "{{" not in page
        extra = f"Flexora-Fibers-{version}.zip"
        clips = json.loads(page.split("const films = ", 1)[1].split(";", 1)[0])
        assert (clips[int(spatial)]["src"] == build_addon.FIBER_MOVIE) == with_fibers
        assert (clips[int(spatial)]["version"] == "1.3") == with_fibers
        assert (clips[0]["src"] == build_addon.SPATIAL_MOVIE) == spatial
        assert (clips[0]["version"] == "1.4") == spatial
        new_example = f"Flexora-Spatial-{version}.zip"
        for path in (new_example, "benchmarks_spatial.json", "spatial_contact.json", "spatial_fingers.json",
                     "spatial_stress.json"):
            assert (path in files) == (path in page) == spatial
        if spatial:
            with zipfile.ZipFile(io.BytesIO(bundle.read(prefix + new_example))) as sample:
                entries = set(sample.namelist())
                assert "Flexora_Spatial/Flexora_Spatial.blend" in entries
                assert sum(n.endswith("/fibers.pc2") for n in entries) == 2
                for name in build_addon.SPATIAL_IMAGES:
                    image = "Flexora_Spatial/" + name
                    assert image in entries and image in files and f'src="{image}"' in page
        assert (extra in files) == (extra in page) == with_fibers
        assert ("fiber_contact.json" in files) == ("fiber_contact.json" in page) == with_fibers
        for name in build_addon.FIBER_IMAGES:
            image = "Flexora_Fibers/" + name
            assert (image in files) == (f'src="{image}"' in page) == with_fibers
        if with_fibers:
            with zipfile.ZipFile(io.BytesIO(bundle.read(prefix + extra))) as sample:
                entries = set(sample.namelist())
                assert {"Flexora_Fibers/Flexora_Fibers.blend", "Flexora_Fibers/other.png"} <= entries
                assert sum(n.endswith("/fibers.pc2") for n in entries) == 2
                assert sum(n.endswith(".pc2") for n in entries) == 6
                assert not any(n.endswith((".log", ".blend1")) for n in entries)
        for link in re.findall(r'href="([^"]+)"', page):
            if not link.startswith(("https://", "#")):
                assert link.split("#")[0] in files
        for row in bundle.read(prefix + "SHA256SUMS.txt").decode("ascii").splitlines():
            digest, filename = row.split("  ", 1)
            assert sha256(bundle.read(prefix + filename)).hexdigest() == digest
        readme = bundle.read(prefix + "README_zh.md").decode("utf-8")
        assert "/releases/download/" not in readme
        assert "Flexora.html#help" in readme
        for link in re.findall(r"\]\(([^)]+)\)", readme):
            if not link.startswith(("https://", "#")):
                assert link.split("#")[0] in files
    public_files = {name for name in files if name.endswith((".zip", ".py", ".mp4"))}
    public_files.add(f"Flexora-{version}-Bundle.zip")
    rows = (tmp_path / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    assert {row.split("  ")[1] for row in rows} == public_files
    for row in rows:
        digest, filename = row.split("  ")
        assert sha256((tmp_path / filename).read_bytes()).hexdigest() == digest
    if spatial:
        cache = root / "NeDO_Cache" / "take_0" / "fibers.pc2"
        cache.write_bytes(b"new cache")
        with pytest.raises(ValueError, match="Mismatched spatial validation"):
            build_addon.spatial_summary()
    records[1]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(matrix), encoding="utf-8")
    with pytest.raises(ValueError, match="Re-test"):
        build_addon.main()


def test_combined_builds_preserve_cache_differences_and_reject_stale_zip(tmp_path, monkeypatch):
    monkeypatch.setattr(blender_matrix, "ROOT", tmp_path)
    version = blender_matrix.VERSION
    file = tmp_path/"dist"/f"nedo_cloth-{version}.zip"
    file.parent.mkdir()
    file.write_bytes(b"current")
    batch = dict(version="5.2.0", build="abc", package=file.name, sha256=sha256(b"current").hexdigest(),
                 gpu=True, cases=[{}, {}], samples=["Demo.blend"],
                 joint_rebake=dict(hashes=[["a", "b"]], breaks=[[1, 3, 0]], contacts=21))
    def save(name, row):
        path = tmp_path/name
        path.write_text(json.dumps(dict(build=version, results=[row], errors=[])), encoding="utf-8")
        return path
    a = save("a.json", batch)
    b = save("b.json", dict(batch, version="4.2.23 LTS", build="efg"))
    rows = blender_matrix.combine([a, b])
    assert rows["results"][0]["version"] == "4.2.23 LTS"
    assert rows["summary"]["joint_caches_match_across_builds"]
    assert rows["summary"]["gpu_joint"] == 4
    batch["joint_rebake"]["hashes"][0][0] = "changed"
    save("a.json", batch)
    assert not blender_matrix.combine([a, b])["summary"]["joint_caches_match_across_builds"]
    with pytest.raises(ValueError, match="Duplicate"):
        blender_matrix.combine([a, a])
    file.write_bytes(b"new release")
    with pytest.raises(ValueError, match="Recheck"):
        blender_matrix.combine([b])


def test_joint_archive_keeps_each_garment_and_validates_recordings(sample_tree):
    root = sample_tree / "Flexora_Layers"
    group = root / "NeDO_Cache" / "take_main"
    group.mkdir(parents=True)
    (root / "Flexora_Layers.blend").touch()
    for photo in build_addon.LAYER_IMAGES:
        (root / photo).touch()
    objects = ["01 针织", "02 网眼"]
    def save(base, name, **data):
        (base / (name+".json")).write_text(json.dumps(data), encoding="utf-8")
    save(group, "job", objects=objects)
    save(group, "result", objects=objects, cross_object_contacts=3585)
    caches, hands = [], []
    for i, fabric in enumerate(("STOCKING", "FISHNET")):
        folder = group / f"object_{i:04d}"
        folder.mkdir()
        for name in ("cloth.pc2", "topology.npz", "worker.log", "fingers.npy"):
            (folder / name).touch()
        contents = fabric.encode("ascii")
        (folder / "fibers.pc2").write_bytes(contents)
        save(folder, "job", settings=dict(grip=True, grip_close=7, grip_release=27))
        save(folder, "result", fabric=fabric, frames=48, start=1, grip=dict(vertices=21),
             initial_vertices=322, mean_ms=3., p95_ms=6., events=[dict(frame=17, cuts=1)],
             fiber_collision=dict(independent_breaks=True, first_ply_break=16, clearance_budget_hits=0,
                                  broken_plies=4, cross_object_contacts=3585),
             joint_bake=dict(objects=objects, index=i), fibers=dict(geometry=True))
        trace = dict(bond=42, frames=[15, 16, 17], break_frames=[17, 17, 17, 16],
                     gaps_mm=[[0.]*4, [0., 0., 0., 1.51], [2.38]*4])
        caches.append(dict(take=folder.name, sha256=sha256(contents).hexdigest(), frames=48, lanes=4,
                           fabric=fabric, segments=80, segment_frames_overlapping=0, ply_trace=trace))
        hands.append(dict(take=folder.name, fabric=fabric, frames=48, capsules=46, fiber_inside=0,
                          fiber_segment_frames=48*80))
    tests = [dict(pairs=16, detected=16, uncorrected=16, remaining=0, overlapping_endpoints=0)]*6
    save(sample_tree, "joint_contact", caches=caches, sweeps=tests,
         groups=[dict(objects=objects, overlaps=0, frames=48, within_15pct=45)])
    save(sample_tree, "joint_fingers", samples=hands)
    archive, *photos = build_addon.layer_archive("1.5.0")
    assert len(photos) == 6
    with zipfile.ZipFile(archive) as project:
        names = project.namelist()
        assert sum(name.endswith(".pc2") for name in names) == 4
        assert sum(name.endswith("result.json") for name in names) == 3
        assert not any(name.endswith((".log", ".npy")) for name in names)
    video, _ = build_addon.film_metadata("Flexora_Layers")
    assert video["aspect"] == "5 / 4" and video["version"] == "1.5"
    assert dict(action="FISHNET_PLY", frame=16) in video["events"]
    summary, bond, table = build_addon.layer_summary()
    assert "3,585" in summary and bond == "42" and "1.51" in table and "2.38" in table
    (folder/"fibers.pc2").write_bytes(b"stale")
    with pytest.raises(ValueError, match="Joint validation"):
        build_addon.layer_summary()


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
        assert "network" in manifest["permissions"]
        assert {"runtime_ui.py", "runtime_manager.py", "python_discovery.py"} <= set(modern.namelist())
        assert {"arch.py", "arch_tool.py", "rim_lift.py", "run_motion.py", "hook_physics.py", "hook_bake.py"} <= set(modern.namelist())
        assert modern.read("setup_runtime.py") == (tmp_path / "setup_runtime.py").read_bytes()
        grab = {"grip_hands.py", "grip_tools.py", "runtime/grip_motion.py", "runtime/grasp.py"}
        assert grab <= set(modern.namelist())
        assert {"finger_capture.py", "runtime/fingers.py", "runtime/stitches.py"} <= set(modern.namelist())
        assert {"runtime/fibers.py", "runtime/fiber_cache.py", "runtime/yarn_paths.py", "runtime/rung_detail.py",
                "runtime/spatial_fibers.py", "runtime/filament_contact.py"} <= set(modern.namelist())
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
