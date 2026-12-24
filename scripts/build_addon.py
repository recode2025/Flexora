"""Build deterministic Flexora packages with reusable, unmodified NeDO sample bakes."""
import argparse
import ast
from decimal import Decimal, ROUND_HALF_UP
from hashlib import file_digest, sha256
from html import escape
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
FIBER_DEMO = "Flexora_Fibers"
FIBER_MOVIE = FIBER_DEMO + ".mp4"
FIBER_IMAGES = {
    "Flexora_Fibers.png": "双手撕扯 · 第 21 帧",
    "Flexora_Knit.png": "逐针丝袜 · 44 捻/米",
    "Flexora_Net.png": "菱形渔网 · 36 捻/米",
}
LAYER_DEMO = "Flexora_Layers"
LAYER_MOVIE = LAYER_DEMO + ".mp4"
LAYER_IMAGES = {
    "Flexora_Layers.png": "针织内层与网眼外层 · 第 21 帧",
    "Flexora_Layers_grip.png": "双层抓握 · 第 17 帧",
    "Flexora_Layers_detail.png": "分股与断头 · 第 20 帧",
    "Flexora_Ply_intact.png": "第 15 帧 · 四股共同承力",
    "Flexora_Ply_partial.png": "第 16 帧 · 第四股先断",
    "Flexora_Ply_open.png": "第 17 帧 · 其余三股断开",
}
LAYER_REPORTS = (
    "joint_contact.json", "joint_fingers.json", "repeatability.json", "benchmarks_breaks.json",
    "benchmarks_14_control.json", "breaks_stress.json",
)
SPATIAL_DEMO = "Flexora_Spatial"
SPATIAL_MOVIE = SPATIAL_DEMO + ".mp4"
SPATIAL_IMAGES = {
    "Flexora_Spatial.png": "双手抓握与撕裂 · 第 21 帧",
    "Flexora_Knit.png": "逐针线圈 · 第 1 帧",
    "Flexora_Net.png": "交叉网结 · 第 1 帧",
    "Flexora_Tips.png": "丝袜断头 · 第 22 帧",
    "Flexora_Crossing.png": "网结受力 · 第 17 帧",
    "Flexora_Release.png": "松手回弹 · 第 33 帧",
}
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
            for filename in ("cloth.pc2", "job.json", "result.json", "topology.npz"):
                path = clip.parent / filename
                items[path.relative_to(DIST).as_posix()] = path.read_bytes()
            for filename in ("rungs.pc2", "rung_fibers.pc2"):
                path = clip.parent / filename
                if path.is_file():
                    items[path.relative_to(DIST).as_posix()] = path.read_bytes()
    for path in DETAILS:
        items[path] = (DIST / path).read_bytes()
    items["README.txt"] = (
        "Flexora 示例工程 · https://github.com/recode2025/Flexora\n"
        "请完整解压。打开子目录中的 .blend，按空格播放 1–48 帧。\n"
        "这五份缓存来自 1.0–1.2 版，未使用 1.3 版高速扫掠与微纤维。\n"
        "请保留各自的 NeDO_Cache 目录。播放现成缓存不需要安装插件或 CUDA。\n"
        "先打开 NeDO_Stitches 看 1.2 版的逐指碰撞，左侧为逐针编织的丝袜，右侧为渔网。\n"
        "同目录下的 NeDO_Loops.png 和 NeDO_Rupture.png 是第 1、18 帧的线圈特写。\n"
        "其余四个工程使用原版缓存，未启用逐指碰撞与逐针编织。\n"
        "NeDO_Grip 演示双手捏紧、猛拉、丝袜抽丝、渔网断线和松手回弹。\n"
        "NeDO_Fitted 用手从弧形模具上提起、撕开两种袜筒。\n"
        "NeDO_Study 为三种样布同时受拉，NeDO_Sleeves 为曲面碰撞。\n"
        "修改参数需要先启用 Flexora，再选中结果，用 N → Flexora → 切回源网格。\n"
        "要尝试 1.3 版功能，在源网格上调整参数后重新烘焙。\n"
    ).encode("utf-8-sig")
    archive = DIST / f"Flexora-Samples-{version}.zip"
    write_zip(archive, items)
    return archive


def fiber_archive(version):
    """Keep detailed strand caches separate so the original five examples stay small."""
    return _advanced_archive(version, FIBER_DEMO, FIBER_IMAGES, "Fibers")


def _advanced_archive(version, stem, images, tag):
    folder = DIST / stem
    if not (folder / f"{stem}.blend").is_file():
        return []
    cache = folder / "NeDO_Cache"
    takes = list(cache.glob("take_*"))
    required = ("cloth.pc2", "fibers.pc2", "job.json", "result.json", "topology.npz")
    if len(takes) != 2 or any(not (take / name).is_file() for take in takes for name in required):
        raise ValueError(f"Expected two complete fiber bakes in {cache}")
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix in {".blend", ".png"}]
    files.extend(p for p in cache.rglob("*") if p.is_file() and p.suffix in {".json", ".npz", ".pc2"})
    if stem == SPATIAL_DEMO:
        for take in takes:
            report = json.loads((take / "result.json").read_text(encoding="utf-8"))
            if not report.get("fiber_collision") or not report.get("fibers", {}).get("geometry"):
                raise ValueError(f"Missing independent trajectories in {take}")
    archive = DIST / f"Flexora-{tag}-{version}.zip"
    write_zip(archive, {p.relative_to(DIST).as_posix(): p.read_bytes() for p in files})
    return [archive] + [folder / name for name in images if (folder / name).is_file()]


def layer_archive(version):
    """Keep a single group manifest and the two complete child PC2 sets."""
    folder = DIST / LAYER_DEMO
    project = folder / f"{LAYER_DEMO}.blend"
    if not project.is_file():
        return []
    takes = list((folder/"NeDO_Cache").glob("take_*"))
    if len(takes) != 1:
        raise ValueError("Expected exactly one joint bake")
    group = takes[0]
    objects = json.loads((group/"job.json").read_text(encoding="utf-8"))["objects"]
    result = json.loads((group/"result.json").read_text(encoding="utf-8"))
    if objects != result["objects"] or len(objects) != 2 or result["cross_object_contacts"] <= 0:
        raise ValueError("Incomplete joint contacts")
    files = [project, group/"job.json", group/"result.json"]
    images = [folder / name for name in LAYER_IMAGES]
    for i in range(len(objects)):
        take = group/f"object_{i:04d}"
        report = json.loads((take/"result.json").read_text(encoding="utf-8"))
        info = report["fiber_collision"]
        if (report["joint_bake"]["objects"] != objects or report["joint_bake"]["index"] != i
                or info["cross_object_contacts"] != result["cross_object_contacts"]
                or not info["independent_breaks"] or info["broken_plies"] < 1):
            raise ValueError(f"Invalid group or missing ply failure in {take}")
        files.extend(take/name for name in ("job.json", "result.json", "topology.npz", "cloth.pc2", "fibers.pc2"))
    archive = DIST / f"Flexora-Layers-{version}.zip"
    write_zip(archive, {p.relative_to(DIST).as_posix(): p.read_bytes() for p in files+images})
    return [archive, *images]


def film_metadata(name):
    """Read actual fracture times. The first topology update may have no cuts."""
    if name in {FIBER_DEMO, SPATIAL_DEMO, LAYER_DEMO}:
        movie, frame, fabrics = name + ".mp4", 21, ("STOCKING", "FISHNET")
    else:
        movie, frame, fabrics = DEMOS[name]
    events, stats, phases, seen = [], {}, set(), set()
    pattern = "take_*/object_*/result.json" if name == LAYER_DEMO else "take_*/result.json"
    for path in sorted((DIST / name / "NeDO_Cache").glob(pattern)):
        report = json.loads(path.read_text(encoding="utf-8"))
        fabric = report["fabric"]
        onset = next((int(e["frame"]) for e in report["events"] if e["cuts"]), 0)
        if (fabric not in fabrics or fabric in seen or not 1 <= onset <= 48
                or report["frames"] != 48 or report["start"] != 1):
            raise ValueError(f"Unexpected sample results in {path}")
        seen.add(fabric)
        events.append(dict(fabric=fabric, frame=onset))
        if name == LAYER_DEMO:
            first = report["fiber_collision"]["first_ply_break"]
            if not first or not 1 <= first <= onset:
                raise ValueError(f"Unexpected fracture order in {path}")
            if first < onset:
                events.append(dict(action=fabric+"_PLY", frame=first))
        if name in {FIBER_DEMO, SPATIAL_DEMO, LAYER_DEMO} and not (report.get("fibers") or {}).get("geometry"):
            raise ValueError(f"Expected a multi-strand cache in {path}")
        if name in {"NeDO_Stitches", "NeDO_Grip", "NeDO_Fitted", FIBER_DEMO, SPATIAL_DEMO, LAYER_DEMO}:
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
    version = {LAYER_DEMO: "1.5", SPATIAL_DEMO: "1.4", FIBER_DEMO: "1.3", "NeDO_Stitches": "1.2", "NeDO_Grip": "1.1", "NeDO_Fitted": "1.1"}.get(name, "1.0")
    clip = dict(src=movie, frame=frame, poster=f"{name}/{name}.png", events=events, version=version)
    if name == LAYER_DEMO:
        clip["aspect"] = "5 / 4"
    return clip, stats


def milliseconds(times):
    value = Decimal(str(statistics.median(times)))
    return str(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def fiber_benchmarks():
    """Keep current solver timings separate from the five legacy films."""
    report = json.loads((DIST / "benchmarks_fibers.json").read_text(encoding="utf-8"))
    repeats = int(report["repeats"])
    if (not report.get("fiber_comparison") or repeats < 1 or report["frames"] != 48
            or report["first_measured_frame"] != 3):
        raise ValueError("Run benchmark_stitches.py with --dense --fibers before publishing")
    rows = []
    for fabric, detail, title in (("STOCKING", 1, "丝袜 · 1 针"), ("STOCKING", 2, "丝袜 · 2 针"),
                                  ("FISHNET", 1, "渔网")):
        cells = [title]
        for swept, count in ((False, 0), (True, 0), (True, 4), (True, 8)):
            times = [row["mean_ms"] for row in report["samples"] if row["quality"] == "BALANCED"
                     and row["grip"] and row["finger_collision"] and row["fabric"] == fabric
                     and row["stitch_detail"] == detail and row["swept_contact"] == swept
                     and (row["fiber_count"] if row["microfibers"] else 0) == count]
            if len(times) != repeats:
                raise ValueError(f"Incomplete fiber benchmark for {fabric} detail={detail}, sweep={swept}, n={count}")
            cells.append(milliseconds(times))
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    note = "每组运行一次" if repeats == 1 else f"每组运行 {repeats} 次，取各次均值的中位数"
    return "".join(rows), f'{escape(report["gpu"])}，{note}。'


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
            cells.append(milliseconds(times))
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return "".join(rows)


def spatial_summary():
    """Bind the guide's measurements to the actual material trajectories."""
    contact = json.loads((DIST / "spatial_contact.json").read_text("utf-8"))
    hands = json.loads((DIST / "spatial_fingers.json").read_text("utf-8"))
    samples = {row["take"]: row for row in contact["caches"]}
    fingers = {row["take"]: row for row in hands["samples"]}
    takes = list((DIST / SPATIAL_DEMO / "NeDO_Cache").glob("take_*"))
    names = {p.name for p in takes}
    if len(names) != 2 or names != set(samples) or names != set(fingers):
        raise ValueError("Re-test the current spatial demo caches before distributing the reports")
    total = overlaps = penetrations = 0
    for path in takes:
        data = samples[path.name]
        test = fingers[path.name]
        segments = data["frames"] * data["segments"]
        with (path / "fibers.pc2").open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if (data["frames"] != 48 or data["lanes"] != 4 or data["sha256"] != digest
                or segments != test["fiber_segment_frames"] or test["fabric"] != data["fabric"]):
            raise ValueError(f"Mismatched spatial validation for {path}")
        total += segments
        overlaps += data["segment_frames_overlapping"]
        penetrations += test["fiber_inside"]
    sweeps = contact.get("sweeps", [])
    if not sweeps or any(item["pairs"] != item["uncorrected"] or item["remaining"]
                         or item["pairs"] != item["detected"] or item["overlapping_endpoints"] for item in sweeps):
        raise ValueError("Re-run the continuous contact checks with --sweeps")
    pairs = sum(item["pairs"] for item in sweeps)
    return (f"两块样布各 48 个整帧，计入各股半径，累计检查 {total:,} 条分股线段。"
            f"股间重叠 {overlaps:,} 条，穿入指节胶囊 {penetrations:,} 条。整帧检查不含子帧插值。"
            f"另测 {pairs:,} 对高速穿越轨迹，修正后未检出轴线相交。")


def spatial_benchmarks():
    report = json.loads((DIST / "benchmarks_spatial.json").read_text(encoding="utf-8"))
    repeats = int(report["repeats"])
    if (not report.get("spatial_comparison") or repeats < 1 or report["frames"] != 48
            or report["first_measured_frame"] != 3):
        raise ValueError("Run benchmark_stitches.py with --spatial before publishing")
    rows = []
    for fabric, detail, label in (("STOCKING", 1, "丝袜 · 1 针"), ("STOCKING", 2, "丝袜 · 2 针"),
                                   ("FISHNET", 1, "渔网")):
        cells = [label]
        for count in (4, 8):
            for enabled in (False, True):
                times = [item["mean_ms"] for item in report["samples"]
                         if item["fabric"] == fabric and item["stitch_detail"] == detail
                         and item["finger_collision"] and item["swept_contact"] and item["grip"]
                         and item["quality"] == "BALANCED" and item["microfibers"]
                         and item["fiber_count"] == count and item["spatial"] == enabled]
                if len(times) != repeats:
                    raise ValueError(f"Incomplete spatial benchmark for {fabric}, {detail}, {count}, {enabled}")
                cells.append(milliseconds(times))
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return "".join(rows), escape(report["gpu"]), str(repeats)


def layer_summary():
    """Tie public clearance claims to the specific files shipped with this guide."""
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    group, = (DIST/LAYER_DEMO/"NeDO_Cache").glob("take_*")
    contact = read(DIST/"joint_contact.json")
    tests = contact["sweeps"]
    audit, = contact["groups"]
    root = read(group/"result.json")
    caches = {item["take"]: item for item in contact["caches"]}
    capsule = {item["take"]: item for item in read(DIST/"joint_fingers.json")["samples"]}
    objects = [group/f"object_{i:04d}" for i in range(2)]
    if (root["objects"] != audit["objects"] or audit["overlaps"] or audit["frames"] != 48
            or not audit["within_15pct"] or len(tests) != 6 or len(caches) != 2 or len(capsule) != 2
            or any(t["pairs"] <= 0 or t["pairs"] != t["uncorrected"] or t["pairs"] != t["detected"]
                   or t["remaining"] or t["overlapping_endpoints"] for t in tests)):
        raise ValueError("Joint garment or swept contact audit failed")
    for obj in objects:
        row = caches[obj.name]
        digits = capsule[obj.name]
        result = read(obj/"result.json")
        with (obj/"fibers.pc2").open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if (row["sha256"] != digest or row["segment_frames_overlapping"] or digits["fiber_inside"]
                or digits["fabric"] != row["fabric"] or result["fabric"] != row["fabric"]
                or result["fiber_collision"]["clearance_budget_hits"] or row["frames"] != 48
                or row["lanes"] != 4 or digits["frames"] != 48 or digits["capsules"] == 0
                or digits["fiber_segment_frames"] != row["segments"] * row["frames"]):
            raise ValueError(f"Joint validation does not match {obj}")
    trace, = (row["ply_trace"] for row in caches.values() if row["fabric"] == "FISHNET")
    if (not trace or trace["frames"] != [15, 16, 17]
            or trace["break_frames"] != [17, 17, 17, 16]):
        raise ValueError("Missing staggered fishnet failure")
    rows = []
    for frame, gaps in zip(trace["frames"], trace["gaps_mm"], strict=True):
        cells = "".join(f'<td>{value:.2f}</td>' if frame >= birth else '<td>相连</td>'
                        for value, birth in zip(gaps, trace["break_frames"], strict=True))
        rows.append(f'<tr><td><button type="button" data-layer-frame="{int(frame)}">'
                    f'{int(frame)} 帧 ↗</button></td>{cells}</tr>')
    summary = (f'48 帧共记录 {root["cross_object_contacts"]:,} 次跨物体接触，'
               f'独立检查未发现整帧股间重叠或分股穿入指节胶囊。子帧和其他动作需单独复查。')
    return summary, str(int(trace["bond"])), "".join(rows)


def layer_benchmarks():
    def load(name):
        return json.loads((DIST/name).read_text(encoding="utf-8"))
    legacy = load("benchmarks_14_control.json")
    current = load("benchmarks_breaks.json")
    matched = ("gpu", "revision", "frames", "fps", "python", "blender", "torch", "warp", "triton",
               "numpy", "first_measured_frame", "repeats")
    if (not current["independent_comparison"] or not legacy["spatial_comparison"]
            or current["repeats"] < 3 or current["first_measured_frame"] != 3 or current["frames"] != 48
            or any(legacy[k] != current[k] for k in matched)):
        raise ValueError("Incompatible Flexora performance measurements")
    rows = []
    for fabric, density, label in (("FISHNET", 1, "渔网"), ("STOCKING", 1, "丝袜"),
                                   ("STOCKING", 2, "丝袜 · 2 针")):
        for plies in (4, 8):
            times = []
            for run, breaks in ((legacy, False), (current, False), (current, True)):
                data = [x for x in run["samples"] if x["fabric"] == fabric and x["fiber_count"] == plies
                        and x["stitch_detail"] == density and x["spatial"] and x["quality"] == "BALANCED"
                        and x.get("fiber_breaks", False) == breaks]
                if (sorted(x["run"] for x in data) != list(range(1, run["repeats"]+1))
                        or any(x["fiber_iterations"] != 3 or not x["grip"] or not x["swept_contact"]
                               or not x["finger_collision"] for x in data)):
                    raise ValueError(f"Missing timing for {fabric}/{density}/{plies}")
                times.append(milliseconds([x["mean_ms"] for x in data]))
            cells = [label, str(plies), *times]
            rows.append("<tr>"+"".join(f"<td>{s}</td>" for s in cells)+"</tr>")
    return "".join(rows)


def check_bake_reports(builds):
    repeat = json.loads((VALIDATION/"repeatability.json").read_text(encoding="utf-8"))
    if (repeat.get("packages") != builds or len(repeat["samples"]) != 2
            or {s["fabric"] for s in repeat["samples"]} != {"STOCKING", "FISHNET"}):
        raise ValueError("Repeatability report does not match both installation packages")
    for sample in repeat["samples"]:
        records = sample["runs"]
        fingerprint = [{k: v for k, v in r.items() if k != "package"} for r in records]
        if (not sample["equal"] or len(records) != repeat["repeats"]
                or {r["package"] for r in records} != set(builds)
                or any(row != fingerprint[0] for row in fingerprint[1:])
                or sample["audit"]["segment_frames_overlapping"]
                or sample["audit"]["sha256"] != records[0]["cache"]["fibers.pc2"]):
            raise ValueError("Inconsistent independent bake evidence")
    stress = json.loads((VALIDATION/"breaks_stress.json").read_text(encoding="utf-8"))
    modes = {(s["settings"]["fabric"], s["support"]) for s in stress["samples"]}
    expected = {("FISHNET", "top"), ("FISHNET", "top_bottom"), ("STOCKING", "top_bottom")}
    if modes != expected or any(
        s["cache"]["lanes"] != 8 or s["cache"]["segment_frames_overlapping"]
        or not s["stats"]["independent_breaks"] or s["cache"]["frames"] != 48
        for s in stress["samples"]
    ):
        raise ValueError("Incomplete or overlapping eight-ply bakes")


def make_guide(version, fiber_files=(), contact=False, spatial_files=(), layer_files=()):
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
    labels = ["逐针手撕", "双手撕扯", "手撕袜筒", "样布拉伸", "曲面碰撞"]
    if fiber_files and (DIST / FIBER_MOVIE).is_file():
        films.insert(0, film_metadata(FIBER_DEMO)[0])
        labels.insert(0, "轴向滑移")
    if spatial_files and (DIST / SPATIAL_MOVIE).is_file():
        films.insert(0, film_metadata(SPATIAL_DEMO)[0])
        labels.insert(0, "全空间碰撞")
    if layer_files:
        films.insert(0, film_metadata(LAYER_DEMO)[0])
        labels.insert(0, "双层手撕")
    tabs = [f'<button type="button" data-film="{i}" aria-pressed="{str(i == 0).lower()}">{label}</button>'
            for i, label in enumerate(labels)]
    html = template.replace("{{VERSION}}", version).replace("{{FILMS}}", json.dumps(films))
    html = html.replace("{{FILM_TABS}}", "\n      ".join(tabs))
    html = html.replace("{{INITIAL_VIDEO}}", films[0]["src"]).replace("{{INITIAL_RELEASE}}", films[0]["version"])
    for assets, captions, prefix in ((fiber_files, FIBER_IMAGES, "FIBER"),
                                     (spatial_files, SPATIAL_IMAGES, "SPATIAL"),
                                     (layer_files, LAYER_IMAGES, "LAYERS")):
        if not assets:
            html = re.sub(f"<!-- {prefix}_DEMO -->.*?<!-- /{prefix}_DEMO -->", "", html, flags=re.S)
            continue
        gallery = []
        for photo in assets[1:]:
            link = photo.relative_to(DIST).as_posix()
            label = captions[photo.name]
            gallery.append(f'<a href="{link}" target="_blank" rel="noopener">'
                           f'<img src="{link}" alt="{label}"><span>{label} ↗</span></a>')
        if prefix == "LAYERS":
            html = html.replace("{{LAYERS_CLOSEUPS}}", "".join(gallery[3:]))
            gallery = gallery[:3]
        html = html.replace("{{" + prefix + "_PHOTOS}}", "".join(gallery))
    if layer_files:
        summary, bond, gaps = layer_summary()
        html = html.replace("{{LAYERS_CONTACT}}", summary)
        html = html.replace("{{LAYERS_BOND}}", bond).replace("{{LAYERS_GAPS}}", gaps)
        html = html.replace("{{LAYERS_BENCHMARKS}}", layer_benchmarks())
    if spatial_files:
        html = html.replace("{{SPATIAL_CONTACT}}", spatial_summary())
        table, device, repeats = spatial_benchmarks()
        html = html.replace("{{SPATIAL_BENCHMARKS}}", table)
        html = html.replace("{{SPATIAL_DEVICE}}", device).replace("{{SPATIAL_RUNS}}", repeats)
    html = html.replace("{{FIBER_CONTACT}}", '<a href="fiber_contact.json">查看整帧节点和线段检查</a>' if contact else "")
    table, note = fiber_benchmarks()
    html = html.replace("{{FIBER_BENCHMARKS}}", table).replace("{{FIBER_DEVICE}}", note)
    html = html.replace("{{CONTACT_DETAIL}}", "".join(detail))
    html = html.replace("{{STITCH_BENCHMARKS}}", stitch_benchmarks())
    html = html.replace("{{STITCH_TIMINGS}}", "".join(timings["NeDO_Stitches"]))
    html = html.replace("{{GRIP_TIMINGS}}", "".join(timings["NeDO_Grip"]))
    out = DIST / "Flexora.html"
    out.write_text(html.replace("{{PERFORMANCE}}", "".join(rows)), encoding="utf-8", newline="\r\n")
    return out


def package_text(path, *, crlf=False):
    """Preserve the tested ZIP bytes regardless of the checkout's Git line endings."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return data.replace(b"\n", b"\r\n") if crlf else data


def offline_readme(data, version, *, samples=False):
    """Link to the extracted bundle's files, including legacy public download links."""
    downloads = f"https://github.com/recode2025/Flexora/releases/download/v{version}/".encode()
    for prefix in (downloads, b"assets/", b"docs/validation/", b"validation/", b"../dist/", b"dist/"):
        data = data.replace(b"](" + prefix, b"](")
    if samples:
        # The historical downloads in the source guide retain their release
        # numbers. Only a rebuilt bundle gets new names for its local archives.
        data = re.sub(rb"(Flexora-(?:(?:Samples|Layers|Fibers|Spatial)-)?)\d+\.\d+\.\d+(?=(?:-Bundle)?\.zip)",
                      lambda m: m[1] + version.encode("ascii"), data)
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
    # The standalone installer and both add-on formats share one set of pins.
    modules["setup_runtime.py"] = package_text(ROOT / "setup_runtime.py")
    legacy_info = ast.literal_eval(next(node.value for node in ast.parse(modules["__init__.py"]).body
                                       if isinstance(node, ast.Assign) and
                                       getattr(node.targets[0], "id", "") == "bl_info"))
    if legacy_info["version"] != tuple(map(int, version.split("."))):
        raise ValueError("Legacy and extension metadata versions differ")
    modules["LICENSE"] = package_text(SOURCE / "LICENSE", crlf=True)
    modules["NOTICE.md"] = package_text(SOURCE / "NOTICE.md")
    # The three modified engine files were tested with LF, the other upstream files with CRLF.
    local_changes = {"nedo/nn/fused.py", "nedo/energy/kernels.py", "nedo/energy/physical.py"}
    for path in (ROOT / "nedo").rglob("*.py"):
        if "train" not in path.relative_to(ROOT).parts:
            relative = path.relative_to(ROOT).as_posix()
            modules["engine/" + relative] = package_text(path, crlf=relative not in local_changes)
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
    setup.write_bytes(modules[setup.name])
    paths = [extension, legacy, setup]
    if args.samples:
        paths.append(sample_archive(version))
        fiber_files = fiber_archive(version)
        paths.extend(fiber_files)
        spatial_files = _advanced_archive(version, SPATIAL_DEMO, SPATIAL_IMAGES, "Spatial")
        paths.extend(spatial_files)
        layer_files = layer_archive(version)
        paths.extend(layer_files)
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
            files += ["benchmarks_stitches.json", "finger_contact.json", "benchmarks_fibers.json"]
            if (VALIDATION / "fiber_contact.json").is_file():
                files.append("fiber_contact.json")
            if layer_files:
                for name in LAYER_REPORTS:
                    if not (VALIDATION/name).is_file():
                        raise ValueError(f"Missing layer validation report {name}")
                    files.append(name)
                check_bake_reports(builds)
            if spatial_files:
                for name in ("benchmarks_spatial.json", "spatial_contact.json", "spatial_fingers.json",
                             "spatial_stress.json"):
                    if not (VALIDATION / name).is_file():
                        raise ValueError(f"Missing spatial validation report {name}")
                    files.append(name)
    for filename in files:
        src = ROOT / "docs" / "offline_zh.md" if filename == "README_zh.md" else VALIDATION / filename
        if src.exists():
            data = package_text(src, crlf=filename.endswith(".json"))
            if filename.endswith(".md"):
                data = offline_readme(data, version, samples=args.samples)
                if args.samples and not layer_files:
                    data = data.replace(b"Flexora_Layers/Flexora_Layers.png", b"Flexora_Spatial/Flexora_Spatial.png")
                if args.samples and DIST / SPATIAL_DEMO / (SPATIAL_DEMO + ".png") not in paths:
                    data = data.replace(b"Flexora_Spatial/Flexora_Spatial.png", b"NeDO_Stitches/NeDO_Stitches.png")
            dst = DIST / filename
            dst.write_bytes(data)
            paths.append(dst)
    if args.samples and "benchmarks.json" in files and sum(p.suffix == ".mp4" for p in paths) == len(DEMOS):
        if fiber_files and (DIST / FIBER_MOVIE).is_file():
            paths.append(DIST / FIBER_MOVIE)
        if spatial_files and (DIST / SPATIAL_MOVIE).is_file():
            paths.append(DIST / SPATIAL_MOVIE)
        if layer_files:
            paths.append(DIST / LAYER_MOVIE)
        paths.append(make_guide(version, fiber_files, "fiber_contact.json" in files, spatial_files, layer_files))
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
        # Keep nested asset checksums inside the bundle. Only standalone downloads go on GitHub.
        downloads = [bundle, *(p for p in paths if p.suffix in {".zip", ".py", ".mp4"})]
        sums = "".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in downloads)
    (DIST / "SHA256SUMS.txt").write_text(sums, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
