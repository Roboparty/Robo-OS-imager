using RoboOSImager.Plugins;
using RoboOSImager.Providers;
using Xunit;

namespace RoboOSImager.Tests;

public class CommandFlashProviderTests
{
    [Fact]
    public async Task SubstitutesPlaceholdersAndRuns()
    {
        if (OperatingSystem.IsWindows())
            return;

        using var temp = new TempDir();
        var argsFile = temp.File("args.txt");
        var script = temp.File("fake.sh");
        File.WriteAllText(script, $"#!/bin/sh\nprintf '%s\\n' \"$*\" > '{argsFile}'\n");
        File.SetUnixFileMode(script, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);

        var image = temp.File("img.bin");
        File.WriteAllText(image, "x");

        var manifest = new PluginManifest
        {
            Id = "fake",
            Name = "Fake",
            ApiVersion = 1,
            Kind = "command",
            Modes = new[] { "flash" },
            Commands = new Dictionary<string, List<List<string>>>
            {
                ["flash"] = new()
                {
                    new() { script, "flash", "{partition}", "{image}" },
                },
            },
        };

        var provider = new CommandFlashProvider(manifest, temp.Path);
        var logs = new List<string>();
        await provider.FlashAsync(
            new FlashRequest("flash", image, new Dictionary<string, string> { ["partition"] = "boot" }),
            logs.Add);

        Assert.Equal($"flash boot {image}", File.ReadAllText(argsFile).Trim());
    }

    [Fact]
    public async Task MissingPlaceholderThrows()
    {
        if (OperatingSystem.IsWindows())
            return;

        using var temp = new TempDir();
        var manifest = new PluginManifest
        {
            Id = "fake",
            Name = "Fake",
            ApiVersion = 1,
            Kind = "command",
            Modes = new[] { "flash" },
            Commands = new Dictionary<string, List<List<string>>>
            {
                ["flash"] = new() { new() { "echo", "{missing}" } },
            },
        };

        var provider = new CommandFlashProvider(manifest, temp.Path);
        await Assert.ThrowsAsync<InvalidOperationException>(() =>
            provider.FlashAsync(new FlashRequest("flash", string.Empty, new Dictionary<string, string>()), _ => { }));
    }
}
