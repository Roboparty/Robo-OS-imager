namespace RoboOSImager.Plugins;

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

    // Optional OS whitelist: "linux" / "windows" / "macos". Empty = all.
    public string[]? Platforms { get; set; }

    // Optional UI forms. When present, the GUI renders these directly.
    public List<PluginForm>? Forms { get; set; }

    // For kind=command: mode -> list of steps, each step a list of argv tokens.
    // Tokens may use {field}, {image}, {assets}, {pluginDir}.
    public Dictionary<string, List<List<string>>>? Commands { get; set; }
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
