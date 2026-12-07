#!/usr/bin/env python3
"""MediaTek Genio process plugin (wrapper around grinn-global/mtk-flash).

Flashes MediaTek Genio / MT8390 / MT8188 boards via BROM -> DA (lk.bin) ->
Fastboot (mmc0boot0 + mmc0). When `da` or `fip` is left blank, tries sibling
files next to the image first, then auto-extracts `lk.bin` / `fip.img` from an
Armbian `.img` using `7z`.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def detect_devices():
    devices = []
    try:
        import serial.tools.list_ports

        for port in serial.tools.list_ports.comports():
            if port.vid == 0x0E8D:
                desc = port.description or f"MediaTek {port.pid:04x}"
                devices.append({"id": port.device, "name": f"{desc} ({port.device})"})
    except Exception:
        pass
    return devices


def find_sibling(image_path: Path, suffix: str, fallback_name: str) -> str:
    stem_candidate = image_path.with_name(image_path.stem + suffix)
    if stem_candidate.is_file():
        return str(stem_candidate)
    same_dir = image_path.parent / fallback_name
    if same_dir.is_file():
        return str(same_dir)
    return ""


def bundled_da() -> str:
    """Fall back to the lk.bin bundled next to this plugin (x8390 first)."""
    boot = Path(__file__).resolve().parent / "boot"
    for cand in ("x8390/lk.bin", "radxa-nio-12l/lk.bin"):
        p = boot / cand
        if p.is_file():
            return str(p)
    for p in sorted(boot.glob("*/lk.bin")):
        return str(p)
    return ""


def extract_from_armbian_img(image_path: Path, need_da: bool, need_fip: bool, temp_dir: Path):
    sevenz = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz")
    if not sevenz:
        return "", ""

    emit({"log": f"inspecting {image_path.name} for u-boot lk.bin / fip.img..."})
    proc = subprocess.run(
        [sevenz, "l", "-slt", str(image_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    if proc.returncode != 0:
        return "", ""

    da_entry = ""
    fip_entry = ""
    for line in proc.stdout.splitlines():
        if not line.startswith("Path = "):
            continue
        rel = line[len("Path = "):].strip()
        norm = rel.replace("\\", "/")
        if need_da and not da_entry and norm.endswith("/lk.bin") and "linux-u-boot" in norm:
            da_entry = rel
        if need_fip and not fip_entry and norm.endswith("/fip.img") and "linux-u-boot" in norm:
            fip_entry = rel

    extracted_da = ""
    extracted_fip = ""
    for label, entry in (("lk.bin", da_entry), ("fip.img", fip_entry)):
        if not entry:
            continue
        emit({"log": f"extracting {entry}..."})
        res = subprocess.run(
            [sevenz, "e", str(image_path), entry, f"-o{temp_dir}", "-y"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        out_file = temp_dir / label
        if res.returncode == 0 and out_file.is_file():
            if label == "lk.bin":
                extracted_da = str(out_file)
            else:
                extracted_fip = str(out_file)

    return extracted_da, extracted_fip


def run_streaming(argv):
    emit({"log": "+ " + " ".join(argv)})
    try:
        proc = subprocess.Popen(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            bufsize=1,
        )
    except FileNotFoundError:
        emit({"error": f"command not found: {argv[0]} (put mtk-flash in tools/windows/mtk-flash/ or PATH)"})
        return 127

    assert proc.stdout is not None
    for line in proc.stdout:
        text = line.rstrip("\r\n")
        if text:
            emit({"log": text})
    return proc.wait()


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    request = json.loads(raw)
    options = request.get("options") or {}
    command = request.get("cmd")

    if command == "detect":
        emit({"devices": detect_devices()})
        emit({"done": True})
        return 0

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    if request.get("mode") != "flash":
        emit({"error": "unsupported mode: " + str(request.get("mode"))})
        return 1

    image = (request.get("image") or "").strip()
    if not image or not os.path.isfile(image):
        emit({"error": "image not found: " + image})
        return 1

    image_path = Path(image)
    da = (options.get("da") or "").strip() or find_sibling(image_path, ".lk.bin", "lk.bin")
    fip = (options.get("fip") or "").strip() or find_sibling(image_path, ".fip.img", "fip.img")
    dev = (options.get("device") or "auto").strip() or "auto"
    preserve = str(options.get("preserve_boot1") or "true").lower() == "true"
    tool = shlex.split(options.get("mtk_flash") or "mtk-flash")

    temp_dir = None
    try:
        if not da or not fip:
            temp_dir = Path(tempfile.mkdtemp(prefix="robo-os-mtk-genio-"))
            auto_da, auto_fip = extract_from_armbian_img(
                image_path, need_da=not da, need_fip=not fip, temp_dir=temp_dir
            )
            if not da and auto_da:
                da = auto_da
            if not fip and auto_fip:
                fip = auto_fip

        if not da or not os.path.isfile(da):
            da = bundled_da()

        if not da or not os.path.isfile(da):
            emit({"error": "DA / lk.bin is required (auto-extract failed; specify DA file or install 7z)"})
            return 1

        argv = list(tool) + ["--da", da]
        if fip and os.path.isfile(fip):
            argv += ["--fip", fip]
        argv += ["--img", image, "--dev", dev]
        if preserve:
            argv.append("--preserve-boot1")

        code = run_streaming(argv)
        if code != 0:
            emit({"error": f"mtk-flash exited with code {code}"})
            return 1

        emit({"done": True})
        return 0
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
