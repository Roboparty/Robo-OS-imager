#!/usr/bin/env python3
"""Example process plugin: Rockchip maskrom flashing.

Reads one JSON command from stdin, writes JSON lines to stdout, exits.
Command:    {"cmd":"detect"|"flash", "mode":..., "image":..., "options":{...}}
Responses:  {"log":...} {"devices":[...]} {"progress":{...}} {"done":true} {"error":...}
"""

import json
import os
import subprocess
import sys


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def run(tool, args):
    cmd = [tool] + args
    emit({"log": "+ " + " ".join(cmd)})
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    out = proc.stdout or ""
    for line in out.splitlines():
        emit({"log": line})
    return proc.returncode, out


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2

    request = json.loads(raw)
    options = request.get("options") or {}
    tool = options.get("rkdeveloptool") or os.environ.get("RKDEVELOPTOOL") or "rkdeveloptool"
    command = request.get("cmd")

    if command == "detect":
        code, out = run(tool, ["ld"])
        devices = [
            {"id": str(i), "name": line.strip()}
            for i, line in enumerate(out.splitlines())
            if line.strip()
        ]
        emit({"devices": devices})
        emit({"done": True})
        return 0

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    mode = request.get("mode")
    assets = options.get("assets") or ""
    soc = (options.get("soc") or "").strip()
    plugin_boot = os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot")
    loader = options.get("loader") or ""
    if not loader and soc:
        candidate = os.path.join(plugin_boot, soc, "loader.bin")
        if os.path.isfile(candidate):
            loader = candidate
    if not loader:
        loader = os.path.join(assets, "MiniLoaderAll.bin")
    if not os.path.isfile(loader):
        bundled = os.path.join(plugin_boot, "MiniLoaderAll.bin")
        if os.path.isfile(bundled):
            loader = bundled
    if not os.path.isfile(loader):
        emit({"error": "miniloader not found: " + loader})
        return 1

    code, out = run(tool, ["ld"])
    if code != 0 or "maskrom" not in out.lower():
        emit({"error": "no maskrom device"})
        return 1

    if mode == "erase-qspi":
        if str(options.get("confirm", "")).lower() != "true":
            emit({"error": "erase-qspi requires confirm=true"})
            return 1
        steps = [["db", loader], ["cs", "9"], ["ef"], ["rd"]]
    elif mode == "flash":
        image = request.get("image") or ""
        if not os.path.isfile(image):
            emit({"error": "image not found: " + image})
            return 1
        steps = [["db", loader]]
        storage = options.get("storage")
        if storage:
            codes = {"emmc": "1", "sd": "2"}
            if storage not in codes:
                emit({"error": "unknown storage: " + str(storage)})
                return 1
            steps.append(["cs", codes[storage]])
        steps.append(["wl", "0", image])
        steps.append(["rd"])
    else:
        emit({"error": "unknown mode: " + str(mode)})
        return 1

    for step in steps:
        step_code, _ = run(tool, step)
        if step_code != 0:
            emit({"error": "step failed: " + " ".join(step)})
            return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
