using System.Text.Json;
using RoboOSImager.Plugins;
using Xunit;

namespace RoboOSImager.Tests;

// Guards the two-axis selection model: SoC -> board variant -> per-board defaults.
public class PluginBoardsTests
{
    [Fact]
    public void ResolvedBoardsUseExplicitCatalogAndPerBoardSoc()
    {
        var manifest = new PluginManifest
        {
            Soc = "mt8390",
            SocName = "MediaTek Genio 700 (MT8390)",
            Boards = new List<PluginBoard>
            {
                new() { Id = "x8390", Name = "X8390 EVK" },
                new() { Id = "nio12l", Name = "Radxa NIO 12L", Soc = "mt8395", SocName = "Genio 1200" },
            },
        };

        var boards = manifest.ResolvedBoards;

        Assert.Equal(2, boards.Count);
        Assert.Equal("x8390", boards[0].Id);
        Assert.Equal("mt8390", boards[0].Soc);
        Assert.Equal("mt8395", boards[1].Soc);
        Assert.Equal("Genio 1200", boards[1].SocName);
    }

    [Fact]
    public void ResolvedBoardsFallBackToDeviceDefaultKeys()
    {
        var manifest = new PluginManifest
        {
            Soc = "rk3588",
            DeviceDefaults = new Dictionary<string, Dictionary<string, string>>
            {
                ["*"] = new() { ["storage"] = "emmc" },
                ["orangepi5plus"] = new() { ["storage"] = "sd" },
            },
        };

        var board = Assert.Single(manifest.ResolvedBoards);

        Assert.Equal("orangepi5plus", board.Id);
        Assert.Equal("rk3588", board.Soc);
    }

    [Fact]
    public void ResolvedBoardsFallBackToDeviceChoices()
    {
        var manifest = new PluginManifest
        {
            Modes = new[] { "flash" },
            Soc = "t234",
            Forms = new List<PluginForm>
            {
                new()
                {
                    Id = "flash",
                    Fields = new List<PluginField>
                    {
                        new() { Name = "device", Kind = "choice", Choices = new[] { "orin-nx", "orin-nano" } },
                    },
                },
            },
        };

        var boards = manifest.ResolvedBoards;

        Assert.Equal(new[] { "orin-nx", "orin-nano" }, boards.Select(b => b.Id));
    }

    [Fact]
    public void ApplyDefaultsPrefersBoardThenWildcardThenFormDefault()
    {
        var manifest = new PluginManifest
        {
            Modes = new[] { "flash" },
            Forms = new List<PluginForm>
            {
                new()
                {
                    Id = "flash",
                    Fields = new List<PluginField>
                    {
                        new() { Name = "image", Kind = "file", Required = true },
                        new() { Name = "loader", Kind = "text" },
                        new() { Name = "storage", Kind = "choice", Default = "emmc" },
                        new() { Name = "tool", Kind = "text", Default = "tool" },
                    },
                },
            },
            DeviceDefaults = new Dictionary<string, Dictionary<string, string>>
            {
                ["*"] = new() { ["storage"] = "sd", ["loader"] = "boot/wild.bin" },
                ["rk3588"] = new() { ["loader"] = "boot/rk3588.bin" },
            },
        };

        var merged = manifest.ApplyDefaults(new Dictionary<string, string>
        {
            ["board"] = "rk3588",
            ["tool"] = "user-tool",
        });

        Assert.Equal("boot/rk3588.bin", merged["loader"]);
        Assert.Equal("sd", merged["storage"]);
        Assert.Equal("user-tool", merged["tool"]);
    }

    [Fact]
    public void ShippedPluginsUseConsistentSocAndBoards()
    {
        var root = FindPluginsRoot();
        Assert.False(root is null, "examples/plugins not found next to the test output");

        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        foreach (var path in Directory.EnumerateFiles(root!, "manifest.json", SearchOption.AllDirectories))
        {
            var manifest = JsonSerializer.Deserialize<PluginManifest>(
                File.ReadAllText(path), options);
            Assert.NotNull(manifest);

            Assert.False(string.IsNullOrWhiteSpace(manifest!.Soc) &&
                         string.IsNullOrWhiteSpace(manifest.SocName),
                $"{manifest.Id}: declare soc or socName");
            Assert.False(string.IsNullOrWhiteSpace(manifest.SocName),
                $"{manifest.Id}: socName is required for the SoC dropdown");

            var boardIds = manifest.Boards?.Select(b => b.Id).ToHashSet(StringComparer.OrdinalIgnoreCase)
                           ?? new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var key in manifest.DeviceDefaults?.Keys ?? Enumerable.Empty<string>())
            {
                if (key == "*")
                    continue;
                Assert.Contains(key, boardIds);
            }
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
