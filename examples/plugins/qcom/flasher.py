#!/usr/bin/env python3
"""Qualcomm process plugin (wrapper around qdl).

Flashes a Qualcomm device in EDL/9008 mode via the Firehose protocol.
Given a FlatBuild directory (e.g. the extracted Thundercomm image package's
`ufs/` dir, or the rubikpi-ai/boot-assets tree), it auto-discovers:
    - prog_firehose_ddr.elf / prog_firehose_lite.elf
    - rawprogram*.xml
    - patch*.xml
and runs:
    qdl --storage <ufs|emmc|nand|...> <firehose> <rawprograms...> <patches...>

When the request carries a disk `image` (e.g. a 512-byte-sector Robo-OS .img),
imageprep.prepare() converts its GPT to 4096-byte sectors sized to the real
disk, splits the partitions into files next to the FlatBuild directory and
patches the rootfs copy's grub.cfg/fstab; rawprogram1..N and patch*.xml come
from the FlatBuild directory as usual.
"""

import glob
import json
import os
import re
import shlex
import subprocess
import sys


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def run(argv, cwd=None):
    emit({"log": "+ " + " ".join(argv)})
    try:
        proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=cwd)
    except FileNotFoundError:
        emit({"error": "command not found: " + argv[0]})
        return 127
    for line in (proc.stdout or "").splitlines():
        emit({"log": line})
    return proc.returncode


def first(patterns):
    for pat in patterns:
        matches = sorted(glob.glob(pat))
        if matches:
            return matches[0]
    return None


def sector_layout_problems(rawprograms):
    """Refuse whole-disk images whose partition table is laid out for another
    sector size than the rawprogram declares.

    UFS on QCS6490 (Rubik Pi 3) has 4096-byte logical sectors. A 512-byte-sector
    image flashed to it keeps its GPT at byte 512, where the board's UEFI never
    looks; the symptom is a stall after "UEFI End" or an EDK2 heap abort
    (`alloc magic is broken`), with nothing in the log naming the real cause.
    Detect it before writing gigabytes.
    """
    problems = []
    for xml in rawprograms:
        try:
            with open(xml, "r", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        base = os.path.dirname(os.path.abspath(xml))
        for tag in re.findall(r"<program\b[^>]*>", text):
            sector = re.search(r'SECTOR_SIZE_IN_BYTES="(\d+)"', tag)
            name = re.search(r'filename="([^"]+)"', tag)
            start = re.search(r'start_sector="(\d+)"', tag)
            if not sector or not name or not name.group(1):
                continue
            if start and start.group(1) != "0":
                continue
            size = int(sector.group(1))
            if size <= 512:
                continue
            path = name.group(1)
            if not os.path.isabs(path):
                path = os.path.join(base, path)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as fh:
                    head = fh.read(size + 512)
            except OSError:
                continue
            if len(head) < size + 8:
                continue
            if head[size:size + 8] != b"EFI PART" and head[512:520] == b"EFI PART":
                problems.append(
                    "%s: %s is a 512-byte-sector disk image but the rawprogram writes "
                    "with SECTOR_SIZE_IN_BYTES=%d -- its GPT sits at byte 512, so the "
                    "board will not find any partition. Convert it first:\n"
                    "    python tools/qualcomm/gpt_sector_convert.py %s --to %d --out %s\n"
                    % (os.path.basename(xml), os.path.basename(path), size,
                       path, size, path + ".swap"))
    return problems


def bootloader_rawprograms(directory):
    """rawprogram1..N from the FlatBuild directory (partition 0 is replaced by
    the prepared image rawprogram when a disk image is supplied)."""
    out = []
    for p in sorted(glob.glob(os.path.join(directory, "rawprogram*.xml"))):
        base = os.path.basename(p)
        m = re.match(r"rawprogram(\d+)\.xml$", base)
        if not m or int(m.group(1)) < 1:
            continue
        if any(x in base for x in ("nouser", "BLANK", "WIPE")):
            continue
        out.append(p)
    return out


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    request = json.loads(raw)
    options = request.get("options") or {}
    command = request.get("cmd")
    tool = shlex.split(options.get("qdl") or "qdl")

    if command == "detect":
        emit({"log": "qdl has no passive device scan; put the board in EDL/9008 mode, then flash."})
        emit({"devices": []})
        emit({"done": True})
        return 0

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    storage = options.get("storage") or "ufs"
    directory = options.get("directory") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "boot")
    directory = os.path.abspath(directory)
    programmer = options.get("programmer") or ""
    rawprogram = options.get("rawprogram") or ""
    patch = options.get("patch") or ""

    if not os.path.isdir(directory):
        emit({"error": "directory not found: " + directory})
        return 1

    # Firehose programmer: explicit path, else auto-discover.
    if not programmer or not os.path.isfile(programmer):
        programmer = first([
            os.path.join(directory, "prog_firehose_ddr.elf"),
            os.path.join(directory, "prog_firehose_lite.elf"),
            os.path.join(directory, "prog_firehose_*.elf"),
            os.path.join(directory, "prog_firehose_*.mbn"),
        ])
    if not programmer:
        emit({"error": "no prog_firehose_*.elf/.mbn found in " + directory})
        return 1

    # rawprogram / patch: explicit (space or comma separated) else glob.
    rawprograms = [p for p in shlex.split(rawprogram.replace(",", " ")) if os.path.isfile(p)]
    if not rawprograms:
        image = (request.get("image") or options.get("image") or "").strip()
        if image and os.path.isfile(image):
            try:
                here = os.path.dirname(os.path.abspath(__file__))
                if here not in sys.path:
                    sys.path.insert(0, here)
                import imageprep
                disk_sectors = int(options.get("disk_sectors") or imageprep.DEFAULT_DISK_SECTORS)
                emit({"log": "image: " + image})
                res = imageprep.prepare(image, directory, disk_sectors=disk_sectors,
                                        log=lambda m: emit({"log": m}))
                rawprograms = [res["rawprogram0"]] + bootloader_rawprograms(directory)
            except Exception as exc:
                emit({"error": "image preparation failed: %s" % exc})
                return 1
        else:
            rawprograms = [p for p in sorted(glob.glob(os.path.join(directory, "rawprogram*.xml")))
                       if not any(x in os.path.basename(p) for x in ("nouser", "BLANK", "WIPE"))]

    patches = [p for p in shlex.split(patch.replace(",", " ")) if os.path.isfile(p)]
    if not patches:
        patches = sorted(glob.glob(os.path.join(directory, "patch*.xml")))

    if not rawprograms:
        emit({"error": "no rawprogram*.xml found in " + directory})
        return 1

    problems = sector_layout_problems(rawprograms)
    if problems:
        for problem in problems:
            emit({"error": problem})
        emit({"error": "refusing to flash: fix the image sector layout first"})
        return 1

    emit({"log": "programmer: " + programmer})
    emit({"log": "storage: " + storage})
    emit({"log": "rawprograms: " + ", ".join(rawprograms)})
    emit({"log": "patches: " + ", ".join(patches)})

    argv = tool + ["--storage", storage]
    if str(options.get("allow_missing", "")).lower() == "true":
        argv.append("--allow-missing")
    argv += [programmer] + rawprograms + patches
    code = run(argv, cwd=directory)
    if code != 0:
        emit({"error": "qdl failed (is the device in 9008 mode?)"})
        return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
