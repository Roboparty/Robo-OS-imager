#!/usr/bin/env python3
"""Build the QSPI partition write list from flash.xml + a tegraflash image dir.

Usage:
    python qspi_write_list.py <flash.xml> <image-dir> [-o write_list.txt]

`flash.xml` is the *processed* layout emitted by flash.sh
(`Linux_for_Tegra/bootloader/flash.xml`); it carries `<filename>` for most
partitions.  `image-dir` is the tegraflash working directory
(`Linux_for_Tegra/bootloader/<pid>/`, printed as "Keep temporary directory").

Each output line is:  <partition-name> TAB <final-image-file> TAB <size>
"""
import argparse
import os
import re
import sys


def parse_layout(xml_path):
    with open(xml_path, encoding="utf-8") as f:
        xml = f.read()
    out = []
    for m in re.finditer(r"<partition\s+([^>]*)>(.*?)</partition>", xml, re.S):
        attrs, body = m.group(1), m.group(2)
        name = re.search(r'name="([^"]+)"', attrs).group(1)
        ptype = re.search(r'type="([^"]+)"', attrs).group(1)
        fn = re.search(r"<filename>\s*([^<]+?)\s*</filename>", body)
        out.append((name, ptype, fn.group(1).strip() if fn else None))
    return out


def pick(files, prefix, prefer=()):
    cand = [f for f in files if f.startswith(prefix)]
    if not cand:
        return None

    def rank(f):
        score = 0
        if f.endswith(".encrypt"):      # final, device-ready artifact wins
            score -= 100
        for p in prefer:
            if p in f:
                score -= 10
                break
        if "_aligned_" in f:
            score -= 1
        return score

    return sorted(cand, key=rank)[0]


def resolve(files, name, ptype, fn, imgdir):
    if name == "BCT":
        return "br_bct_BR.bct"
    if ptype == "mb1_boot_config_table":
        return pick(files, "mb1_bct_MB1", ("_aligned_",))
    if ptype == "mem_boot_config_table":
        return pick(files, "mem_coldboot", ("_aligned_",))
    if not fn:
        return None
    stem = os.path.splitext(fn)[0]
    prefer = ()
    if ptype == "mb2_bootloader":
        prefer = ("cold_boot", "MB2")
    elif ptype == "bpmp_fw_dtb":
        prefer = ("_with_odm",)
    return pick(files, stem, prefer)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml")
    ap.add_argument("images")
    ap.add_argument("-o", "--out")
    ap.add_argument("--chain", default="A", help="A (default), B or all")
    a = ap.parse_args()

    parts = parse_layout(a.xml)
    files = [f for f in os.listdir(a.images) if f.endswith(".encrypt") or f.endswith(".bct")]

    rows, missing = [], []
    for name, ptype, fn in parts:
        if a.chain in ("A", "B") and name[:2] in ("A_", "B_") and not name.startswith(a.chain + "_"):
            continue
        img = resolve(files, name, ptype, fn, a.images)
        if not img:
            rows.append((name, "", 0))
            continue
        path = os.path.join(a.images, img)
        if not os.path.exists(path):
            missing.append((name, img))
            rows.append((name, "", 0))
            continue
        rows.append((name, img, os.path.getsize(path)))

    text = "\n".join(f"{n}\t{f}\t{s}" for n, f, s in rows if f)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)

    print(f"# partitions={len(rows)} resolved={sum(1 for r in rows if r[1])} "
          f"missing={len(missing)}", file=sys.stderr)
    for m in missing:
        print(f"# MISSING {m[0]} <- {m[1]}", file=sys.stderr)


if __name__ == "__main__":
    main()
