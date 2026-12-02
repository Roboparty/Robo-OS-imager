namespace RoboOSImager.Plugins;

public sealed class PluginManifest
{
    public string Id { get; set; } = string.Empty;
    public string Name { get; set; } = string.Empty;
    public int ApiVersion { get; set; }
    public string Exec { get; set; } = string.Empty;
    public string? Interpreter { get; set; }
    public string[] Modes { get; set; } = Array.Empty<string>();
}
