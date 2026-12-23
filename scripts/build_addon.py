"""Build deterministic, offline Blender packages and optional sample archives."""
import argparse
import ast
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import re
import statistics
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "nedo_cloth"
DIST = ROOT / "dist"
VALIDATION = ROOT / "docs" / "validation"
WEIGHT = "checkpoints/2026-12-05.pt"
DETAILS = ("NeDO_Stitches/NeDO_Loops.png", "NeDO_Stitches/NeDO_Rupture.png")
# Tab order, movie, frame shown in the poster, expected bakes.
DEMOS = {
    "NeDO_Stitches": ("NeDO_Stitches.mp4", 21, ("STOCKING", "FISHNET")),
    "NeDO_Grip": ("NeDO_Grip.mp4", 21, ("STOCKING", "FISHNET")),
    "NeDO_Fitted": ("NeDO_Fitted.mp4", 21, ("STOCKING", "FISHNET")),
    "NeDO_Study": ("NeDO_Preview.mp4", 35, ("WOVEN", "STOCKING", "FISHNET")),
    "NeDO_Sleeves": ("NeDO_Sleeves.mp4", 28, ("STOCKING", "FISHNET")),
}


def write_zip(path, items):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for name, data in sorted(items.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 14, 0, 0, 0))
            info.external_attr = 0o644 << 16
            out.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(path) as package:
        if package.testzip() is not None:
            raise RuntimeError("ZIP verification failed")
    print(f"{path.name}  {path.stat().st_size:,} bytes")


def sample_archive(version):
    """Only export the curated projects and their referenced caches."""
    items = {}
    for name in DEMOS:
        folder = DIST / name
        project = folder / (name + ".blend")
        items[name + "/" + project.name] = project.read_bytes()
        image = project.with_suffix(".png")
        if image.exists():
            items[name + "/" + image.name] = image.read_bytes()
        cache = folder / "NeDO_Cache"
        takes = sorted(cache.glob("take_*/cloth.pc2"))
        expected = len(DEMOS[name][2])
        if len(takes) != expected:
            raise ValueError(f"Expected {expected} takes in {cache}. Use a clean sample export.")
        for clip in takes:
            for filename in ("cloth.pc2", "job.json", "result.json", "topology.npz", "rungs.pc2"):
                path = clip.parent / filename
                if filename != "rungs.pc2" or path.exists():
                    items[path.relative_to(DIST).as_posix()] = path.read_bytes()
    for path in DETAILS:
        items[path] = (DIST / path).read_bytes()
    items["README.txt"] = (
        "Flexora · NeDO Cloth for Blender\n"
        "请完整解压。打开子目录中的 .blend，按空格播放 1–48 帧。\n"
        "请保留各自的 NeDO_Cache 目录。播放现成缓存不需要安装插件或 CUDA。\n"
        "先打开 NeDO_Stitches 看 1.2 版的逐指碰撞，左侧为逐针编织的丝袜，右侧为渔网。\n"
        "同目录下的 NeDO_Loops.png 和 NeDO_Rupture.png 是第 1、18 帧的线圈特写。\n"
        "其余四个工程使用原版缓存，未启用逐指碰撞与逐针编织。\n"
        "NeDO_Grip 演示双手捏紧、猛拉、丝袜抽丝、渔网断线和松手回弹。\n"
        "NeDO_Fitted 用手从弧形模具上提起、撕开两种袜筒。\n"
        "NeDO_Study 为三种样布同时受拉，NeDO_Sleeves 为曲面碰撞。\n"
        "修改参数需要先启用 NeDO Cloth，再选中结果，用 N → NeDO → 切回源网格。\n"
    ).encode("utf-8-sig")
    archive = DIST / f"Flexora-{version}-Samples.zip"
    write_zip(archive, items)
    return archive


def film_metadata(name):
    """Read actual fracture times. The first topology update may have no cuts."""
    movie, frame, fabrics = DEMOS[name]
    events, stats, phases, seen = [], {}, set(), set()
    for path in sorted((DIST / name / "NeDO_Cache").glob("take_*/result.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        fabric = report["fabric"]
        onset = next((int(e["frame"]) for e in report["events"] if e["cuts"]), 0)
        if (fabric not in fabrics or fabric in seen or not 1 <= onset <= 48
                or report["frames"] != 48 or report["start"] != 1):
            raise ValueError(f"Unexpected sample results in {path}")
        seen.add(fabric)
        events.append(dict(fabric=fabric, frame=onset))
        if name in {"NeDO_Stitches", "NeDO_Grip", "NeDO_Fitted"}:
            job = json.loads(path.with_name("job.json").read_text(encoding="utf-8"))["settings"]
            if (not job["grip"] or not report.get("grip")
                    or not 1 <= job["grip_close"] < job["grip_release"] <= 48):
                raise ValueError(f"Expected a grab and release in {path.parent}")
            phases.add((int(job["grip_close"]), int(job["grip_release"])))
            stats[fabric] = dict(vertices=int(report["initial_vertices"]), held=int(report["grip"]["vertices"]),
                                 mean=float(report["mean_ms"]), p95=float(report["p95_ms"]))
            if name == "NeDO_Stitches":
                fingers = report.get("fingers") or {}
                stitches = report.get("stitches")
                if (not isinstance(fingers.get("contact_ids"), list)
                        or bool(stitches) != (fabric == "STOCKING")):
                    raise ValueError(f"Expected finger contacts and the correct stitch mode in {path}")
                fingers_hit = len(set(fingers["contact_ids"]))
                capsules, digits = int(fingers["capsules"]), int(fingers["digits"])
                if not capsules >= digits > 0 or fingers_hit > digits:
                    raise ValueError(f"Invalid capsule or finger count in {path}")
                stats[fabric].update(capsules=capsules, digits=digits, contacts=fingers_hit)
                if stitches:
                    stats[fabric].update({key: int(stitches[key])
                                          for key in ("loops", "segments", "interlocks", "released")})
    if seen != set(fabrics):
        raise ValueError(f"Missing sample bakes in {name}")
    if len(phases) == 1:
        close, release = phases.pop()
        events.extend((dict(action="grip", frame=close), dict(action="release", frame=release)))
    events.sort(key=lambda item: (item["frame"], item.get("fabric", "")))
    return dict(src=movie, frame=frame, poster=f"{name}/{name}.png", events=events), stats


def stitch_benchmarks():
    path = DIST / "benchmarks_stitches.json"
    if not path.exists():
        return ""
    samples = json.loads(path.read_text(encoding="utf-8"))["samples"]
    rows = []
    for fabric, detail, title in (("STOCKING", 1, "丝袜 · 1 针"), ("STOCKING", 2, "丝袜 · 2 针"),
                                  ("FISHNET", 1, "渔网")):
        cells = [title]
        for quality, enabled in (("PREVIEW", True), ("BALANCED", True), ("FINE", True), ("BALANCED", False)):
            times = [row["mean_ms"] for row in samples if row["fabric"] == fabric
                     and row["stitch_detail"] == detail and row["quality"] == quality
                     and row["finger_collision"] == enabled and row["grip"]]
            if not times:
                raise ValueError("Missing stitch timings. Run benchmark_stitches.py with --dense.")
            value = Decimal(str(statistics.median(times)))
            cells.append(str(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)))
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return "".join(rows)


def make_guide(version):
    """Use real onset frames and benchmark values for the local viewer."""
    template = (ROOT / "docs" / "guide.html").read_text(encoding="utf-8")
    films, timings, detail = [], {"NeDO_Stitches": [], "NeDO_Grip": []}, []
    for name in DEMOS:
        clip, stats = film_metadata(name)
        films.append(clip)
        if name in timings:
            for key, title in (("STOCKING", "丝袜"), ("FISHNET", "渔网")):
                row = stats[key]
                timings[name].append(f'<tr><td>{title}</td><td>{row["vertices"]:,}</td><td>{row["held"]:,}</td>'
                                     f'<td>{row["mean"]:.2f}</td><td>{row["p95"]:.2f}</td></tr>')
                if name == "NeDO_Stitches":
                    detail.append(f'{title}使用 {row["capsules"]} 段胶囊，'
                                  f'{row["digits"]} 指中有 {row["contacts"]} 指发生过接触。')
            if name == "NeDO_Stitches":
                knit = stats["STOCKING"]
                detail.append(f'丝袜共 {knit["loops"]:,} 针、{knit["segments"]:,} 段纱线。'
                              f'{knit["interlocks"]:,} 处线圈咬合中有 {knit["released"]:,} 处松脱。')
    benches = json.loads((DIST / "benchmarks.json").read_text(encoding="utf-8"))["samples"]
    rows = []
    for mode, label in (("PREVIEW", "快速预览"), ("BALANCED", "均衡"), ("FINE", "精细烘焙")):
        tag = '<tr class="highlight">' if mode == "BALANCED" else "<tr>"
        cells = [label]
        for fabric, n in (("WOVEN", 825), ("STOCKING", 825), ("FISHNET", 9741)):
            med = statistics.median(r["mean_ms"] for r in benches if r["quality"] == mode
                                    and r["fabric"] == fabric and r["initial_vertices"] == n
                                    and r["check_device"] == "gpu")
            cells.append(f"{med:.2f}")
        rows.append(tag + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    html = template.replace("{{VERSION}}", version).replace("{{FILMS}}", json.dumps(films))
    html = html.replace("{{CONTACT_DETAIL}}", "".join(detail))
    html = html.replace("{{STITCH_BENCHMARKS}}", stitch_benchmarks())
    html = html.replace("{{STITCH_TIMINGS}}", "".join(timings["NeDO_Stitches"]))
    html = html.replace("{{GRIP_TIMINGS}}", "".join(timings["NeDO_Grip"]))
    out = DIST / "Flexora.html"
    out.write_text(html.replace("{{PERFORMANCE}}", "".join(rows)), encoding="utf-8")
    return out


def package_text(path, *, crlf=False):
    """Preserve the tested ZIP bytes regardless of the checkout's Git line endings."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return data.replace(b"\n", b"\r\n") if crlf else data


def offline_readme(data, version):
    """Point the public guide at the matching files inside the extracted bundle."""
    downloads = f"https://github.com/recode2025/Flexora/releases/download/v{version}/".encode()
    for prefix in (downloads, b"assets/", b"docs/validation/"):
        data = data.replace(b"](" + prefix, b"](")
    return data.replace(f"](Flexora-{version}-Bundle.zip".encode(), b"](Flexora.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", action="store_true", help="Include all exported demo projects")
    args = parser.parse_args()
    DIST.mkdir(exist_ok=True)
    manifest = tomllib.loads((SOURCE / "blender_manifest.toml").read_text(encoding="utf-8"))
    version = manifest["version"]
    modules = {
        path.relative_to(SOURCE).as_posix(): package_text(path)
        for path in SOURCE.rglob("*.py") if "__pycache__" not in path.parts
    }
    legacy_info = ast.literal_eval(next(node.value for node in ast.parse(modules["__init__.py"]).body
                                       if isinstance(node, ast.Assign) and
                                       getattr(node.targets[0], "id", "") == "bl_info"))
    if legacy_info["version"] != tuple(map(int, version.split("."))):
        raise ValueError("Legacy and extension metadata versions differ")
    modules["LICENSE"] = package_text(SOURCE / "LICENSE", crlf=True)
    modules["NOTICE.md"] = package_text(SOURCE / "NOTICE.md")
    for path in (ROOT / "nedo").rglob("*.py"):
        if "train" not in path.relative_to(ROOT).parts:
            modules["engine/" + path.relative_to(ROOT).as_posix()] = package_text(path, crlf=True)
    modules["engine/LICENSE"] = package_text(ROOT / "LICENSE", crlf=True)
    modules["engine/" + WEIGHT] = (ROOT / WEIGHT).read_bytes()
    if sha256(modules["engine/" + WEIGHT]).hexdigest().encode() not in modules["runtime/settings.py"]:
        raise RuntimeError("Checkpoint has changed")
    stem = manifest["id"] + "-" + version
    legacy = DIST / f"{stem}-legacy.zip"
    write_zip(legacy, {"nedo_cloth/" + key: value for key, value in modules.items()})
    modules["blender_manifest.toml"] = package_text(SOURCE / "blender_manifest.toml")
    # Legacy Blender reads bl_info. Extensions get their metadata from TOML.
    modules["__init__.py"] = re.sub(rb"(?ms)^bl_info = \{.*?^\}\s*", b"", modules["__init__.py"])
    extension = DIST / f"{stem}.zip"
    write_zip(extension, modules)
    setup = DIST / "setup_runtime.py"
    setup.write_bytes(package_text(ROOT / setup.name))
    paths = [extension, legacy, setup]
    if args.samples:
        paths.append(sample_archive(version))
        for filename, _, _ in DEMOS.values():
            if (DIST / filename).is_file():
                paths.append(DIST / filename)
    files = ["README_zh.md"]
    if args.samples:
        manifest = VALIDATION / "compatibility.json"
        if manifest.exists():
            matrix = json.loads(manifest.read_text(encoding="utf-8"))
            builds = {p.name: sha256(p.read_bytes()).hexdigest() for p in (extension, legacy)}
            if (matrix["errors"] or not matrix["results"] or matrix["build"] != version or
                    any(builds.get(r["package"]) != r["sha256"] for r in matrix["results"])):
                raise ValueError("Re-test the current ZIPs before distributing validation reports")
            files += ["compatibility.json", "benchmarks.json", "contact.json", "fitted.json"]
            files += ["benchmarks_stitches.json", "finger_contact.json"]
    for filename in files:
        src = ROOT / filename if filename.endswith(".md") else VALIDATION / filename
        if src.exists():
            data = src.read_bytes()
            if filename.endswith(".md"):
                data = offline_readme(data, version)
            dst = DIST / filename
            dst.write_bytes(data)
            paths.append(dst)
    if args.samples and "benchmarks.json" in files and sum(p.suffix == ".mp4" for p in paths) == len(DEMOS):
        paths.append(make_guide(version))
        paths.extend(DIST / name / (name + ".png") for name in DEMOS)
        paths.extend(DIST / name for name in DETAILS)
    sums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.relative_to(DIST).as_posix()}\n"
                   for p in paths)
    if DIST / "Flexora.html" in paths:
        # A single portable handoff. Preserve both Blender ZIPs byte-for-byte.
        folder = f"Flexora-{version}/"
        items = {folder + p.relative_to(DIST).as_posix(): p.read_bytes() for p in paths}
        items[folder + "SHA256SUMS.txt"] = sums.encode("ascii")
        bundle = DIST / f"Flexora-{version}-Bundle.zip"
        write_zip(bundle, items)
        # The public checksum file covers only standalone GitHub downloads.
        downloads = [bundle, *(p for p in paths if p.suffix in {".zip", ".py", ".mp4"})]
        sums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in downloads)
    (DIST / "SHA256SUMS.txt").write_text(sums, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
