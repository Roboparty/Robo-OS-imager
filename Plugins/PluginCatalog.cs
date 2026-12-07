using System.Text.Json;
using RoboOSImager.Providers;

namespace RoboOSImager.Plugins;

public enum PluginStatus
{
    Loaded,
    Untested,
    Invalid,
}

public sealed record InstalledPlugin(
    string Id,
    string Name,
    string? Version,
    int ApiVersion,
    string Kind,
    IReadOnlyList<string> Platforms,
    IReadOnlyList<string> Modes,
    string Directory,
    PluginStatus Status,
    string? Error,
    string? ToolName = null,
    string? IconPath = null);

// Read-only view of what is on disk, including plugins the loader would skip
// or reject. Used by the GUI plugin manager; never throws on bad manifests.
public static class PluginCatalog
{
    public static string Root => PluginLoader.DefaultRoot;

    public static string CurrentPlatform =>
        OperatingSystem.IsWindows() ? "windows"
        : OperatingSystem.IsMacOS() ? "macos"
        : OperatingSystem.IsLinux() ? "linux"
        : "other";

    public static IReadOnlyList<InstalledPlugin> Scan(string? root = null)
    {
        var dir = root ?? Root;
        if (!Directory.Exists(dir))
            return Array.Empty<InstalledPlugin>();

        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        var result = new List<InstalledPlugin>();

        foreach (var manifestPath in Directory.EnumerateFiles(dir, "manifest.json",
                     SearchOption.AllDirectories))
        {
            var pluginDir = Path.GetDirectoryName(Path.GetFullPath(manifestPath))!;
            var folderName = Path.GetFileName(pluginDir);

            try
            {
                var m = JsonSerializer.Deserialize<PluginManifest>(
                            File.ReadAllText(manifestPath), options)
                        ?? throw new InvalidDataException("empty manifest");

                if (m.ApiVersion != PluginLoader.SupportedApiVersion)
                    throw new InvalidDataException(
                        $"unsupported apiVersion {m.ApiVersion} (host supports {PluginLoader.SupportedApiVersion})");
                if (string.IsNullOrWhiteSpace(m.Id))
                    throw new InvalidDataException("manifest needs id");

                var isCommand = string.Equals(m.Kind, "command", StringComparison.OrdinalIgnoreCase);
                if (isCommand && (m.EffectiveCommands is null || m.EffectiveCommands.Count == 0))
                    throw new InvalidDataException("command plugin needs commands");
                if (!isCommand && string.IsNullOrWhiteSpace(m.EffectiveExec))
                    throw new InvalidDataException("process plugin needs exec");

                var platforms = m.Platforms ?? Array.Empty<string>();
                var untested = platforms.Length > 0 &&
                               !platforms.Contains(CurrentPlatform, StringComparer.OrdinalIgnoreCase);

                string? iconPath = null;
                if (!string.IsNullOrWhiteSpace(m.Icon))
                {
                    var candidate = Path.Combine(pluginDir, m.Icon!);
                    if (File.Exists(candidate))
                        iconPath = candidate;
                }

                result.Add(new InstalledPlugin(
                    m.Id,
                    string.IsNullOrWhiteSpace(m.Name) ? m.Id : m.Name,
                    m.Version,
                    m.ApiVersion,
                    isCommand ? "command" : "process",
                    platforms,
                    m.Modes ?? Array.Empty<string>(),
                    pluginDir,
                    untested ? PluginStatus.Untested : PluginStatus.Loaded,
                    null,
                    string.IsNullOrWhiteSpace(m.Tool?.Name) ? null : m.Tool!.Name,
                    iconPath));
            }
            catch (Exception ex)
            {
                result.Add(new InstalledPlugin(
                    folderName,
                    folderName,
                    null,
                    0,
                    "-",
                    Array.Empty<string>(),
                    Array.Empty<string>(),
                    pluginDir,
                    PluginStatus.Invalid,
                    ex.Message));
            }
        }

        return result
            .OrderBy(p => p.Name, StringComparer.OrdinalIgnoreCase)
            .ToList();
    }
}
