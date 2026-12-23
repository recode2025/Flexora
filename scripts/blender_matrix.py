"""Validate packaged add-ons with real Blender binaries and isolated user profiles."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

if __package__:
    from . import portable_blender
else:
    import portable_blender


ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "nedo_cloth/blender_manifest.toml").read_text(encoding="utf-8"))["version"]


def call(cmd, env, timeout=300, hidden=False):
    startup = None
    if os.name == "nt" and hidden:
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
    run = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         timeout=timeout, startupinfo=startup)
    text = run.stdout.decode("utf-8", errors="replace")
    if run.returncode or "EXCEPTION_ACCESS_VIOLATION" in text or "FATAL_ERROR" in text:
        raise RuntimeError(text[-4500:])
    return text


def test(executable, folder, gpu, demos, ui=False, precision=False, joint=False):
    env = os.environ.copy()
    for key, part in (("BLENDER_USER_CONFIG", "config"), ("BLENDER_USER_SCRIPTS", "scripts"),
                      ("BLENDER_USER_EXTENSIONS", "extensions"), ("BLENDER_USER_DATAFILES", "datafiles"),
                      ("BLENDER_USER_RESOURCES", "user")):
        dest = folder / part
        dest.mkdir(parents=True, exist_ok=True)
        env[key] = str(dest)
    (folder / "scripts" / "addons").mkdir(exist_ok=True)
    env["PYTHONUTF8"] = "1"
    version = re.search(r"Blender (\d+)\.(\d+)", call([executable, "--version"], env))
    if not version:
        raise ValueError("Could not detect Blender version")
    major, minor = map(int, version.groups())
    modern = (major, minor) >= (4, 2)
    package = ROOT / "dist" / f"nedo_cloth-{VERSION}{'' if modern else '-legacy'}.zip"
    package_hash = sha256(package.read_bytes()).hexdigest()
    base = [executable, "--background", "--factory-startup", "-noaudio"]
    if modern:
        call(base + ["--command", "extension", "validate", str(package)], env)
        call(base + ["--command", "extension", "install-file", "-r", "user_default",
                     "--no-prefs", str(package)], env)
    args = ["--python-exit-code", "1", "--python", str(ROOT / "tests/blender_smoke.py"), "--",
            "--work", str(folder), "--package", str(package)]
    for filename in demos:
        args.extend(["--demo", str(filename.resolve())])
    if gpu or precision:
        args.append("--gpu")
    if precision:
        args.append("--precision")
    if joint:
        args.append("--joint")
    result = call(base + args, env, timeout=1200)
    for line in result.splitlines():
        if line.startswith("NEDO_MATRIX_PASS "):
            summary = json.loads(line.split(" ", 1)[1])
            summary["package"] = package.name
            if sha256(package.read_bytes()).hexdigest() != package_hash:
                raise RuntimeError(f"Package changed while testing {package}. Re-run with the final ZIP.")
            summary["sha256"] = package_hash
            if ui:
                work = folder / "ui"
                work.mkdir()
                env.update(TEMP=str(work), TMP=str(work), TMPDIR=str(work))
                text = call([executable, "--factory-startup", "-noaudio", "--python-exit-code",
                             "1", "--python", str(ROOT / "tests/blender_modal.py"), "--",
                             str(work), "--installed"], env, timeout=240, hidden=True)
                if "NEDO_MODAL_PASS" not in text or not (work / "ui-pass.txt").exists():
                    raise RuntimeError(text[-4000:])
                summary["ui_cancel_and_rebake"] = True
            return summary
    raise RuntimeError(result[-5000:])


def installed_blenders():
    """Use explicit environment paths, the system installation and PATH."""
    paths = [s for s in os.environ.get("BLENDER_BINARIES", "").split(os.pathsep) if s]
    if os.name == "nt":
        base = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Blender Foundation"
        paths.extend(map(str, sorted(base.glob("Blender */blender.exe"))))
    elif sys.platform == "darwin":
        paths.extend(map(str, sorted(Path("/Applications").glob("Blender*.app/Contents/MacOS/Blender"))))
    system = shutil.which("blender")
    if system:
        paths.append(system)
    return list(dict.fromkeys(paths))


def combine(paths):
    """Combine batches from the same packages, retaining per-build evidence."""
    rows, seen = [], set()
    packages = {}
    for path in paths:
        batch = json.loads(path.read_text(encoding="utf-8"))
        if batch["build"] != VERSION or batch["errors"] or not batch["results"]:
            raise ValueError(f"Incomplete or stale Blender validation: {path}")
        for row in batch["results"]:
            key = (row["version"], row["build"])
            if key in seen:
                raise ValueError(f"Duplicate Blender build {key}")
            seen.add(key)
            name = row["package"]
            if name not in (f"nedo_cloth-{VERSION}.zip", f"nedo_cloth-{VERSION}-legacy.zip"):
                raise ValueError(f"Unexpected package {name}")
            if name not in packages:
                packages[name] = sha256((ROOT/"dist"/name).read_bytes()).hexdigest()
            if row["sha256"] != packages[name]:
                raise ValueError(f"Recheck {key} with the current {name}")
            rows.append(row)
    rows.sort(key=lambda row: tuple(map(int, row["version"].split()[0].split("."))))
    joint = [r["joint_rebake"] for r in rows if "joint_rebake" in r]
    summary = dict(builds=len(rows), gpu_single=sum(len(r["cases"]) for r in rows if r["gpu"]),
                   gpu_joint=2*len(joint), replayed_projects=sum(len(r["samples"]) for r in rows),
                   cancel_and_rebake=sum(bool(r.get("ui_cancel_and_rebake")) for r in rows))
    if len(joint) > 1:
        summary["joint_caches_match_across_builds"] = all(r["hashes"] == joint[0]["hashes"] for r in joint)
        summary["joint_counts_match_across_builds"] = all(
            (r["breaks"], r["contacts"]) == (joint[0]["breaks"], joint[0]["contacts"]) for r in joint)
    return dict(build=VERSION, summary=summary, results=rows, errors=[])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blenders", nargs="*", help="Blender executables. Default: all detected installations")
    parser.add_argument("--portable", action="append", choices=["all", *portable_blender.releases()],
                        help="Also test an official Windows x64 release (downloads the pinned ZIP)")
    parser.add_argument("--archive-dir", type=Path, default=ROOT / ".cache" / "blenders",
                        help="Directory to cache or reuse portable ZIP archives")
    parser.add_argument("--samples", action="store_true", help="Also reopen all portable sample projects")
    parser.add_argument("--gpu", action="store_true", help="Real CUDA bakes instead of fixture playback")
    parser.add_argument("--precision", action="store_true",
                        help="Bake only the two finger-contact cases (stitched hosiery and fishnet). Implies --gpu")
    parser.add_argument("--joint", action="store_true",
                        help="Bake a pair twice with the active garment swapped and compare all PC2 bytes")
    parser.add_argument("--ui", action="store_true",
                        help="Also test interactive cancel and rebake (requires CUDA and a display)")
    parser.add_argument("--report", type=Path, default=ROOT / "dist" / "matrix.json")
    parser.add_argument("--merge", type=Path, nargs="+",
                        help="Combine completed batches for the current ZIPs and compare joint cache hashes")
    args = parser.parse_args()
    if args.merge:
        if any((args.blenders, args.portable, args.gpu, args.samples, args.joint, args.precision, args.ui)):
            parser.error("--merge only needs the input reports and --report")
        data = combine(args.merge)
        args.report.parent.mkdir(exist_ok=True, parents=True)
        args.report.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        print(json.dumps(data["summary"]))
        return
    results, errors = [], []
    binaries = args.blenders if args.portable else (args.blenders or installed_blenders())
    portable = args.portable or []
    if "all" in portable:
        portable = list(portable_blender.releases())
    cases = [(exe, None) for exe in binaries] + [(None, v) for v in dict.fromkeys(portable)]
    if not cases:
        parser.error("Specify at least one Blender executable or set BLENDER_BINARIES")
    demos = [ROOT / "dist" / name / (name + ".blend")
             for name in ("NeDO_Study", "NeDO_Sleeves", "NeDO_Grip", "NeDO_Fitted",
                          "NeDO_Stitches")] if args.samples else []
    for stem in ("Flexora_Fibers", "Flexora_Spatial", "Flexora_Layers"):
        fibers = ROOT / "dist" / stem / (stem + ".blend")
        if args.samples and fibers.is_file():
            demos.append(fibers)
    for exe, release in cases:
        print("Testing", exe or release, flush=True)
        try:
            with tempfile.TemporaryDirectory(prefix="nedo_matrix_") as folder:
                if release:
                    exe = portable_blender.extract(release, Path(folder), args.archive_dir)
                report = test(exe, Path(folder), args.gpu, demos, args.ui, args.precision, args.joint)
            results.append(report)
            print("PASS", report["version"], report["cases"], flush=True)
        except Exception as exc:
            errors.append(str(exc))
            print("FAIL", str(exc), flush=True)
    args.report.parent.mkdir(exist_ok=True, parents=True)
    args.report.write_text(json.dumps({"build": VERSION, "results": results, "errors": errors},
                                      ensure_ascii=False, indent=2), encoding="utf-8")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
