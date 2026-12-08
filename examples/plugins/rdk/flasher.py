#!/usr/bin/env python3
"""D-Robotics RDK X3/X5 (地瓜 / hobot) process plugin.

Flashes via the board's U-Boot fastboot. Put the board in fastboot:
power on, hit a key to stop autoboot, then `fastboot 0` in U-Boot.

Images are flashed by their file stem -> partition name, e.g.
`miniboot.img` -> `fastboot flash miniboot miniboot.img`.

SCAFFOLD: verify partition names against the XBurn `product_*.zip` config.
The vendor GUI tools (XBurn / hbupdate) use the same fastboot underneath.
"""

import glob
import json
import os
import subprocess
import sys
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


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    request = json.loads(raw)
    options = request.get("options") or {}
    command = request.get("cmd")
    fastboot = options.get("fastboot") or "fastboot"

    if command == "detect":
        code = run([fastboot, "devices"])
        emit({"devices": []})
        emit({"done": True})
        return 0 if code == 0 else 1

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    pkg = (options.get("package") or "").strip()
    boot = str(Path(__file__).resolve().parent / "boot")
    if pkg and os.path.isdir(pkg):
        files = glob.glob(os.path.join(pkg, "*.img")) + glob.glob(os.path.join(pkg, "*.bin"))
    else:
        # No package overridden: use every bundled boot/<soc>/*.img.
        files = glob.glob(os.path.join(boot, "*", "*.img"))
    files = sorted(set(files))
    req_image = request.get("image") or ""
    if req_image and os.path.isfile(req_image) and req_image not in files:
        files.append(req_image)
    if not files:
        emit({"error": "no images found (pass the .img as image; BL in boot/)"})
        return 1

    # miniboot first (bootloader), then the rest
    files.sort(key=lambda p: (0 if "mini" in os.path.basename(p).lower() else 1, p))

    for f in files:
        stem = os.path.splitext(os.path.basename(f))[0]
        # miniboot/bootloader images always flash to the `miniboot` partition,
        # regardless of the vendor file name (disk_nand_minimum_boot_*.img).
        part = "miniboot" if "mini" in stem.lower() else stem
        code = run([fastboot, "flash", part, f])
        if code != 0:
            emit({"error": "fastboot flash failed: " + part})
            return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
