using System.Text.Json;
using RoboOSImager.Providers;

namespace RoboOSImager.Plugins;

public static class PluginLoader
{
    public const int SupportedApiVersion = 1;

    public static string DefaultRoot =>
        Environment.GetEnvironmentVariable("ROBOOSIMAGER_PLUGINS")
        ?? Path.Combine(AppContext.BaseDirectory, "plugins");

    // Discovers plugins/<id>/manifest.json. Bad manifests are skipped with a
    // message on stderr, never thrown to the caller.
    public static IReadOnlyList<IFlashProvider> Discover(string? root = null)
    {
        var dir = root ?? DefaultRoot;
        if (!Directory.Exists(dir))
            return Array.Empty<IFlashProvider>();

        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        var providers = new List<IFlashProvider>();

        foreach (var manifestPath in Directory.EnumerateFiles(dir, "manifest.json", SearchOption.AllDirectories))
        {
            try
            {
                var manifest = JsonSerializer.Deserialize<PluginManifest>(
                    File.ReadAllText(manifestPath), options);
                if (manifest is null)
                    throw new InvalidDataException("empty manifest");
                if (manifest.ApiVersion != SupportedApiVersion)
                    throw new InvalidDataException(
                        $"unsupported apiVersion {manifest.ApiVersion} (host supports {SupportedApiVersion})");
                if (string.IsNullOrWhiteSpace(manifest.Id))
                    throw new InvalidDataException("manifest needs id");

                // Platform support is advisory only: every valid plugin is
                // loaded on every OS and invoked natively. Whether the tool
                // exists is reported by the provider at run time.
                var pluginDir = Path.GetDirectoryName(Path.GetFullPath(manifestPath))!;
                if (string.Equals(manifest.Kind, "command", StringComparison.OrdinalIgnoreCase))
                {
                    if (manifest.EffectiveCommands is null || manifest.EffectiveCommands.Count == 0)
                        throw new InvalidDataException("command plugin needs commands");
                    providers.Add(new CommandFlashProvider(manifest, pluginDir));
                }
                else
                {
                    if (string.IsNullOrWhiteSpace(manifest.EffectiveExec))
                        throw new InvalidDataException("process plugin needs exec");
                    providers.Add(new ProcessFlashProvider(manifest, pluginDir));
                }
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"plugin {manifestPath}: {ex.Message}");
            }
        }

        return providers;
    }
}
