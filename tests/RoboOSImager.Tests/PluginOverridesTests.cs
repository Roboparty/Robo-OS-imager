using System.Text.Json;
using RoboOSImager.Plugins;
using Xunit;

namespace RoboOSImager.Tests;

public class PluginOverridesTests
{
    private static PluginManifest Parse(string json) =>
        JsonSerializer.Deserialize<PluginManifest>(json,
            new JsonSerializerOptions { PropertyNameCaseInsensitive = true })!;

    [Fact]
    public void WindowsOverrideReplacesCommands()
    {
        var manifest = Parse("""
            {
              "id": "demo", "name": "Demo", "apiVersion": 1,
              "kind": "command", "platforms": ["linux", "windows"], "modes": ["flash"],
              "commands": { "flash": [["sudo", "flash.sh", "{image}"]] },
              "overrides": {
                "windows": { "commands": { "flash": [["flash.bat", "{image}"]] } }
              }
            }
            """);

        var linux = manifest.EffectiveCommandsFor("linux")!;
        var windows = manifest.EffectiveCommandsFor("windows")!;

        Assert.Equal("sudo", linux["flash"][0][0]);
        Assert.Equal("flash.bat", windows["flash"][0][0]);
    }

    [Fact]
    public void WindowsOverrideReplacesExecAndInterpreter()
    {
        var manifest = Parse("""
            {
              "id": "demo", "apiVersion": 1, "kind": "process",
              "exec": "tool", "interpreter": "python3",
              "overrides": { "windows": { "exec": "tool.exe", "interpreter": "" } }
            }
            """);

        Assert.Equal("tool", manifest.EffectiveExecFor("linux"));
        Assert.Equal("python3", manifest.EffectiveInterpreterFor("linux"));
        Assert.Equal("tool.exe", manifest.EffectiveExecFor("windows"));
        Assert.Equal("", manifest.EffectiveInterpreterFor("windows"));
    }

    [Fact]
    public void FallsBackToBaseWhenOsOverrideIsMissing()
    {
        var manifest = Parse("""
            {
              "id": "demo", "apiVersion": 1, "kind": "command",
              "commands": { "run": [["echo", "hi"]] }
            }
            """);

        Assert.Equal("echo", manifest.EffectiveCommandsFor("windows")!["run"][0][0]);
        Assert.Equal("echo", manifest.EffectiveCommandsFor("linux")!["run"][0][0]);
    }
}
