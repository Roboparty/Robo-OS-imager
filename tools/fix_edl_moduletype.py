#!/usr/bin/env python3
"""Fix bkerler/edl: import ModuleType before its first use.

Some edl versions write `termios: ModuleType | None` before importing
ModuleType, so `edl` raises NameError at import time. This script finds the
installed edlclient package and inserts the import idempotently. Works on
Linux and Windows.

Usage: python3 tools/fix_edl_moduletype.py
"""

import importlib.util
import pathlib
import sys


def main() -> int:
    spec = importlib.util.find_spec("edlclient")
    if spec is None or not spec.submodule_search_locations:
        print("edlclient is not installed (pip install bkerler/edl)", file=sys.stderr)
        return 1

    fixed = 0
    for root in spec.submodule_search_locations:
        for path in pathlib.Path(root).rglob("seriallib.py"):
            text = path.read_text(encoding="utf-8")
            if "termios: ModuleType" not in text:
                continue
            if "from types import ModuleType\ntermios:" in text:
                continue
            index = text.index("termios: ModuleType")
            text = text[:index] + "from types import ModuleType\n" + text[index:]
            path.write_text(text, encoding="utf-8")
            fixed += 1
            print(f"patched {path}")

    if fixed == 0:
        print("nothing to patch (already fixed or different layout)")
    else:
        print(f"done ({fixed} file(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
