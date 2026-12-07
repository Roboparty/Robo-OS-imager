using RoboOSImager.Plugins;
using Xunit;

namespace RoboOSImager.Tests;

public class PluginLoaderTests
{
    [Fact]
    public void DiscoversCommandPluginAndSkipsBadManifest()
    {
        using var temp = new TempDir();

        var good = Path.Combine(temp.Path, "good");
        Directory.CreateDirectory(good);
        File.WriteAllText(Path.Combine(good, "manifest.json"),
            """
            {
              "id": "demo",
              "name": "Demo",
              "apiVersion": 1,
              "kind": "command",
              "modes": ["run"],
              "commands": { "run": [["echo", "hi"]] }
            }
            """);

        var bad = Path.Combine(temp.Path, "bad");
        Directory.CreateDirectory(bad);
        File.WriteAllText(Path.Combine(bad, "manifest.json"), "{ not json");

        var plugins = PluginLoader.Discover(temp.Path);

        var plugin = Assert.Single(plugins);
        Assert.Equal("demo", plugin.Id);
        Assert.IsType<CommandFlashProvider>(plugin);
    }

    [Fact]
    public void SkipsUnsupportedApiVersion()
    {
        using var temp = new TempDir();
        var dir = Path.Combine(temp.Path, "v2");
        Directory.CreateDirectory(dir);
        File.WriteAllText(Path.Combine(dir, "manifest.json"),
            """
            { "id": "x", "name": "X", "apiVersion": 99, "kind": "command", "modes": ["run"],
              "commands": { "run": [["echo"]] } }
            """);

        Assert.Empty(PluginLoader.Discover(temp.Path));
    }

    [Fact]
    public void LoadsPluginEvenWhenPlatformListExcludesCurrentOs()
    {
        using var temp = new TempDir();
        var dir = Path.Combine(temp.Path, "linux-only");
        Directory.CreateDirectory(dir);
        File.WriteAllText(Path.Combine(dir, "manifest.json"),
            """
            { "id": "linux-only", "name": "Linux only", "apiVersion": 1,
              "kind": "command", "platforms": ["plan9"], "modes": ["run"],
              "commands": { "run": [["echo", "hi"]] } }
            """);

        var plugin = Assert.Single(PluginLoader.Discover(temp.Path));
        Assert.Equal("linux-only", plugin.Id);
    }
}
