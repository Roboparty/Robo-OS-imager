#!/usr/bin/env python3
"""Generic process plugin: run any external tool with free-form arguments.

Use this to wrap tools that are not covered by a dedicated manifest
(pyamlboot, tegrarcm/l4t_initrd_flash.sh, spd_dump, snagrecover/snagflash...).
Configure the command in the GUI/CLI; `{image}` in args is replaced by the
selected image path.

SCAFFOLD: verify the exact tool invocation before real use.
"""

import json
import os
import shlex
import subprocess
import sys


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    request = json.loads(raw)
    options = request.get("options") or {}
    command = request.get("cmd")

    if command == "detect":
        emit({"devices": []})
        emit({"done": True})
        return 0

    if command != "flash":
        emit({"error": "unknown cmd: " + str(command)})
        return 2

    tool = options.get("tool") or ""
    if not tool:
        emit({"error": "tool is required"})
        return 1

    image = request.get("image") or ""
    args = shlex.split(options.get("args") or "", posix=(os.name != "nt"))
    args = [a.replace("{image}", image) for a in args]
    argv = shlex.split(tool) + args

    emit({"log": "+ " + " ".join(argv)})
    try:
        proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except FileNotFoundError:
        emit({"error": "command not found: " + argv[0]})
        return 127
    for line in (proc.stdout or "").splitlines():
        emit({"log": line})
    if proc.returncode != 0:
        emit({"error": "tool exited with code " + str(proc.returncode)})
        return 1

    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
