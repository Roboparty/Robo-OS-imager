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
"""

import glob
import json
import os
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
        rawprograms = [p for p in sorted(glob.glob(os.path.join(directory, "rawprogram*.xml")))
                   if not any(x in os.path.basename(p) for x in ("nouser", "BLANK", "WIPE"))]

    patches = [p for p in shlex.split(patch.replace(",", " ")) if os.path.isfile(p)]
    if not patches:
        patches = sorted(glob.glob(os.path.join(directory, "patch*.xml")))

    if not rawprograms:
        emit({"error": "no rawprogram*.xml found in " + directory})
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
