#!/usr/bin/env python3
"""Orange Pi RV2 (SpacemiT K1 / Ky X1) process plugin.

Flashes eMMC via the SpacemiT K1 fastboot flow: the board is put in
BROM-Fastboot mode (hold FEL + tap RESET), U-Boot is staged over fastboot, then
the partitions are written.

Sequence (from the SpacemiT K1 boot guide):

    fastboot stage FSBL.bin      ; fastboot continue
    fastboot stage u-boot.itb    ; fastboot continue
    fastboot flash gpt      partition_universal.json
    fastboot flash bootinfo factory/bootinfo_emmc.bin
    fastboot flash fsbl     factory/FSBL.bin
    fastboot flash env      env.bin
    fastboot flash opensbi  fw_dynamic.itb
    fastboot flash uboot    u-boot.itb
    fastboot flash bootfs   bootfs.img
    fastboot flash rootfs   rootfs.ext4

Files are resolved from the package dir, or from the bundled `boot/` dir.
SCAFFOLD: verify paths/partition names against the board's Bianbu package.
"""

import json
import os
import subprocess
import sys
import time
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


def want(fastboot, *args):
    code = run([fastboot] + list(args))
    if code != 0:
        emit({"error": "fastboot failed: " + " ".join(args)})
    return code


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
    base = pkg if pkg and os.path.isdir(pkg) else boot
    if not os.path.isdir(base):
        emit({"error": "package not found: " + base})
        return 1

    def f(*names):
        for n in names:
            for cand in (os.path.join(base, n), os.path.join(base, "rv2", n),
                         os.path.join(base, "factory", n)):
                if os.path.isfile(cand):
                    return cand
        return ""

    fsbl = f("FSBL.bin")
    uboot = f("u-boot.itb", "u-boot-opensbi.itb")
    opensbi = f("fw_dynamic.itb", "opensbi.itb")
    bootfs = f("bootfs.img")
    req_image = request.get("image") or ""
    rootfs = req_image if (req_image and os.path.isfile(req_image)) else f("rootfs.ext4", "rootfs.img")
    gpt = f("partition_universal.json")
    bootinfo = f("bootinfo_emmc.bin")
    env = f("env.bin")

    for name, p in (("FSBL.bin", fsbl), ("u-boot.itb", uboot), ("image/rootfs", rootfs)):
        if not p:
            emit({"error": f"missing {name} (bundle BL in boot/rv2/, pass the .img as image)"})
            return 1

    emit({"log": "entering BROM-Fastboot: stage FSBL -> U-Boot"})
    if want(fastboot, "stage", fsbl) != 0:
        return 1
    want(fastboot, "continue")
    time.sleep(1)
    if want(fastboot, "stage", uboot) != 0:
        return 1
    want(fastboot, "continue")
    time.sleep(1)

    steps = []
    if gpt:
        steps.append(("gpt", gpt))
    if bootinfo:
        steps.append(("bootinfo", bootinfo))
    steps.append(("fsbl", fsbl))
    if env:
        steps.append(("env", env))
    if opensbi:
        steps.append(("opensbi", opensbi))
    steps.append(("uboot", uboot))
    if bootfs:
        steps.append(("bootfs", bootfs))
    if rootfs:
        steps.append(("rootfs", rootfs))

    for part, path in steps:
        if want(fastboot, "flash", part, path) != 0:
            return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
