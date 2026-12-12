#!/usr/bin/env python3
"""NVIDIA Jetson Orin (Tegra234) native Windows RCM flash plugin.

Flow:
  1. tegrarcm_v2 --new_session --chip 0x23 0 --uid --download bct_br/mb1/psc_bl1/bct_mb1
  2. tegrarcm_v2 --chip 0x23 0 --pollbl --download bct_mem/blob
  3. the board re-enumerates as a USB mass-storage device
  4. write the selected image to the exposed block device (raw)

The RCM bootloader files live in boot/jetson-orin-nx/rcm/ (from edk-nvbin).
Only T234 (Orin) is supported by the native path; Xavier/T194 needs L4T.
"""
import ctypes
import ctypes.wintypes as wt
import gzip
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
RCM_FILES = [
    "br_bct_BR.bct",
    "mb1_t234_prod_aligned_sigheader.bin.encrypt",
    "psc_bl1_t234_prod_aligned_sigheader.bin.encrypt",
    "mb1_bct_MB1_sigheader.bct.encrypt",
    "mem_rcm_sigheader.bct.encrypt",
    "blob.bin",
]

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
FSCTL_LOCK_VOLUME = 0x00090018
FSCTL_DISMOUNT_VOLUME = 0x00090020

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p,
                            wt.DWORD, wt.DWORD, ctypes.c_void_p]
k32.CreateFileW.restype = ctypes.c_void_p
k32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                          ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
k32.WriteFile.restype = wt.BOOL
k32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                         ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
k32.ReadFile.restype = wt.BOOL
k32.DeviceIoControl.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, wt.DWORD,
                                ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                ctypes.c_void_p]
k32.CloseHandle.argtypes = [ctypes.c_void_p]


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def resolve_tool(name):
    p = shutil.which(name)
    if p:
        return p
    for base in (os.path.join(PLUGIN_DIR, "..", "..", "..", "tools", "windows"),
                 os.path.join(PLUGIN_DIR, "..", "..", "tools", "windows")):
        cand = os.path.join(base, name, name + ".exe")
        if os.path.isfile(cand):
            return os.path.abspath(cand)
        cand = os.path.join(base, name + ".exe")
        if os.path.isfile(cand):
            return os.path.abspath(cand)
        # one level deep: tools/windows/<tool-dir>/<name>.exe
        import glob as _glob
        for cand in _glob.glob(os.path.join(base, "*", name + ".exe")):
            return os.path.abspath(cand)
    return name


def run(argv, cwd=None):
    emit({"log": "+ " + " ".join(argv)})
    try:
        proc = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                errors="replace")
    except FileNotFoundError:
        emit({"error": "command not found: " + argv[0]})
        return 127, ""
    out = []
    for line in proc.stdout:
        line = line.rstrip("\r\n")
        out.append(line)
        emit({"log": line})
    proc.wait()
    return proc.returncode, "\n".join(out)


def ps_json(command):
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=60)
    except Exception:
        return []
    txt = (p.stdout or "").strip()
    if not txt:
        return []
    try:
        data = json.loads(txt)
    except Exception:
        return []
    return data if isinstance(data, list) else [data]


def list_disks():
    rows = ps_json("Get-Disk | Select-Object Number,FriendlyName,Size,BusType,"
                   "SerialNumber,PartitionStyle,OperationalStatus | ConvertTo-Json -Compress")
    out = {}
    for r in rows:
        try:
            out[int(r["Number"])] = r
        except Exception:
            continue
    return out


def disk_letters(number):
    rows = ps_json(f"Get-Partition -DiskNumber {number} | Select-Object DriveLetter | ConvertTo-Json -Compress")
    letters = []
    for r in rows:
        if r.get("DriveLetter"):
            letters.append(str(r["DriveLetter"]))
    return letters


def lock_dismount(number):
    """Best effort: lock + dismount every mounted volume on the disk."""
    for letter in disk_letters(number):
        path = "\\\\.\\%s:" % letter
        h = k32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE,
                            FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                            OPEN_EXISTING, 0, None)
        if not h or h == INVALID_HANDLE_VALUE:
            continue
        ret = wt.DWORD(0)
        k32.DeviceIoControl(h, FSCTL_LOCK_VOLUME, None, 0, None, 0,
                            ctypes.byref(ret), None)
        k32.DeviceIoControl(h, FSCTL_DISMOUNT_VOLUME, None, 0, None, 0,
                            ctypes.byref(ret), None)
        k32.CloseHandle(h)


def open_image(path):
    lower = path.lower()
    if lower.endswith(".xz"):
        return lzma.open(path, "rb")
    if lower.endswith(".gz"):
        return gzip.open(path, "rb")
    if lower.endswith(".zip"):
        z = zipfile.ZipFile(path)
        name = z.namelist()[0]
        emit({"log": "zip member: " + name})
        return z.open(name)
    return open(path, "rb")


def write_disk(number, image_path):
    lock_dismount(number)
    dev_path = "\\\\.\\PhysicalDrive%d" % number
    h = k32.CreateFileW(dev_path, GENERIC_READ | GENERIC_WRITE,
                        FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                        OPEN_EXISTING, 0, None)
    if not h or h == INVALID_HANDLE_VALUE:
        err = ctypes.get_last_error()
        emit({"error": f"cannot open {dev_path} (err {err}); run as Administrator"})
        return None

    total = os.path.getsize(image_path) if not image_path.lower().endswith((".xz", ".gz", ".zip")) else 0
    sha = hashlib.sha256()
    written_total = 0
    chunk = 4 * 1024 * 1024
    try:
        src = open_image(image_path)
        with src:
            while True:
                data = src.read(chunk)
                if not data:
                    break
                sha.update(data)
                buf = ctypes.create_string_buffer(data, len(data))
                done = wt.DWORD(0)
                ok = k32.WriteFile(h, buf, len(data), ctypes.byref(done), None)
                if not ok:
                    err = ctypes.get_last_error()
                    emit({"error": f"WriteFile failed (err {err}) at {written_total} bytes"})
                    return None
                written_total += done.value
                if total:
                    pct = int(written_total * 100 / total)
                    emit({"progress": {"percent": min(pct, 100),
                                       "message": f"{written_total >> 20} / {total >> 20} MiB"}})
        k32.FlushFileBuffers(h)
    finally:
        k32.CloseHandle(h)
    emit({"log": f"wrote {written_total} bytes to {dev_path}"})
    return sha.hexdigest()


def rcm_dir_for(options):
    rel = options.get("rcm")
    if not rel:
        rel = "boot/jetson-orin-nx/rcm"
    p = os.path.join(PLUGIN_DIR, rel)
    if not os.path.isdir(p):
        p = os.path.join(PLUGIN_DIR, "boot", "jetson-orin-nx", "rcm")
    return p


def do_detect(options):
    tool = resolve_tool(options.get("tegrarcm") or "tegrarcm_v2")
    code, out = run([tool, "--list"], cwd=PLUGIN_DIR)
    devices = []
    for line in out.splitlines():
        m = re.search(r"APX device:\s*([0-9a-fA-F:]+)", line)
        if m:
            dev = m.group(1)
            devices.append({"id": dev, "name": "NVIDIA APX " + dev})
    emit({"devices": devices})
    emit({"done": True})
    return 0


def do_flash(request, options):
    image = request.get("image") or ""
    if not os.path.isfile(image):
        emit({"error": "image not found: " + image})
        return 1

    board = options.get("board") or options.get("soc") or "t234"
    if board not in ("t234", "jetson-orin-nx-devkit", "jetson-orin-nano-devkit",
                     "jetson-agx-orin-devkit"):
        emit({"error": "native RCM supports T234/Orin only; Xavier/T194 needs L4T"})
        return 1

    rcm = rcm_dir_for(options)
    missing = [f for f in RCM_FILES if not os.path.isfile(os.path.join(rcm, f))]
    if missing:
        emit({"error": "missing RCM files in %s: %s" % (rcm, ", ".join(missing))})
        return 1

    tool = resolve_tool(options.get("tegrarcm") or "tegrarcm_v2")
    no_write = str(options.get("no_write", "")).lower() == "true"

    before = set(list_disks().keys()) if not no_write else set()

    cmd1 = [tool, "--new_session", "--chip", "0x23", "0", "--uid",
            "--download", "bct_br", "br_bct_BR.bct",
            "--download", "mb1", "mb1_t234_prod_aligned_sigheader.bin.encrypt",
            "--download", "psc_bl1", "psc_bl1_t234_prod_aligned_sigheader.bin.encrypt",
            "--download", "bct_mb1", "mb1_bct_MB1_sigheader.bct.encrypt"]
    emit({"log": "stage 1: RCM bootloader (bct_br/mb1/psc_bl1/bct_mb1)"})
    code, _ = run(cmd1, cwd=rcm)
    if code != 0:
        emit({"error": "tegrarcm_v2 stage 1 failed (is the board in RCM?)"})
        return 1

    cmd2 = [tool, "--chip", "0x23", "0", "--pollbl",
            "--download", "bct_mem", "mem_rcm_sigheader.bct.encrypt",
            "--download", "blob", "blob.bin"]
    emit({"log": "stage 2: pollbl + bct_mem + blob"})
    code, _ = run(cmd2, cwd=rcm)
    if code != 0:
        emit({"error": "tegrarcm_v2 stage 2 failed"})
        return 1

    if no_write:
        emit({"log": "no_write=true: RCM bootloader loaded, storage should now be exposed"})
        emit({"done": True})
        return 0

    emit({"log": "waiting for the exposed USB mass-storage disk..."})
    target = None
    deadline = time.time() + 90
    while time.time() < deadline:
        now = list_disks()
        new = [n for n in now if n not in before]
        usb = [n for n in new if str(now[n].get("BusType", "")).upper() == "USB"]
        cand = usb or new
        if len(cand) == 1:
            target = cand[0]
            break
        if len(cand) > 1:
            emit({"log": "multiple new disks: " + json.dumps(
                [{n: now[n]} for n in cand])})
            break
        time.sleep(2)

    explicit = (options.get("block_device") or "").strip()
    if explicit:
        m = re.search(r"PhysicalDrive(\d+)", explicit)
        if m:
            target = int(m.group(1))

    if target is None:
        emit({"error": "no exposed block device found; pass block_device=\\\\.\\PhysicalDriveN"})
        return 1

    info = list_disks().get(target, {})
    emit({"log": "target disk %d: %s (%s, %s)" % (
        target, info.get("FriendlyName", "?"),
        info.get("Size", "?"), info.get("BusType", "?"))})

    sha = write_disk(target, image)
    if sha is None:
        return 1
    emit({"sha256": sha})
    emit({"done": True})
    return 0


def main():
    raw = sys.stdin.readline()
    if not raw:
        return 2
    request = json.loads(raw)
    options = request.get("options") or {}
    cmd = request.get("cmd")
    if cmd == "detect":
        return do_detect(options)
    if cmd == "flash":
        return do_flash(request, options)
    emit({"error": "unsupported cmd: " + str(cmd)})
    return 2


if __name__ == "__main__":
    sys.exit(main())
