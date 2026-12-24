"""Create one NeDO runtime shared by Blender versions. Run with system Python 3.12-3.14."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile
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
        if sys.maxsize <= 2**32 or not (3, 12) <= sys.version_info[:2] <= (3, 14):
            raise SystemExit("Use Python 3.12, 3.13 or 3.14 (64 bit), independent of Blender.")
        private = (runtime == BASE / "runtime-v1" and (runtime / ".nedo-runtime-v1").is_file()
                   and Path(sys.executable).parent.parent == runtime / ".flexora")
        allowed = {".nedo-runtime-v1", ".flexora"} if private else {".nedo-runtime-v1"}
        if (runtime.exists() and not (runtime / "pyvenv.cfg").is_file()
                and any(item.name not in allowed for item in runtime.iterdir())):
            raise SystemExit("Use an empty directory or a dedicated Python virtual environment.")
        # A failed first install may have created a launcher before bootstrapping pip.
        # Refresh the private venv without clearing installed packages on a retry.
        if private or not exe.is_file():
            print("正在创建独立计算环境", flush=True)
            venv.EnvBuilder(with_pip=True).create(runtime)
        # Never let an invalid venv redirect the installation to the base interpreter.
        subprocess.run([str(exe), "-I", "-B", "-c",
                        "import sys, pathlib; "
                        "sys.exit(0 if sys.prefix != sys.base_prefix and "
                        "pathlib.Path(sys.prefix).samefile(sys.argv[1]) else 'Invalid NeDO venv')",
                        str(runtime)], check=True)
        # Our private CPython ships pip with machine-readable download progress.
        # Older manually selected interpreters may lack this option.
        pip = [str(exe), "-I", "-m", "pip", "install", "--disable-pip-version-check",
               "--only-binary=:all:", "--timeout", "120", "--no-input", "--progress-bar", "raw" if private else "off"]
        print("正在安装 PyTorch CUDA 13", flush=True)
        subprocess.run(pip + ["torch==2.14.1+cu130", "--extra-index-url",
                              "https://download.pytorch.org/whl/cu130"], check=True)
        print("正在安装 NeDO 依赖", flush=True)
        subprocess.run(pip + REQUIREMENTS, check=True)
    if not exe.is_file():
        raise SystemExit(f"Missing {exe}")
    # CUDA + Triton are needed in the worker only. Do not modify Blender Python.
    print("正在检查计算环境与 CUDA", flush=True)
    bundled = (ROOT / "runtime_manager.py").is_file()
    probe = ROOT / "worker.py" if bundled else ROOT / "nedo_cloth" / "worker.py"
    if bundled or probe.is_file():
        result = subprocess.run([str(exe), "-I", "-B", "-X", "utf8", str(probe), "--probe"],
                                stdout=subprocess.PIPE)
        print(result.stdout.decode("utf-8", errors="replace"), end="", flush=True)
        if result.returncode or b"NEDO_READY" not in result.stdout.splitlines():
            raise SystemExit("NeDO 检测失败，请检查安装日志和 NVIDIA 驱动")
    else:
        subprocess.run([str(exe), "-I", "-c",
                        "import torch, triton, warp, numpy, scipy, yaml, trimesh; warp.init(); "
                        "print(torch.cuda.get_device_name(), torch.ones(1,device='cuda'))"], check=True)
    if not args.no_register:
        BASE.mkdir(parents=True, exist_ok=True)
        marker = BASE / "python-v1.txt"
        with tempfile.NamedTemporaryFile(dir=BASE, delete=False) as stream:
            stream.write(str(exe).encode("utf-8"))
        Path(stream.name).replace(marker)
        print(f"Registered for NeDO Cloth: {marker}")
    print(f"NeDO Python: {exe}")


if __name__ == "__main__":
    main()
