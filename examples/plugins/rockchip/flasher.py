#!/usr/bin/env python3
"""Example process plugin: Rockchip maskrom flashing.

Reads one JSON command from stdin, writes JSON lines to stdout, exits.
Command:    {"cmd":"detect"|"flash", "mode":..., "image":..., "options":{...}}
Responses:  {"log":...} {"devices":[...]} {"progress":{...}} {"done":true} {"error":...}

On Windows the backend is `rkflash` (tools/windows/rockusb/rkflash.exe) which
talks to Rockchip's official `rockusb.sys` driver: Maskrom vendor requests
0x0471/0x0472 go through DeviceIoControl and Loader UFI commands go through
the driver's \\PIPE00 (bulk IN) / \\PIPE01 (bulk OUT) named pipes.  WinUSB is
not supported by the RK3588 bootROM; see docs/FLASHING.md.
On Linux/macOS the upstream `rkdeveloptool` (libusb) is used.
"""

import json
import os
import re
import subprocess
import sys

_PROGRESS_RE = re.compile(r"Write LBA from file \((\d+)%\)")


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def run(tool, args):
    cmd = [tool] + args
    emit({"log": "+ " + " ".join(cmd)})
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    lines = []
    try:
        for raw in proc.stdout:
            line = raw.rstrip("\r\n")
            lines.append(line)
            emit({"log": line})
            m = _PROGRESS_RE.search(line)
            if m:
                emit({"progress": {"percent": int(m.group(1)), "message": line}})
    finally:
        proc.wait()
    return proc.returncode, "\n".join(lines)


def _plugin_root():
    # examples/plugins/rockchip/flasher.py -> repo root
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def resolve_tool(options):
    if os.name == "nt":
        explicit = options.get("rkflash") or os.environ.get("RKFLASH")
        if explicit:
            return explicit
        candidates = [
            os.path.join(os.getcwd(), "tools", "windows", "rockusb", "rkflash.exe"),
            os.path.join(_plugin_root(), "tools", "windows", "rockusb", "rkflash.exe"),
            os.path.join(options.get("assets") or "", "..", "tools", "windows", "rockusb", "rkflash.exe"),
        ]
        for cand in candidates:
            if os.path.isfile(cand):
                return os.path.abspath(cand)
        return "rkflash"
    return options.get("rkdeveloptool") or os.environ.get("RKDEVELOPTOOL") or "rkdeveloptool"


def resolve_loader(loader, plugin_dir):
    if loader:
        if os.path.isfile(loader):
            return os.path.normpath(loader)
        if not os.path.isabs(loader):
            cand = os.path.normpath(os.path.join(plugin_dir, loader))
            if os.path.isfile(cand):
                return cand
    return loader


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2

    request = json.loads(raw)
    options = request.get("options") or {}
    tool = resolve_tool(options)
    command = request.get("cmd")

    if command == "detect":
        code, out = run(tool, ["ld"])
        devices = [
            {"id": str(i), "name": line.strip()}
            for i, line in enumerate(out.splitlines())
            if line.strip() and ("DevNo" in line or "Vid=" in line)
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
    plugin_dir = os.path.dirname(os.path.abspath(__file__))
    plugin_boot = os.path.join(plugin_dir, "boot")
    loader = resolve_loader(options.get("loader") or "", plugin_dir)
    if not loader and soc:
        candidate = os.path.join(plugin_boot, soc, "loader.bin")
        if os.path.isfile(candidate):
            loader = candidate
    if not loader or not os.path.isfile(loader):
        candidate = os.path.join(assets, "MiniLoaderAll.bin")
        if os.path.isfile(candidate):
            loader = candidate
    if not loader or not os.path.isfile(loader):
        bundled = os.path.join(plugin_boot, "MiniLoaderAll.bin")
        if os.path.isfile(bundled):
            loader = bundled
    if not loader or not os.path.isfile(loader):
        emit({"error": "miniloader not found: " + str(loader)})
        return 1

    code, out = run(tool, ["ld"])
    if "maskrom" not in out.lower():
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
