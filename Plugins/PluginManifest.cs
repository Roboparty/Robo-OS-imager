namespace RoboOSImager.Plugins;

public sealed class PluginManifest
{
    public string Id { get; set; } = string.Empty;
    public string Name { get; set; } = string.Empty;
    public int ApiVersion { get; set; }
    public string Exec { get; set; } = string.Empty;
    public string? Interpreter { get; set; }
    public string[] Modes { get; set; } = Array.Empty<string>();

    // Optional UI forms. When present, the GUI renders these directly.
    public List<PluginForm>? Forms { get; set; }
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
