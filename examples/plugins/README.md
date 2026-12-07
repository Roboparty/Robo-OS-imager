# Example plugins

Each subdirectory is one plugin. The directory name must equal the `id` in
`manifest.json`.

```
examples/plugins/<id>/
  manifest.json      required
  icon.png           required, 64x64 recommended (png/jpg/ico)
  *.py / *.exe/...   scripts or assets referenced by the manifest
```

See `docs/PLUGINS.md` for the manifest format. On Windows a plugin may add a
per-OS block so the same plugin calls a native executable there:

```json
"platforms": ["linux", "windows"],
"overrides": {
  "windows": {
    "exec": "tool.exe",
    "commands": { "flash": [["tool.exe", "{image}"]] }
  }
}
```

## Versioning

Every plugin carries its own `version` in `manifest.json`, and that version is
the **native version of the flashing tool it wraps**:

- `version` - upstream tool version, e.g. `rkdeveloptool 1.32`, `xfel 1.4.0`,
  `tegrarcm 1.8`, `spd_dump 1.20260403`. Tools without tagged releases use the
  same scheme as upstream: `qdl` is versioned with `git describe --always`
  (short commit), resolved from `tools/tools.lock.json`.
- `tool` - provenance block: `{ "name": "...", "version": "...", "url": "..." }`.
  When `tool.version` is present it must equal the plugin `version`. A
  `"versionFrom": "git-describe"` entry makes the build script derive both
  fields from the pinned commit (`VERSION` env overrides it, mirroring meson's
  `-DVERSION`).
- `apiVersion` - host contract, currently `1`. Only bumped when the host changes
  in a way that breaks existing manifests.
- The app version (`RoboOSImager.csproj <Version>`) is unrelated; plugin tabs
  show `tool vX.Y.Z` and the plugin manager shows `tool: <name> v<version>`.

Upstream releases are tracked manually; the plugin layer changes (forms,
Windows overrides) do not bump the tool version and are tracked by git.
`--set-version` is available for a deliberate repo-wide release.

## Validate and package

The unified build entry point is `tools/build_plugins.py` (Linux, macOS, Windows):

```bash
python tools/build_plugins.py --check            # validate only
python tools/build_plugins.py                    # validate + package
python tools/build_plugins.py --check --json     # machine-readable report
python tools/build_plugins.py --fill-version 0.1.0   # only fill missing versions
python tools/build_plugins.py --sync-tool-versions   # git-describe versions (qdl)
python tools/build_plugins.py --set-version 0.1.0    # force all versions
```

`--check` is also wired into CI (`.github/workflows/ci.yml`).

Validation rules:

- `manifest.json` parses, `id` equals the folder and is a lowercase slug;
- `icon` points at an existing png/jpg/ico file inside the plugin folder;
- `name` is present, `version` is a version string (and equals `tool.version`
  when the latter is present), `apiVersion` is `1`;
- `kind` is `process` or `command`; `platforms` only contains
  `linux` / `windows` / `macos`;
- `modes` and `forms` are non-empty, form ids are declared modes, field names
  are unique, `choice` fields have `choices`;
- command templates exist for every mode on every supported OS, and any
  `{token}` must be a field of that mode (or `{image}`, `{assets}`,
  `{pluginDir}`);
- `process` plugins point at an existing `exec` file (per OS override included);
- every `*.py` file compiles.

Packaging writes:

```
dist/plugins/<id>-<version>.zip     # plugin folder at the zip root
dist/plugins/index.json             # id, name, version, apiVersion, kind,
                                    # platforms, modes, sha256, size
```

The ZIP layout matches what the app's **Plugins → 从 ZIP 安装** expects.
