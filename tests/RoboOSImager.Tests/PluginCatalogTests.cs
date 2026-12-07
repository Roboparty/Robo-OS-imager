using RoboOSImager.Plugins;
using Xunit;

namespace RoboOSImager.Tests;

public class PluginCatalogTests
{
    [Fact]
    public void ClassifiesLoadedSkippedAndInvalidManifests()
    {
        using var temp = new TempDir();

        WritePlugin(temp, "good",
            """
            { "id": "good", "name": "Good", "version": "1.2.3", "apiVersion": 1,
              "kind": "command", "modes": ["run"],
              "commands": { "run": [["echo", "hi"]] } }
            """);

        WritePlugin(temp, "other-os",
            """
            { "id": "other-os", "name": "Other OS", "apiVersion": 1,
              "kind": "command", "platforms": ["plan9"], "modes": ["run"],
              "commands": { "run": [["echo", "hi"]] } }
            """);

        WritePlugin(temp, "broken",
            """
            { "id": "broken", "name": "Broken", "apiVersion": 99,
              "kind": "command", "modes": ["run"],
              "commands": { "run": [["echo"]] } }
            """);

        var plugins = PluginCatalog.Scan(temp.Path);

        Assert.Equal(3, plugins.Count);

        var good = Assert.Single(plugins, p => p.Id == "good");
        Assert.Equal(PluginStatus.Loaded, good.Status);
        Assert.Equal("1.2.3", good.Version);
        Assert.Equal("command", good.Kind);

        var otherOs = Assert.Single(plugins, p => p.Id == "other-os");
        Assert.Equal(PluginStatus.Untested, otherOs.Status);

        var broken = Assert.Single(plugins, p => p.Id == "broken");
        Assert.Equal(PluginStatus.Invalid, broken.Status);
        Assert.Contains("apiVersion", broken.Error);
    }

    [Fact]
    public void ReturnsEmptyForMissingRoot()
    {
        var missing = Path.Combine(Path.GetTempPath(), "robo-os-missing-" + Guid.NewGuid().ToString("N"));
        Assert.Empty(PluginCatalog.Scan(missing));
    }

    private static void WritePlugin(TempDir temp, string folder, string json)
    {
        var dir = Path.Combine(temp.Path, folder);
        Directory.CreateDirectory(dir);
        File.WriteAllText(Path.Combine(dir, "manifest.json"), json);
    }
}
