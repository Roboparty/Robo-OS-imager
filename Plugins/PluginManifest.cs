namespace RoboOSImager.Plugins;

using System.Text.Json.Serialization;
using RoboOSImager.Providers;

public sealed class PluginManifest
{
    public string Id { get; set; } = string.Empty;
    public string Name { get; set; } = string.Empty;
    public string? Version { get; set; }
    public int ApiVersion { get; set; }

    // "process" (default): exec speaks the JSON-lines protocol.
    // "command": host runs the declared command templates directly.
    public string Kind { get; set; } = "process";

    public string Exec { get; set; } = string.Empty;
    public string? Interpreter { get; set; }
    public string[] Modes { get; set; } = Array.Empty<string>();

    // Unified flow grouping: "board" (default) or "storage".
    public string? Class { get; set; }

    public FlashClass ResolvedClass =>
        string.Equals(Class, "storage", StringComparison.OrdinalIgnoreCase)
            ? FlashClass.Storage
            : FlashClass.Board;

    // Optional OS whitelist: "linux" / "windows" / "macos". Empty = all.
    public string[]? Platforms { get; set; }

    // Optional per-OS overrides. Key is "windows" / "linux" / "macos".
    // Allows a plugin to call a native .exe on Windows while keeping the
    // Linux command in the base manifest.
    public Dictionary<string, PluginOsOverride>? Overrides { get; set; }

    // Upstream tool this plugin wraps. `version` in the manifest is expected to
    // match Tool.Version when the tool has a native version.
    public PluginTool? Tool { get; set; }

    // Optional raster icon (png/jpg/ico) shipped inside the plugin directory.
    public string? Icon { get; set; }

    // Optional UI forms. When present, the GUI renders these directly.
    public List<PluginForm>? Forms { get; set; }

    // Primary SoC this plugin targets (id + display name). Used by the UI's
    // "SoC 选择" dropdown. Variants may override it (see Boards).
    public string? Soc { get; set; }
    public string? SocName { get; set; }

    // Optional explicit board catalog (目标设备). Each entry may carry its own SoC
    // so a single vendor plugin can span several chips (e.g. i.MX 8M -> i.MX 95).
    public List<PluginBoard>? Boards { get; set; }

    // SoC models the vendor tool supports (the primary selection axis). When
    // present the UI lists these; Boards only supply per-board defaults/BL.
    public List<PluginSoc>? Socs { get; set; }

    // Per-board (device) defaults for internal fields (partition/loader/address/...).
    // Key "*" is the fallback for any device. Selected by the `device` option, so
    // internal details auto-fill per board variant instead of being hard-required.
    public Dictionary<string, Dictionary<string, string>>? DeviceDefaults { get; set; }

    [JsonIgnore]
    public string SocLabel => string.IsNullOrWhiteSpace(SocName) ? (Soc ?? Name) : SocName!;

    // Board catalog with a sensible fallback: explicit Boards, else the keys of
    // DeviceDefaults, else the `device` choice list of the primary form.
    [JsonIgnore]
    public IReadOnlyList<BoardInfo> ResolvedBoards
    {
        get
        {
            if (Boards is { Count: > 0 })
                return Boards
                    .Where(b => !string.IsNullOrWhiteSpace(b.Id))
                    .Select(b => new BoardInfo(
                        b.Id!,
                        string.IsNullOrWhiteSpace(b.Name) ? b.Id! : b.Name!,
                        b.Soc ?? Soc,
                        b.SocName ?? SocName))
                    .ToList();

            if (DeviceDefaults is { Count: > 0 })
            {
                var keys = DeviceDefaults.Keys
                    .Where(k => k != "*")
                    .Select(k => new BoardInfo(k, k, Soc, SocName))
                    .ToList();
                if (keys.Count > 0)
                    return keys;
            }

            var form = Forms?.FirstOrDefault(f =>
                f.Id.Equals("flash", StringComparison.OrdinalIgnoreCase) ||
                f.Id.Equals("write", StringComparison.OrdinalIgnoreCase) ||
                f.Id.Equals("spiflash", StringComparison.OrdinalIgnoreCase));
            var device = form?.Fields?.FirstOrDefault(f =>
                f.Name is "device" or "dev" &&
                string.Equals(f.Kind, "choice", StringComparison.OrdinalIgnoreCase));
            if (device?.Choices is { Length: > 0 } choices)
                return choices.Select(c => new BoardInfo(c, c, Soc, SocName)).ToList();

            return Array.Empty<BoardInfo>();
        }
    }

    // SoC list with a fallback: explicit Socs, else the SoCs referenced by
    // Boards, else the top-level Soc/SocName.
    [JsonIgnore]
    public IReadOnlyList<SocInfo> ResolvedSocs
    {
        get
        {
            if (Socs is { Count: > 0 })
                return Socs
                    .Where(s => !string.IsNullOrWhiteSpace(s.Id))
                    .Select(s => new SocInfo(
                        s.Id!,
                        string.IsNullOrWhiteSpace(s.Name) ? s.Id! : s.Name!,
                        s.Family,
                        s.Bl))
                    .ToList();

            var fromBoards = ResolvedBoards
                .Where(b => !string.IsNullOrWhiteSpace(b.Soc))
                .Select(b => new SocInfo(
                    b.Soc!,
                    string.IsNullOrWhiteSpace(b.SocName) ? b.Soc! : b.SocName!))
                .DistinctBy(s => s.Id)
                .ToList();
            if (fromBoards.Count > 0)
                return fromBoards;

            if (!string.IsNullOrWhiteSpace(Soc) || !string.IsNullOrWhiteSpace(SocName))
                return new[] { new SocInfo(Soc ?? SocName!, SocName ?? Soc!) };

            return Array.Empty<SocInfo>();
        }
    }

    // Merge per-board / per-SoC defaults then "*" then form defaults (user
    // options win). Lookup order: board -> soc -> "*".
    public Dictionary<string, string> ApplyDefaults(IReadOnlyDictionary<string, string> options)
    {
        var merged = new Dictionary<string, string>(options);

        if (DeviceDefaults is { Count: > 0 } dd)
        {
            foreach (var key in new[]
                     {
                         merged.TryGetValue("board", out var b) ? b : null,
                         merged.TryGetValue("soc", out var s) ? s : null,
                     })
            {
                if (!string.IsNullOrEmpty(key) && dd.TryGetValue(key!, out var perKey))
                    foreach (var kv in perKey)
                        if (!merged.ContainsKey(kv.Key)) merged[kv.Key] = kv.Value;
            }

            if (dd.TryGetValue("*", out var wild))
                foreach (var kv in wild)
                    if (!merged.ContainsKey(kv.Key)) merged[kv.Key] = kv.Value;
        }

        if (Forms is { Count: > 0 })
            foreach (var form in Forms)
                foreach (var field in form.Fields ?? new List<PluginField>())
                    if (!merged.ContainsKey(field.Name) && !string.IsNullOrEmpty(field.Default))
                        merged[field.Name] = field.Default!;

        return merged;
    }

    // For kind=command: mode -> list of steps, each step a list of argv tokens.
    // Tokens may use {field}, {image}, {assets}, {pluginDir}.
    public Dictionary<string, List<List<string>>>? Commands { get; set; }

    public static string CurrentOsName =>
        OperatingSystem.IsWindows() ? "windows"
        : OperatingSystem.IsMacOS() ? "macos"
        : OperatingSystem.IsLinux() ? "linux"
        : "other";

    public PluginOsOverride? OverrideFor(string os)
    {
        if (Overrides is null)
            return null;
        if (Overrides.TryGetValue(os, out var exact))
            return exact;
        foreach (var pair in Overrides)
            if (string.Equals(pair.Key, os, StringComparison.OrdinalIgnoreCase))
                return pair.Value;
        return null;
    }

    public PluginOsOverride? CurrentOverride => OverrideFor(CurrentOsName);

    public string EffectiveExecFor(string os)
    {
        var value = OverrideFor(os)?.Exec;
        return string.IsNullOrWhiteSpace(value) ? Exec : value;
    }

    public string? EffectiveInterpreterFor(string os)
    {
        var over = OverrideFor(os);
        return over is null ? Interpreter : over.Interpreter ?? Interpreter;
    }

    public Dictionary<string, List<List<string>>>? EffectiveCommandsFor(string os)
        => OverrideFor(os)?.Commands ?? Commands;

    public string EffectiveExec => EffectiveExecFor(CurrentOsName);
    public string? EffectiveInterpreter => EffectiveInterpreterFor(CurrentOsName);
    public Dictionary<string, List<List<string>>>? EffectiveCommands => EffectiveCommandsFor(CurrentOsName);
}

public sealed class PluginOsOverride
{
    public string? Exec { get; set; }
    public string? Interpreter { get; set; }
    public Dictionary<string, List<List<string>>>? Commands { get; set; }
}

public sealed class PluginTool
{
    public string Name { get; set; } = string.Empty;
    public string? Version { get; set; }
    public string? Url { get; set; }
}

public sealed class PluginBoard
{
    public string Id { get; set; } = string.Empty;
    public string? Name { get; set; }
    public string? Soc { get; set; }
    public string? SocName { get; set; }
}

public sealed class PluginSoc
{
    public string Id { get; set; } = string.Empty;
    public string? Name { get; set; }
    public string? Family { get; set; }
    public bool Bl { get; set; } = true;
}

public sealed class PluginForm
{
    public string Id { get; set; } = string.Empty;
    public string? Label { get; set; }
    public List<PluginField>? Fields { get; set; }
}

public sealed class PluginField
{
    public string Name { get; set; } = string.Empty;
    public string? Label { get; set; }
    public string? Kind { get; set; }
    public bool Required { get; set; }
    public string? Default { get; set; }
    public string[]? Choices { get; set; }
}
