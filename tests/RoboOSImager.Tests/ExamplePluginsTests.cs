using System.Text.Json;
using System.Text.RegularExpressions;
using RoboOSImager.Plugins;
using Xunit;

namespace RoboOSImager.Tests;

// Guards the shipped example plugins: every manifest must stay loadable and
// carry its own version, and the on-disk files referenced by manifests must
// exist. Runs on every `dotnet test` (also in CI on Linux + Windows).
public class ExamplePluginsTests
{
    private static readonly Regex Semver = new(
        @"^(?:v?\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.\-]+)?|[0-9a-f]{7,40}|v?\d+(?:\.\d+)*-\d+-g[0-9a-f]{7,40}(?:-dirty)?)$");
    private static readonly HashSet<string> Platforms = new() { "linux", "windows", "macos" };

    [Fact]
    public void AllExamplePluginsAreValid()
    {
        var root = FindPluginsRoot();
        Assert.False(root is null, "examples/plugins not found next to the test output");

        var dirs = Directory.GetDirectories(root!)
            .Where(dir => File.Exists(Path.Combine(dir, "manifest.json")))
            .ToList();

        Assert.True(dirs.Count >= 10, $"expected the bundled plugin set, found {dirs.Count}");

        var ids = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };

        foreach (var dir in dirs)
        {
            var folder = Path.GetFileName(dir);
            var manifest = JsonSerializer.Deserialize<PluginManifest>(
                File.ReadAllText(Path.Combine(dir, "manifest.json")), options);
            Assert.NotNull(manifest);

            Assert.Equal(folder, manifest!.Id);
            Assert.True(ids.Add(manifest.Id), $"duplicate plugin id {manifest.Id}");
            Assert.False(string.IsNullOrWhiteSpace(manifest.Name));
            Assert.Matches(Semver, manifest.Version ?? string.Empty);
            Assert.Equal(PluginLoader.SupportedApiVersion, manifest.ApiVersion);
            Assert.NotEmpty(manifest.Modes);

            if (manifest.Tool is not null)
            {
                Assert.False(string.IsNullOrWhiteSpace(manifest.Tool.Name));
                if (!string.IsNullOrWhiteSpace(manifest.Tool.Version))
                    Assert.Equal(manifest.Version, manifest.Tool.Version);
            }

            Assert.False(string.IsNullOrWhiteSpace(manifest.Icon),
                $"{manifest.Id}: icon is required");
            Assert.True(File.Exists(Path.Combine(dir, manifest.Icon!)),
                $"{manifest.Id}: icon file missing: {manifest.Icon}");

            foreach (var platform in manifest.Platforms ?? Array.Empty<string>())
                Assert.Contains(platform, Platforms);

            if (string.Equals(manifest.Kind, "command", StringComparison.OrdinalIgnoreCase))
            {
                var commands = manifest.EffectiveCommandsFor(PluginManifest.CurrentOsName);
                Assert.NotNull(commands);
                Assert.NotEmpty(commands!);
                foreach (var mode in manifest.Modes)
                    Assert.True(commands!.ContainsKey(mode),
                        $"{manifest.Id}: no command template for mode '{mode}'");
            }
            else
            {
                var exec = manifest.EffectiveExecFor(PluginManifest.CurrentOsName);
                Assert.False(string.IsNullOrWhiteSpace(exec));
                Assert.True(File.Exists(Path.Combine(dir, exec)),
                    $"{manifest.Id}: exec file missing: {exec}");
            }
        }
    }

    [Fact]
    public void EveryPluginCarriesItsOwnVersion()
    {
        var root = FindPluginsRoot();
        Assert.False(root is null, "examples/plugins not found next to the test output");

        foreach (var manifestPath in Directory.EnumerateFiles(root!, "manifest.json",
                     SearchOption.AllDirectories))
        {
            var manifest = JsonSerializer.Deserialize<PluginManifest>(
                File.ReadAllText(manifestPath),
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });

            Assert.NotNull(manifest);
            Assert.False(string.IsNullOrWhiteSpace(manifest!.Version),
                $"{manifestPath}: plugin version is required");
            Assert.Matches(Semver, manifest.Version!);
        }
    }

    private static string? FindPluginsRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            var candidate = Path.Combine(dir.FullName, "examples", "plugins");
            if (Directory.Exists(candidate))
                return candidate;
            dir = dir.Parent;
        }

        return null;
    }
}
