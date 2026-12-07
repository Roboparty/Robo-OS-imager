#!/usr/bin/env python3
"""Raspberry Pi CM (rpiboot) process plugin.

Supports direct image flashing (device + img in one step), not just exposing:

  flash : run rpiboot to expose the CM eMMC as a block device (mass-storage-gadget),
          auto-detect the newly appeared disk (or use `device`), then write the
          image to it raw.
  expose: just run rpiboot (expose eMMC, write separately).

Windows needs Administrator (raw \\\\.\\PhysicalDriveN). Linux needs root for /dev/sdX.
"""
import glob
import gzip
import json
import lzma
import os
import subprocess
import sys
import time
import zipfile


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def run_stream(argv):
    emit({"log": "+ " + " ".join(argv)})
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace", bufsize=1)
    except FileNotFoundError:
        emit({"error": "command not found: " + argv[0]})
        return 127
    assert proc.stdout is not None
    for line in proc.stdout:
        t = line.rstrip("\r\n")
        if t:
            emit({"log": t})
    return proc.wait()


# ---- block device enumeration ----

def list_devices():
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.CreateFileW.restype = ctypes.c_void_p
        k32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                    ctypes.c_void_p]
        invalid = ctypes.c_void_p(-1).value
        present = set()
        for n in range(0, 32):
            path = r"\\.\PhysicalDrive%d" % n
            h = k32.CreateFileW(path, 0, 3, None, 3, 0, None)
            if h and h != invalid:
                present.add(path)
                k32.CloseHandle(ctypes.c_void_p(h))
        return present
    devs = set(glob.glob("/dev/sd?") + glob.glob("/dev/mmcblk?"))
    return devs


def wait_new_device(before, seconds=30):
    for _ in range(seconds):
        new = list_devices() - before
        if new:
            return sorted(new)[0]
        time.sleep(1)
    return ""


# ---- image reader (raw / .gz / .xz / .zip) ----

def open_image(path):
    lower = path.lower()
    if lower.endswith(".gz"):
        return gzip.open(path, "rb")
    if lower.endswith(".xz"):
        return lzma.open(path, "rb")
    if lower.endswith(".zip"):
        zf = zipfile.ZipFile(path)
        name = next((n for n in zf.namelist() if n.lower().endswith(".img")), zf.namelist()[0])
        return zf.open(name)
    return open(path, "rb")


def write_image(image, device):
    chunk = 4 << 20
    total = 0
    src = open_image(image)
    try:
        if os.name == "nt":
            dst = open(device, "r+b", buffering=0)
        else:
            dst = open(device, "wb", buffering=0)
        try:
            last = time.time()
            while True:
                buf = src.read(chunk)
                if not buf:
                    break
                if len(buf) % 512:
                    buf += b"\x00" * (512 - len(buf) % 512)
                dst.write(buf)
                total += len(buf)
                if time.time() - last >= 1:
                    emit({"log": "%d MiB written" % (total // (1 << 20))})
                    last = time.time()
        finally:
            dst.flush()
            if os.name != "nt":
                os.fsync(dst.fileno())
            dst.close()
    finally:
        src.close()
    emit({"log": "written %d bytes to %s" % (total, device)})
    return total


# ---- main ----

def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    req = json.loads(raw)
    opt = req.get("options") or {}
    cmd = req.get("cmd")
    rpiboot = opt.get("rpiboot") or "rpiboot"
    directory = (opt.get("directory") or "").strip()

    def rpiboot_argv():
        argv = [rpiboot]
        if directory:
            argv += ["-d", directory]
        return argv

    if cmd == "detect":
        emit({"devices": [{"id": d, "name": d} for d in sorted(list_devices())]})
        emit({"done": True})
        return 0

    if cmd == "expose":
        code = run_stream(rpiboot_argv())
        emit({"done": True} if code == 0 else {"error": "rpiboot failed (%d)" % code})
        return 0 if code == 0 else 1

    if cmd != "flash":
        emit({"error": "unknown cmd: " + str(cmd)})
        return 2

    image = req.get("image") or ""
    if not os.path.isfile(image):
        emit({"error": "image not found: " + image})
        return 1
    device = (opt.get("device") or "").strip()

    before = list_devices()
    emit({"log": "running rpiboot to expose eMMC..."})
    code = run_stream(rpiboot_argv())
    if code != 0:
        emit({"error": "rpiboot failed (%d) — board in RCM/mass-storage mode?" % code})
        return 1

    if not device:
        emit({"log": "waiting for the exposed eMMC block device..."})
        device = wait_new_device(before)
    if not device:
        emit({"error": "no new block device appeared; pass `device` explicitly"})
        return 1

    emit({"log": "flashing " + image + " -> " + device})
    write_image(image, device)
    emit({"done": True})
    return 0


if __name__ == "__main__":
    sys.exit(main())
