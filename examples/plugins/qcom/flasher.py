#!/usr/bin/env python3
"""Example Qualcomm process plugin (wrapper around `qdl`, Linaro).

SCAFFOLD: not validated on hardware. The device must be in EDL mode and `qdl`
must be installed. Flashes using rawprogram/patch XML (qdl handles the images).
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
    tool = shlex.split(options.get("qdl") or "qdl")

    if command == "detect":
        emit({"devices": []})
        emit({"done": True})
        return 0

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    if request.get("mode") != "flash":
        emit({"error": "unsupported mode: " + str(request.get("mode"))})
        return 1

    programmer = options.get("programmer") or ""
    rawprogram = options.get("rawprogram") or ""
    patch = options.get("patch") or ""

    for label, path in (("programmer", programmer), ("rawprogram", rawprogram)):
        if not path or not os.path.isfile(path):
            emit({"error": label + " not found: " + path})
            return 1
    if patch and not os.path.isfile(patch):
        emit({"error": "patch not found: " + patch})
        return 1

    argv = tool + [programmer, rawprogram] + ([patch] if patch else [])
    code = run(argv)
    if code != 0:
        emit({"error": "qdl failed"})
        return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
