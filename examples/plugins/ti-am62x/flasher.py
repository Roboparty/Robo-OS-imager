#!/usr/bin/env python3
"""TI AM62x (AM625) process plugin.

Boots a BeaglePlay / SK-AM62 over USB DFU by downloading the K3 boot chain
(tiboot3.bin -> tispl.bin -> u-boot.img), which leaves U-Boot running on the
board. From there the board can expose eMMC/SD via `ums 0 mmc 0` (then write
with the imager's block-device writer) or `fastboot 0`.

Binaries are resolved in this order:
  1. explicit option (tiboot3 / tispl / uboot fields)
  2. bundled `boot/` directory next to this plugin
  3. auto-extracted from the Armbian image (like mtk-genio does for lk.bin)

SCAFFOLD: DFU alt-setting name and boot sequence must be verified on hardware.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def run(argv):
    emit({"log": "+ " + " ".join(argv)})
    try:
        proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except FileNotFoundError:
        emit({"error": "command not found: " + argv[0]})
        return 127
    for line in (proc.stdout or "").splitlines():
        emit({"log": line})
    return proc.returncode


def plugin_boot_dir() -> Path:
    return Path(__file__).resolve().parent / "boot"


def find_binary(name: str) -> str:
    boot = plugin_boot_dir()
    for cand in (boot / name, boot / "am62x" / name):
        if cand.is_file():
            return str(cand)
    for cand in sorted(boot.glob("*/" + name)):
        return str(cand)
    return ""


def extract_from_image(image_path: Path, names, temp_dir: Path):
    """Best-effort extract K3 boot files from an Armbian .img (7z)."""
    sevenz = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz")
    if not sevenz:
        return {}
    emit({"log": "inspecting image for K3 boot files (tiboot3/tispl/u-boot)..."})
    proc = subprocess.run([sevenz, "l", "-slt", str(image_path)],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                          errors="replace")
    if proc.returncode != 0:
        return {}
    entries = {}
    for line in proc.stdout.splitlines():
        if not line.startswith("Path = "):
            continue
        rel = line[len("Path = "):].strip()
        base = rel.replace("\\", "/").rsplit("/", 1)[-1]
        for n in names:
            if n not in entries and base == n:
                entries[n] = rel
    found = {}
    for n, entry in entries.items():
        emit({"log": f"extracting {entry}..."})
        res = subprocess.run([sevenz, "e", str(image_path), entry, f"-o{temp_dir}", "-y"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        out = temp_dir / n
        if res.returncode == 0 and out.is_file():
            found[n] = str(out)
    return found


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    request = json.loads(raw)
    options = request.get("options") or {}
    command = request.get("cmd")
    tool = options.get("dfu_util") or "dfu-util"

    if command == "detect":
        code = run([tool, "-l"])
        emit({"devices": []})
        emit({"done": True})
        return 0 if code == 0 else 1

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    image = (request.get("image") or "").strip()
    if not image or not os.path.isfile(image):
        emit({"error": "image not found: " + image})
        return 1

    names = ("tiboot3.bin", "tispl.bin", "u-boot.img")
    files = {
        "tiboot3.bin": (options.get("tiboot3") or "").strip() or find_binary("tiboot3.bin"),
        "tispl.bin": (options.get("tispl") or "").strip() or find_binary("tispl.bin"),
        "u-boot.img": (options.get("uboot") or "").strip() or find_binary("u-boot.img"),
    }

    temp_dir = None
    try:
        missing = [n for n in names if not files[n] or not os.path.isfile(files[n])]
        if missing:
            temp_dir = Path(tempfile.mkdtemp(prefix="robo-os-ti-am62x-"))
            got = extract_from_image(Path(image), missing, temp_dir)
            for n, p in got.items():
                files[n] = p

        for n in names:
            if not files[n] or not os.path.isfile(files[n]):
                emit({"error": f"missing {n} (specify it or put it in boot/)"})
                return 1

        for n in names:
            emit({"log": f"downloading {n}..."})
            code = run([tool, "-R", "-a", "bootloader", "-D", files[n]])
            if code != 0:
                emit({"error": f"dfu-util failed downloading {n} (bootmode=USB DFU?)"})
                return 1

        emit({"log": "U-Boot is now running; use 'ums 0 mmc 0' (USB mass storage) or 'fastboot 0' to write the image."})
        emit({"done": True})
        return 0
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
