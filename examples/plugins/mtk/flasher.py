#!/usr/bin/env python3
"""Example MediaTek process plugin (wrapper around mtkclient).

SCAFFOLD: not validated on hardware. The device must be in BROM/download mode
and the `mtk` (mtkclient) command must be installed. Only writes one partition.
"""

import json
import os
import shlex
import subprocess
import sys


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
    tool = shlex.split(options.get("mtk") or "mtk")

    if command == "detect":
        # BROM detection happens during the write; report no cached device.
        emit({"devices": []})
        emit({"done": True})
        return 0

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    if request.get("mode") != "write":
        emit({"error": "unsupported mode: " + str(request.get("mode"))})
        return 1

    image = request.get("image") or ""
    partition = options.get("partition") or ""
    if not os.path.isfile(image):
        emit({"error": "image not found: " + image})
        return 1
    if not partition:
        emit({"error": "partition is required"})
        return 1

    code = run(tool + ["w", partition, image])
    if code != 0:
        emit({"error": "mtkclient write failed"})
        return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
