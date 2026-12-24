"""Isolated entry point. Run with the dedicated Python interpreter and -I."""
import argparse
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback

ADDON = Path(__file__).resolve().parent
ENGINE = ADDON / "engine" if (ADDON / "engine" / "nedo").is_dir() else ADDON.parent
# Never import modules from the blend file's directory or from the job folder.
sys.path[:0] = [str(ADDON), str(ENGINE)]
os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")


def watch_parent():
    """Exit on pipe closure, even while loading CUDA or compiling the first step.

    The launcher may be an intermediate process. Reading the raw descriptor
    also avoids a daemon thread holding stdin's buffered lock at normal exit.
    The parent removes transient files after observing process termination.
    """
    descriptor = sys.stdin.fileno()
    if os.name == "nt":
        # Never leave a synchronous read pending during native DLL loading.
        # PyTorch and other extensions may query standard handle attributes.
        import ctypes
        import msvcrt
        from ctypes import wintypes
        pipe = wintypes.HANDLE(msvcrt.get_osfhandle(descriptor))
        peek = ctypes.WinDLL("kernel32").PeekNamedPipe
        peek.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                         wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID]
        peek.restype = wintypes.BOOL

    def listen():
        try:
            if os.name == "nt":
                while peek(pipe, None, 0, None, None, None):
                    time.sleep(.05)
            else:
                os.read(descriptor, 1)
        except OSError:
            pass  # A Windows broken pipe also means that the parent left.
        os._exit(2)

    threading.Thread(target=listen, name="NeDO parent", daemon=True).start()


def publish(path, data):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
    # A Windows reader or antivirus may briefly have the destination open.
    for i in range(8):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 7:
                raise
            time.sleep(0.01)


def main():
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--probe", action="store_true")
    args.add_argument("--job", type=Path)
    parser.add_argument("--watch-parent", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.watch_parent and options.job:
        watch_parent()
    folder = options.job.resolve() if options.job else None
    try:
        if options.probe and (sys.maxsize <= 2**32 or not (3, 12) <= sys.version_info[:2] <= (3, 14)):
            raise RuntimeError("需要独立的 64 位 Python 3.12–3.14")
        if folder:
            publish(folder / "progress.json", {"phase": "loading"})
        from runtime.settings import Settings, PROTOCOL
        if folder:
            job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
            if job["protocol"] != PROTOCOL:
                raise ValueError("Blender and worker versions differ")
            objects = job.get("objects")
            if objects is not None:
                if not isinstance(objects, list) or len(objects) < 2 or not all(isinstance(o, str) for o in objects):
                    raise ValueError("Invalid joint bake manifest")
                inputs = []
                for i in range(len(objects)):
                    directory = folder / f"object_{i:04d}"
                    request = json.loads((directory / "job.json").read_text(encoding="utf-8"))
                    if request["protocol"] != PROTOCOL:
                        raise ValueError("Blender and worker versions differ")
                    inputs.append((Settings(**request["settings"]), directory))
                settings = inputs[0][0]
            else:
                settings = Settings(**job["settings"])
        import torch
        import triton
        import warp
        from runtime.engine import load_network, run, run_group
        from runtime.mesh import Mesh
        network = load_network(ENGINE)
        print(f"NeDO / {torch.cuda.get_device_name()} / torch {torch.__version__} / "
              f"Warp {warp.__version__} / Triton {triton.__version__}", flush=True)
        if options.probe:
            print("NEDO_READY", flush=True)
            return 0
        last_report = 0.0

        def progress(frame, cuts, count):
            nonlocal last_report
            if (folder / "cancel").exists():
                raise InterruptedError("Bake cancelled")
            now = time.monotonic()
            if now - last_report > 0.12 or frame == settings.frames:
                publish(folder / "progress.json", dict(phase="solving", frame=frame,
                                                        cuts=cuts, vertices=count))
                last_report = now

        if objects is None:
            result = run(Mesh.load(folder, settings), settings, network, folder, progress)
        else:
            reports = run_group([(Mesh.load(d, cfg), cfg, d) for cfg, d in inputs], network, progress)
            for i, (report, (_, directory)) in enumerate(zip(reports, inputs)):
                report["joint_bake"] = dict(index=i, objects=objects, time_scope="group")
                publish(directory / "result.json", report)
            result = dict(objects=objects, frames=settings.frames, cuts=sum(r["cuts"] for r in reports),
                          broken_plies=sum(r["fiber_collision"]["broken_plies"] for r in reports),
                          cross_object_contacts=reports[0]["fiber_collision"]["cross_object_contacts"],
                          mean_ms=reports[0]["mean_ms"])
        publish(folder / "result.json", result)
        print(f"NEDO_COMPLETE {result['frames']} frames / {result['cuts']} cuts", flush=True)
        return 0
    except Exception as error:
        traceback.print_exc()
        if folder:
            publish(folder / "error.json", dict(reason=f"{type(error).__name__}: {error}"))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
