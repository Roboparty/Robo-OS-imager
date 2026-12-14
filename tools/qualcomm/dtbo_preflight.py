#!/usr/bin/env python3
"""Pre-flight check for a device tree overlay (DTBO) against a base DTB.

`fdt_overlay_apply()` is all-or-nothing: if any label in the overlay's
`__fixups__` cannot be resolved in the base DTB's `__symbols__`, or any
`target-path` does not exist, the *entire* overlay is rejected. Firmware
usually reports this only as a vague "overlay skipped" line on the console, so
the mistake is easy to miss and costs a full flash + boot cycle to discover.

This tool reports exactly which references would fail, before flashing:

    python tools/qualcomm/dtbo_preflight.py overlay.dtbo --base base.dtb
    python tools/qualcomm/dtbo_preflight.py overlay.dtbo --symbols syms.txt

`syms.txt` is one label per line (dump it on the target with
`python3 tools/ext4ls.py`-style FDT parsing, or `cat /proc/device-tree/__symbols__/*`
names).  Exit code 0 = overlay would apply, 1 = it would be rejected.
"""

import argparse
import struct
import sys


def parse_fdt(data):
    """Return (props, paths, labels) for an FDT blob."""
    magic, total, off_s, off_str = struct.unpack(">IIII", data[:16])
    if magic != 0xD00DFEED:
        raise SystemExit("not an FDT/DTBO (magic 0x%08x)" % magic)
    strs = data[off_str:]
    pos = off_s
    path = []
    props = []
    paths = set(["/"])

    def cstr(buf, off):
        return buf[off:buf.index(b"\0", off)].decode("utf-8", "replace")

    while pos + 4 <= len(data):
        tok = struct.unpack(">I", data[pos:pos + 4])[0]
        pos += 4
        if tok == 1:  # FDT_BEGIN_NODE
            nm = cstr(data, pos)
            pos += (len(nm) + 1 + 3) & ~3
            if nm:
                path.append(nm)
            paths.add("/" + "/".join(path))
            continue
        if tok == 2:  # FDT_END_NODE
            if path:
                path.pop()
            continue
        if tok == 3:  # FDT_PROP
            ln, noff = struct.unpack(">II", data[pos:pos + 8])
            pos += 8
            pname = cstr(strs, noff)
            val = data[pos:pos + ln]
            pos += (ln + 3) & ~3
            props.append(("/" + "/".join(path), pname, val))
            continue
        if tok == 4:  # FDT_NOP
            continue
        break

    labels = set()
    for node, pname, val in props:
        if node == "/__symbols__":
            labels.add(pname)
    return props, paths, labels


def split_strings(val):
    return [x.decode("utf-8", "replace") for x in val.split(b"\0") if x]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dtbo")
    ap.add_argument("--base", help="base DTB the firmware will overlay onto")
    ap.add_argument("--symbols", help="file with one label per line (instead of --base)")
    args = ap.parse_args()

    if not args.base and not args.symbols:
        raise SystemExit("need --base or --symbols")
    if args.base:
        _p, base_paths, base_labels = parse_fdt(open(args.base, "rb").read())
    else:
        base_paths = None
        base_labels = set(l.strip() for l in open(args.symbols) if l.strip())

    props, _paths, _labels = parse_fdt(open(args.dtbo, "rb").read())

    fixups = [(p, v) for (node, p, v) in props if node == "/__fixups__"]
    target_paths = [(v.decode("utf-8", "replace"), None)
                    for (node, p, v) in props if p == "target-path"]

    problems = []
    used = 0
    for label, val in fixups:
        refs = split_strings(val)
        used += len(refs)
        if label not in base_labels:
            problems.append("label '%s' is missing in the base DTB (%d reference%s)"
                            % (label, len(refs), "" if len(refs) == 1 else "s"))

    if base_paths is not None:
        for tp, _ in target_paths:
            if tp not in base_paths:
                problems.append("target-path '%s' does not exist in the base DTB" % tp)
    else:
        print("note: --symbols given, target-path existence not verified")

    print("overlay: %s" % args.dtbo)
    print("  fixup labels used : %d distinct, %d references" % (len(fixups), used))
    print("  target-path nodes : %d" % len(target_paths))
    if problems:
        print("  RESULT: WOULD BE REJECTED (%d problem%s)"
              % (len(problems), "" if len(problems) == 1 else "s"))
        for p in problems:
            print("    - " + p)
        return 1
    print("  RESULT: OK, overlay should apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
