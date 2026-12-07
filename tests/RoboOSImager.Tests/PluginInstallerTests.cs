using RoboOSImager.Plugins;
using Xunit;

namespace RoboOSImager.Tests;

public class PluginInstallerTests
{
    [Fact]
    public void InstallCopiesPluginIntoRootAndCatalogFindsIt()
    {
        using var temp = new TempDir();
        var source = Path.Combine(temp.Path, "src", "demo");
        Directory.CreateDirectory(source);
        File.WriteAllText(Path.Combine(source, "manifest.json"),
            """
            { "id": "demo", "name": "Demo", "version": "1.0.0", "apiVersion": 1,
              "kind": "process", "exec": "flasher.py", "modes": ["flash"] }
            """);
        File.WriteAllText(Path.Combine(source, "flasher.py"), "print('hi')");

        var root = Path.Combine(temp.Path, "plugins");
        var destination = PluginInstaller.Install(source, root);

        Assert.Equal(Path.Combine(root, "demo"), destination);
        Assert.True(File.Exists(Path.Combine(destination, "flasher.py")));

        var plugin = Assert.Single(PluginCatalog.Scan(root));
        Assert.Equal("demo", plugin.Id);
        Assert.Equal(PluginStatus.Loaded, plugin.Status);
    }

    [Fact]
    public void InstallRejectsDuplicateId()
    {
        using var temp = new TempDir();
        var source = WriteProcessPlugin(temp, "p1", "demo");
        var root = Path.Combine(temp.Path, "plugins");

        PluginInstaller.Install(source, root);

        var ex = Assert.Throws<InvalidDataException>(() => PluginInstaller.Install(source, root));
        Assert.Contains("已存在", ex.Message);
    }

    [Fact]
    public void InstallRejectsUnsupportedApiVersion()
    {
        using var temp = new TempDir();
        var source = Path.Combine(temp.Path, "src", "v2");
        Directory.CreateDirectory(source);
        File.WriteAllText(Path.Combine(source, "manifest.json"),
            """
            { "id": "v2", "name": "V2", "apiVersion": 99, "kind": "process", "exec": "x.py" }
            """);

        var ex = Assert.Throws<InvalidDataException>(
            () => PluginInstaller.Install(source, Path.Combine(temp.Path, "plugins")));
        Assert.Contains("apiVersion", ex.Message);
    }

    [Fact]
    public void UninstallRemovesInstalledPlugin()
    {
        using var temp = new TempDir();
        var source = WriteProcessPlugin(temp, "p1", "demo");
        var root = Path.Combine(temp.Path, "plugins");
        PluginInstaller.Install(source, root);

        var plugin = Assert.Single(PluginCatalog.Scan(root));
        PluginInstaller.Uninstall(plugin);

        Assert.False(Directory.Exists(plugin.Directory));
        Assert.Empty(PluginCatalog.Scan(root));
    }

    [Fact]
    public void InstallFromZipExtractsIntoRoot()
    {
        using var temp = new TempDir();
        var source = WriteProcessPlugin(temp, "zip-plugin", "zipped");
        var zipPath = Path.Combine(temp.Path, "zipped.zip");
        System.IO.Compression.ZipFile.CreateFromDirectory(source, zipPath);

        var root = Path.Combine(temp.Path, "plugins");
        var destination = PluginInstaller.InstallFromZip(zipPath, root);

        Assert.Equal(Path.Combine(root, "zipped"), destination);
        Assert.True(File.Exists(Path.Combine(destination, "manifest.json")));
        Assert.Equal("zipped", Assert.Single(PluginCatalog.Scan(root)).Id);
    }

    [Fact]
    public void UninstallRefusesPluginsUnderExamples()
    {
        using var temp = new TempDir();
        var dir = Path.Combine(temp.Path, "examples", "demo");
        Directory.CreateDirectory(dir);

        var plugin = new InstalledPlugin(
            "demo", "Demo", "1.0.0", 1, "process",
            Array.Empty<string>(), Array.Empty<string>(),
            dir, PluginStatus.Loaded, null);

        Assert.Throws<InvalidOperationException>(() => PluginInstaller.Uninstall(plugin));
        Assert.True(Directory.Exists(dir));
    }

    private static string WriteProcessPlugin(TempDir temp, string folder, string id)
    {
        var source = Path.Combine(temp.Path, "src", folder);
        Directory.CreateDirectory(source);
        File.WriteAllText(Path.Combine(source, "manifest.json"),
            $$"""
              { "id": "{{id}}", "name": "{{id}}", "version": "1.0.0", "apiVersion": 1,
                "kind": "process", "exec": "flasher.py", "modes": ["flash"] }
              """);
        File.WriteAllText(Path.Combine(source, "flasher.py"), "print('hi')");
        return source;
    }
}
