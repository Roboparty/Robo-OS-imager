namespace RoboOSImager.Plugins;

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

    // Per-board (device) defaults for internal fields (partition/loader/address/...).
    // Key "*" is the fallback for any device. Selected by the `device` option, so
    // internal details auto-fill per board variant instead of being hard-required.
    public Dictionary<string, Dictionary<string, string>>? DeviceDefaults { get; set; }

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
