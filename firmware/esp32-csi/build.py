"""Repeat the local Windows ESP-IDF build. Does not access the serial port."""
import os
from pathlib import Path
import subprocess

source = Path(__file__).resolve().parent
root = Path(os.environ["LOCALAPPDATA"]) / "CDPR" / "esp"
tools = root / "tools"
sdk = root / "esp-idf-v5.5.7"
venv = tools / "python_env" / "idf5.5_py3.13_env"
out = root / "build-esp32"
bins = [venv / "Scripts", sdk / "tools", *(
    tools / "tools" / suffix for suffix in [
        "xtensa-esp-elf/esp-14.4.0_20261030/xtensa-esp-elf/bin",
        "esp32ulp-elf/2.38_20240113/esp32ulp-elf/bin",
        "cmake/3.30.2/bin", "ninja/1.12.1"
    ]
)]
for folder in bins:
    if not folder.is_dir():
        raise SystemExit(f"Missing tool directory {folder}. See README.md for a standard IDF build.")
env = dict(os.environ, IDF_PATH=str(sdk), IDF_TOOLS_PATH=str(tools),
           IDF_PYTHON_ENV_PATH=str(venv), IDF_TARGET="esp32", IDF_COMPONENT_MANAGER="0",
           ESP_ROM_ELF_DIR=str(tools / "tools/esp-rom-elfs/20260528"),
           PYTHONUTF8="1", IDF_VERSION="5.5", PYTHONDONTWRITEBYTECODE="1",
           IDF_CCACHE_ENABLE="0", ESP_IDF_VERSION="5.5")
env["PATH"] = os.pathsep.join([str(p) for p in bins] + [os.environ["PATH"]])
out.mkdir(exist_ok=True)
subprocess.run([venv / "Scripts/python.exe", sdk / "tools/idf.py", "-B", out,
                "-D", f"SDKCONFIG={out.as_posix()}/sdkconfig", "build"],
               cwd=source, env=env, check=True)
