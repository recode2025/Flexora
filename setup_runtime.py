"""Create one NeDO runtime shared by Blender versions. Run with system Python 3.12-3.14."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parent
BASE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "NeDOCloth"
EXE = "Scripts/python.exe" if os.name == "nt" else "bin/python"
REQUIREMENTS = [
    "numpy==2.5.3", "scipy==1.18.1", "warp-lang==1.18.0", "PyYAML==6.0.3", "trimesh==5.1.1",
]
if os.name == "nt":
    REQUIREMENTS.append("triton-windows==3.9.0.post30")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = ROOT / ".venv" if (ROOT / "nedo" / "model.py").is_file() else BASE / "runtime-v1"
    parser.add_argument("--env", type=Path, default=default, help="NeDO-only virtual environment")
    parser.add_argument("--verify-only", action="store_true", help="Do not install any Python packages")
    parser.add_argument("--no-register", action="store_true", help="Do not write the interpreter path")
    args = parser.parse_args()
    runtime = args.env.expanduser().absolute()
    exe = runtime / EXE
    if not args.verify_only:
        if not (3, 12) <= sys.version_info[:2] <= (3, 14):
            raise SystemExit("Use Python 3.12, 3.13 or 3.14 (64 bit), independent of Blender.")
        if runtime.exists() and any(runtime.iterdir()) and not (runtime / "pyvenv.cfg").is_file():
            raise SystemExit("Use an empty directory or a dedicated Python virtual environment.")
        if not exe.is_file():
            venv.EnvBuilder(with_pip=True).create(runtime)
        pip = [str(exe), "-I", "-m", "pip", "install", "--disable-pip-version-check",
               "--only-binary=:all:", "--timeout", "120"]
        subprocess.run(pip + ["torch==2.14.1+cu130", "--extra-index-url",
                              "https://download.pytorch.org/whl/cu130"], check=True)
        subprocess.run(pip + REQUIREMENTS, check=True)
    if not exe.is_file():
        raise SystemExit(f"Missing {exe}")
    # CUDA + Triton are needed in the worker only. Do not modify Blender Python.
    probe = ROOT / "nedo_cloth" / "worker.py"
    if probe.is_file():
        subprocess.run([str(exe), "-I", "-B", "-X", "utf8", str(probe), "--probe"], check=True)
    else:
        subprocess.run([str(exe), "-I", "-c",
                        "import torch, triton, warp, numpy, scipy, yaml, trimesh; warp.init(); "
                        "print(torch.cuda.get_device_name(), torch.ones(1,device='cuda'))"], check=True)
    if not args.no_register:
        BASE.mkdir(parents=True, exist_ok=True)
        marker = BASE / "python-v1.txt"
        tmp = marker.with_suffix(".tmp")
        tmp.write_text(str(exe), encoding="utf-8")
        tmp.replace(marker)
        print(f"Registered for NeDO Cloth: {marker}")
    print(f"NeDO Python: {exe}")


if __name__ == "__main__":
    main()
