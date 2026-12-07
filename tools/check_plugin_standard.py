#!/usr/bin/env python3
"""Conformance check for the unified plugin standard (docs/PLUGIN_STANDARD.md).

For every example plugin it reports, per the standard:
  - command plugins must expose `device` + `image` in their `flash` form
  - the flashing tool should be a native Windows CLI (tools/windows/tools.manifest.json)
  - the device's BootLoader binaries live in boot/<device>/*.bin

Usage:  python tools/check_plugin_standard.py [--json]
Exit code 0 always (report tool); prints a table.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS = os.path.join(ROOT, "examples", "plugins")
TOOLS_MANIFEST = os.path.join(ROOT, "tools", "windows", "tools.manifest.json")

# canonical 'device' selectors and legacy aliases
DEVICE_ALIASES = {"device", "board", "dev", "directory", "package", "partition", "serial", "port"}
IMAGE_ALIASES = {"image", "image_dir", "package", "script", "fdl1", "file"}
BIN_EXT = {".bin", ".img", ".elf", ".efi", ".mbn", ".itb", ".fv"}


def load_tools():
    try:
        with open(TOOLS_MANIFEST, encoding="utf-8") as f:
            j = json.load(f)
        return {t["plugin"]: t.get("windows", "?") for t in j.get("tools", [])}
    except Exception:
        return {}


def boot_bins(plugin_dir):
    n = 0
    boot = os.path.join(plugin_dir, "boot")
    for base, _dirs, files in os.walk(boot):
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
        with open(mpath, encoding="utf-8") as f:
            m = json.load(f)
        pid = m.get("id", d)
        kind = m.get("kind", "process")
        modes = m.get("modes", [])
        # collect field names for the flash form (or all forms)
        fields = set()
        for form in m.get("forms", []):
            if form.get("id") == "flash" or "flash" in modes:
                for fld in form.get("fields", []):
                    fields.add(fld.get("name"))
        has_device = "device" in fields
        device_alias = sorted(fields & DEVICE_ALIASES)
        has_image = "image" in fields
        image_alias = sorted(fields & IMAGE_ALIASES)
        win = tools.get(pid, tools.get(m.get("tool", {}).get("name", ""), "?"))
        bins = boot_bins(pdir)
        conform = (has_device and has_image)

        rows.append({
            "id": pid, "kind": kind, "flash": "flash" in modes,
            "device": has_device, "image": has_image,
            "device_aliases": device_alias, "image_aliases": image_alias,
            "tool_win": win, "bins": bins, "conform": conform,
        })

    if "--json" in sys.argv:
        print(json.dumps(rows, indent=2))
        return 0

    print(f"{'plugin':22} {'flash':5} {'device':6} {'image':5} {'tool(win)':14} {'bins':4} {'conform'}")
    print("-" * 78)
    nconf = 0
    for r in rows:
        if r["conform"]:
            nconf += 1
        dev = "Y" if r["device"] else ("~" + ",".join(r["device_aliases"])[:8] if r["device_aliases"] else "-")
        img = "Y" if r["image"] else ("~" + ",".join(r["image_aliases"])[:8] if r["image_aliases"] else "-")
        print(f"{r['id']:22} {'Y' if r['flash'] else '-':5} {dev:6} {img:5} {r['tool_win']:14} {r['bins']:<4} {'OK' if r['conform'] else 'TODO'}")
    print("-" * 78)
    print(f"{nconf}/{len(rows)} conform to device+image; the rest need field normalization (device/image).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
