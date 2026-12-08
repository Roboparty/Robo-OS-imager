#!/usr/bin/env python3
"""Conformance check for the unified plugin standard (docs/PLUGIN_STANDARD.md).

For every example plugin it reports, per the standard:
  - the write form (flash/write/spiflash) exposes a canonical `device`
  - it takes an image input (`image`, or a package/dir/script alias)
  - the flashing tool is a native Windows CLI (tools/windows/tools.manifest.json)
  - the device's BootLoader binaries live in boot/<device>/ (*.bin)
  - it declares a SoC (`soc`/`socName`) and a board catalog (`boards`)

`deviceDefaults` keys are also checked: every key is either "*" or a board id.

Usage:  python tools/check_plugin_standard.py [--json]
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS = os.path.join(ROOT, "examples", "plugins")
TOOLS_MANIFEST = os.path.join(ROOT, "tools", "windows", "tools.manifest.json")

WRITE_MODES = {"flash", "write", "spiflash"}
IMAGE_FIELDS = {"image", "image_dir", "package", "script", "directory", "fdl1", "file"}
BIN_EXT = {".bin", ".img", ".elf", ".efi", ".mbn", ".itb", ".fv"}


def load_tools():
    try:
        with open(TOOLS_MANIFEST, encoding="utf-8-sig") as f:
            j = json.load(f)
        m = {}
        for t in j.get("tools", []):
            m[t.get("plugin")] = t.get("windows", "?")
            m[t.get("id")] = t.get("windows", "?")
        return m
    except Exception:
        return {}


def boot_bins(plugin_dir):
    n = 0
    for base, _dirs, files in os.walk(os.path.join(plugin_dir, "boot")):
        for fn in files:
            if os.path.splitext(fn)[1].lower() in BIN_EXT:
                n += 1
    return n


def main():
    tools = load_tools()
    rows = []
    for d in sorted(os.listdir(PLUGINS)):
        pdir = os.path.join(PLUGINS, d)
        mpath = os.path.join(pdir, "manifest.json")
        if not os.path.isfile(mpath):
            continue
        with open(mpath, encoding="utf-8-sig") as f:
            m = json.load(f)
        pid = m.get("id", d)
        kinds = m.get("kind", "process")
        modes = m.get("modes", [])

        write_form = None
        for form in m.get("forms", []):
            if form.get("id") in WRITE_MODES:
                write_form = form
                break
        fields = {x.get("name") for x in (write_form or {}).get("fields", [])}

        has_device = "device" in fields
        has_image = "image" in fields or bool(fields & IMAGE_FIELDS)
        special = write_form is None  # e.g. raspberry-rpiboot expose/recovery
        win = tools.get(pid, tools.get(m.get("tool", {}).get("name", ""), "?"))
        bins = boot_bins(pdir)
        conform = (write_form is not None) and has_device and has_image

        soc = m.get("soc") or m.get("socName") or ""
        soc_ids = [s.get("id") for s in m.get("socs", []) if s.get("id")]
        board_ids = [b.get("id") for b in m.get("boards", []) if b.get("id")]
        dd_keys = [k for k in (m.get("deviceDefaults") or {}) if k != "*"]
        valid_keys = set(board_ids) | set(soc_ids)
        bad_defaults = sorted(set(dd_keys) - valid_keys) if valid_keys else sorted(dd_keys)
        boards = len(board_ids)
        socs = len(soc_ids)
        nbl = len([s for s in m.get("socs", []) if s.get("bl")])

        rows.append({"id": pid, "kind": kinds, "write": write_form is not None,
                     "special": special, "device": has_device, "image": has_image,
                     "tool_win": win, "bins": bins, "conform": conform,
                     "soc": soc, "socs": socs, "nbl": nbl, "boards": boards,
                     "soc_ids": m.get("socs", []), "bad_defaults": bad_defaults})

    if "--json" in sys.argv:
        print(json.dumps(rows, indent=2))
        return 0

    print(f"{'plugin':22} {'write':6} {'device':6} {'image':6} {'tool(win)':16} {'bins':4} {'soc':28} {'#soc':4} {'#bl':4} status")
    print("-" * 128)
    nconf = 0
    nsoc = 0
    for r in rows:
        if r["soc"]:
            nsoc += 1
        if r["conform"] and not r["bad_defaults"]:
            nconf += 1
            st = "OK"
        elif r["special"]:
            st = "SPECIAL"
        elif r["bad_defaults"]:
            st = "BAD-DEFAULTS(" + ",".join(r["bad_defaults"]) + ")"
        else:
            st = "TODO"
        print(f"{r['id']:22} {'Y' if r['write'] else '-':6} {'Y' if r['device'] else '-':6} "
              f"{'Y' if r['image'] else '-':6} {r['tool_win']:16} {r['bins']:<4} "
              f"{(r['soc'] or '-')[:28]:28} {r['socs']:<4} {r['nbl']:<4} {st}")
    print("-" * 128)
    unique_soc = set()
    unique_bl = set()
    for r in rows:
        for s in r["soc_ids"]:
            unique_soc.add(s.get("id"))
            if s.get("bl"):
                unique_bl.add(s.get("id"))
    print(f"{nconf}/{len(rows)} conform (device + image on the write form); "
          f"{nsoc}/{len(rows)} declare a SoC; "
          f"{len(unique_bl)}/{len(unique_soc)} unique models are usable (BL or direct write). "
          f"SPECIAL = no plain write form (e.g. expose/recovery).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
