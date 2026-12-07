#!/usr/bin/env python3
"""Validate, version and package the example plugins.

Unified plugin build entry point (Linux / macOS / Windows):

    python tools/build_plugins.py --check          # validate only
    python tools/build_plugins.py                 # validate + package to dist/plugins
    python tools/build_plugins.py --set-version 0.1.0
    python tools/build_plugins.py --check --json  # machine-readable report

Validation covers: manifest schema, id/folder match, semver, apiVersion,
platforms, modes/forms, command tokens, exec files, Python syntax.

Packaging writes dist/plugins/<id>-<version>.zip and dist/plugins/index.json.
"""

from __future__ import annotations

import argparse
import os
import hashlib
import json
import py_compile
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = ROOT / "examples" / "plugins"
DIST_DIR = ROOT / "dist" / "plugins"

SUPPORTED_API = 1
PLATFORMS = {"linux", "windows", "macos"}
KINDS = {"process", "command"}
FIELD_KINDS = {"file", "text", "bool", "choice"}
TOKEN = re.compile(r"\{([A-Za-z0-9_.\-]+)\}")
VERSION_RE = re.compile(
    r"^(?:"
    r"v?\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.\-]+)?"          # 1.32 / 1.4.0 / v1.4.2
    r"|[0-9a-f]{7,40}"                                   # git describe --always
    r"|v?\d+(?:\.\d+)*-\d+-g[0-9a-f]{7,40}(?:-dirty)?"  # tag-N-gsha
    r")$"
)
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
BUILTIN_TOKENS = {"image", "assets", "pluginDir"}


def current_platforms() -> list[str]:
    return sorted(PLATFORMS)


def load_manifest(path: Path) -> dict:
    with path.open(encoding="utf-8-sig") as fh:
        return json.load(fh)


def effective(manifest: dict, os_name: str) -> tuple[str, str | None, dict]:
    override = (manifest.get("overrides") or {}).get(os_name) or {}
    exec_name = override.get("exec") or manifest.get("exec") or ""
    interpreter = override["interpreter"] if "interpreter" in override else manifest.get("interpreter")
    commands = override.get("commands") or manifest.get("commands") or {}
    return exec_name, interpreter, commands


def validate(plugin_dir: Path) -> list[str]:
    errors: list[str] = []
    manifest_path = plugin_dir / "manifest.json"
    if not manifest_path.is_file():
        return [f"{plugin_dir.name}: missing manifest.json"]

    try:
        manifest = load_manifest(manifest_path)
    except json.JSONDecodeError as exc:
        return [f"{plugin_dir.name}: invalid JSON: {exc}"]

    def err(message: str) -> None:
        errors.append(f"{plugin_dir.name}: {message}")

    plugin_id = str(manifest.get("id") or "")
    if not plugin_id:
        err("manifest needs id")
    elif plugin_id != plugin_dir.name:
        err(f"id '{plugin_id}' does not match folder '{plugin_dir.name}'")
    elif not SLUG.match(plugin_id):
        err(f"id '{plugin_id}' is not a lowercase slug")

    if not str(manifest.get("name") or "").strip():
        err("manifest needs name")

    version = str(manifest.get("version") or "")
    if not VERSION_RE.match(version):
        err(f"version '{version or '<missing>'}' must be a version (semver, git describe or commit)")

    tool = manifest.get("tool")
    if tool is not None:
        if not isinstance(tool, dict):
            err("tool must be an object")
        else:
            if not str(tool.get("name") or "").strip():
                err("tool.name is required")
            tool_version = str(tool.get("version") or "")
            if tool_version:
                if not VERSION_RE.match(tool_version):
                    err(f"tool.version '{tool_version}' is not a valid version")
                elif tool_version != version:
                    err(f"tool.version '{tool_version}' must equal plugin version '{version}'")

    icon = str(manifest.get("icon") or "").strip()
    if not icon:
        err("icon is required (png/jpg/ico inside the plugin folder)")
    else:
        icon_path = plugin_dir / icon
        if not icon_path.is_file():
            err(f"icon not found: {icon}")
        elif icon_path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".ico"}:
            err(f"icon must be png/jpg/ico, got '{icon_path.suffix}'")

    if manifest.get("apiVersion") != SUPPORTED_API:
        err(f"apiVersion {manifest.get('apiVersion')} unsupported (host supports {SUPPORTED_API})")

    kind = str(manifest.get("kind") or "process").lower()
    if kind not in KINDS:
        err(f"unknown kind '{kind}'")

    declared_platforms = manifest.get("platforms") or []
    if not isinstance(declared_platforms, list):
        err("platforms must be a list")
        declared_platforms = []
    if declared_platforms:
        unknown = set(declared_platforms) - PLATFORMS
        if unknown:
            err(f"unknown platforms: {', '.join(sorted(unknown))}")
        if len(set(declared_platforms)) != len(declared_platforms):
            err("platforms contains duplicates")
    platforms = declared_platforms or sorted(PLATFORMS)

    overrides = manifest.get("overrides") or {}
    for os_name in overrides:
        if os_name not in platforms:
            err(f"override for '{os_name}' is not listed in platforms")

    modes = manifest.get("modes") or []
    if not isinstance(modes, list) or not modes:
        err("modes must be a non-empty list")
    elif len(set(modes)) != len(modes):
        err("modes contains duplicates")

    forms = manifest.get("forms")
    form_fields: dict[str, set[str]] = {}
    if forms is not None:
        if not isinstance(forms, list) or not forms:
            err("forms must be a non-empty list when present")
        else:
            seen_forms: set[str] = set()
            for form in forms:
                form_id = str(form.get("id") or "")
                if not form_id:
                    err("form is missing id")
                    continue
                if form_id in seen_forms:
                    err(f"duplicate form id '{form_id}'")
                seen_forms.add(form_id)
                if form_id not in modes:
                    err(f"form '{form_id}' is not a declared mode")
                names: set[str] = set()
                for field in form.get("fields") or []:
                    name = str(field.get("name") or "")
                    if not name:
                        err(f"form '{form_id}': field is missing name")
                        continue
                    if name in names:
                        err(f"form '{form_id}': duplicate field '{name}'")
                    names.add(name)
                    field_kind = str(field.get("kind") or "text").lower()
                    if field_kind not in FIELD_KINDS:
                        err(f"form '{form_id}': field '{name}' has unknown kind '{field_kind}'")
                    if field_kind == "choice" and not field.get("choices"):
                        err(f"form '{form_id}': choice field '{name}' needs choices")
                form_fields[form_id] = names
            missing_forms = set(modes) - seen_forms
            if missing_forms:
                err(f"modes without a form: {', '.join(sorted(missing_forms))}")

    for os_name in platforms:
        exec_name, interpreter, commands = effective(manifest, os_name)
        if kind == "command":
            if not commands:
                err(f"{os_name}: command plugin needs commands")
                continue
            for mode, steps in commands.items():
                if mode not in modes and mode != "detect":
                    err(f"{os_name}: command mode '{mode}' is not declared in modes")
                if not steps:
                    err(f"{os_name}: command '{mode}' has no steps")
                if mode == "detect":
                    # detect is an internal command; it may reuse any form's fields.
                    allowed = set().union(*form_fields.values()) | BUILTIN_TOKENS if form_fields else BUILTIN_TOKENS
                else:
                    allowed = form_fields.get(mode, set()) | BUILTIN_TOKENS
                for step in steps:
                    if not step:
                        err(f"{os_name}: command '{mode}' contains an empty step")
                        continue
                    for token in step:
                        for name in TOKEN.findall(token):
                            if name not in allowed:
                                err(f"{os_name}: command '{mode}' uses unknown token "
                                    f"'{{{name}}}' (not a field of form '{mode}')")
        else:
            if not exec_name:
                err(f"{os_name}: process plugin needs exec")
            elif not (plugin_dir / exec_name).is_file():
                err(f"{os_name}: exec file not found: {exec_name}")
            if interpreter is not None and not str(interpreter).strip():
                err(f"{os_name}: interpreter must be omitted or non-empty")

    py_files = sorted(plugin_dir.rglob("*.py"))
    for py_file in py_files:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                py_compile.compile(str(py_file), cfile=str(Path(tmp) / "out.pyc"), doraise=True)
        except py_compile.PyCompileError as exc:
            err(f"python syntax error in {py_file.relative_to(plugin_dir)}: {exc.msg}")

    return errors


def manifest_files() -> list[Path]:
    return sorted(PLUGINS_DIR.glob("*/manifest.json"))


def set_version(version: str, only_missing: bool = False) -> int:
    changed = 0
    for manifest_path in manifest_files():
        manifest = load_manifest(manifest_path)
        current = manifest.get("version")
        if only_missing:
            if current:
                continue
        elif current == version:
            continue
        manifest["version"] = version
        with manifest_path.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(manifest, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        changed += 1
        print(f"version -> {version}: {manifest_path.parent.name}")
    print(f"{changed} manifest(s) updated")
    return 0


# Mirrors qdl's meson logic: VERSION if set, otherwise `git describe --always`
# resolved from the pinned commit in tools/tools.lock.json.
def sync_tool_versions() -> int:
    lock_path = ROOT / "tools" / "tools.lock.json"
    if not lock_path.is_file():
        print(f"lock file not found: {lock_path}", file=sys.stderr)
        return 2

    lock = json.loads(lock_path.read_text(encoding="utf-8-sig"))
    sources = lock.get("source") or {}
    override = (os.environ.get("VERSION") or "").strip()
    changed = 0

    for manifest_path in manifest_files():
        manifest = load_manifest(manifest_path)
        tool = manifest.get("tool") or {}
        if tool.get("versionFrom") != "git-describe":
            continue

        source = sources.get(tool.get("name") or manifest.get("id"))
        if not source or not source.get("commit"):
            print(f"skip {manifest_path.parent.name}: no pinned commit", file=sys.stderr)
            continue

        version = override or str(source["commit"])[:7]
        if manifest.get("version") == version and tool.get("version") == version:
            continue

        manifest["version"] = version
        tool["version"] = version
        manifest["tool"] = tool
        with manifest_path.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(manifest, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        changed += 1
        print(f"git-describe -> {version}: {manifest_path.parent.name}")

    source_name = "VERSION env" if override else "tools.lock.json"
    print(f"{changed} manifest(s) synced from {source_name}")
    return 0


def package() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    for stale in DIST_DIR.glob("*.zip"):
        stale.unlink()
    index = {"schema": 1, "plugins": []}
    for plugin_dir in sorted(p for p in PLUGINS_DIR.iterdir() if p.is_dir()):
        manifest_path = plugin_dir / "manifest.json"
        if not manifest_path.is_file():
            continue
        manifest = load_manifest(manifest_path)
        version = manifest.get("version", "0.0.0")
        archive_name = f"{manifest['id']}-{version}.zip"
        archive_path = DIST_DIR / archive_name
        if archive_path.exists():
            archive_path.unlink()
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for file in sorted(plugin_dir.rglob("*")):
                if file.is_file():
                    zf.write(file, file.relative_to(plugin_dir).as_posix())
        digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        index["plugins"].append({
            "id": manifest["id"],
            "name": manifest.get("name", manifest["id"]),
            "version": version,
            "apiVersion": manifest.get("apiVersion"),
            "kind": manifest.get("kind", "process"),
            "platforms": manifest.get("platforms", []),
            "modes": manifest.get("modes", []),
            "archive": archive_name,
            "sha256": digest,
            "size": archive_path.stat().st_size,
        })
        print(f"packed {archive_name} ({archive_path.stat().st_size} bytes)")
    (DIST_DIR / "index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {DIST_DIR / 'index.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="validate only, do not package")
    parser.add_argument("--json", action="store_true", help="print JSON report")
    parser.add_argument("--set-version", metavar="X.Y.Z", help="rewrite version in all manifests")
    parser.add_argument("--fill-version", metavar="X.Y.Z",
                        help="set version only where the manifest has none")
    parser.add_argument("--sync-tool-versions", action="store_true",
                        help="derive git-describe tool versions from tools/tools.lock.json "
                             "(env VERSION overrides)")
    args = parser.parse_args()

    if args.set_version:
        if not VERSION_RE.match(args.set_version):
            print(f"invalid version: {args.set_version}", file=sys.stderr)
            return 2
        set_version(args.set_version)

    if args.fill_version:
        if not VERSION_RE.match(args.fill_version):
            print(f"invalid version: {args.fill_version}", file=sys.stderr)
            return 2
        set_version(args.fill_version, only_missing=True)

    if args.sync_tool_versions:
        rc = sync_tool_versions()
        if rc:
            return rc

    if not PLUGINS_DIR.is_dir():
        print(f"plugins directory not found: {PLUGINS_DIR}", file=sys.stderr)
        return 2

    plugin_dirs = sorted(p for p in PLUGINS_DIR.iterdir() if p.is_dir())
    if not plugin_dirs:
        print("no plugins found", file=sys.stderr)
        return 2

    errors: list[str] = []
    try:
        manifests = [load_manifest(p / "manifest.json") for p in plugin_dirs
                     if (p / "manifest.json").is_file()]
        ids = [str(m.get("id") or "") for m in manifests]
        if len(set(ids)) != len(ids):
            errors.append("duplicate plugin ids: " + ", ".join(sorted(
                {i for i in ids if ids.count(i) > 1})))
    except json.JSONDecodeError as exc:
        errors.append(f"invalid manifest JSON: {exc}")

    report = []
    for plugin_dir in plugin_dirs:
        plugin_errors = validate(plugin_dir)
        errors.extend(plugin_errors)
        report.append({
            "id": plugin_dir.name,
            "status": "error" if plugin_errors else "ok",
            "errors": plugin_errors,
        })

    if args.json:
        print(json.dumps({"plugins": report, "errors": errors}, indent=2, ensure_ascii=False))
    else:
        width = max(len(item["id"]) for item in report)
        for item in report:
            print(f"{item['id']:<{width}}  {item['status'].upper()}")
            for message in item["errors"]:
                print(f"  ! {message}")
        print()
        if errors:
            print(f"{len(errors)} error(s)", file=sys.stderr)
        else:
            print(f"{len(report)} plugin(s) OK")

    if errors:
        return 1
    if not args.check:
        return package()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
