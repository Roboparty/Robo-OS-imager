using System.IO.Compression;
using System.Text.Json;

namespace RoboOSImager.Plugins;

// File-system side of plugin management: install a plugin folder or ZIP into
// the plugin root, and remove an installed plugin. All validation happens
// before anything is copied, and nothing is thrown for the UI to format.
public static class PluginInstaller
{
    public static string Install(string sourceDirectory, string? root = null)
    {
        if (!Directory.Exists(sourceDirectory))
            throw new InvalidDataException($"目录不存在: {sourceDirectory}");

        var rootDir = Path.GetFullPath(root ?? PluginCatalog.Root);
        var manifestPath = Directory
            .EnumerateFiles(sourceDirectory, "manifest.json", SearchOption.AllDirectories)
            .FirstOrDefault()
            ?? throw new InvalidDataException("目录里没有 manifest.json");

        var manifest = ReadManifest(manifestPath);
        if (string.IsNullOrWhiteSpace(manifest.Id))
            throw new InvalidDataException("manifest 缺少 id");
        if (manifest.ApiVersion != PluginLoader.SupportedApiVersion)
            throw new InvalidDataException(
                $"apiVersion {manifest.ApiVersion} 不受支持（需要 {PluginLoader.SupportedApiVersion}）");

        var isCommand = string.Equals(manifest.Kind, "command", StringComparison.OrdinalIgnoreCase);
        if (isCommand && (manifest.EffectiveCommands is null || manifest.EffectiveCommands.Count == 0))
            throw new InvalidDataException("command 插件缺少 commands");
        if (!isCommand && string.IsNullOrWhiteSpace(manifest.EffectiveExec))
            throw new InvalidDataException("process 插件缺少 exec");

        var pluginDir = Path.GetFullPath(Path.GetDirectoryName(manifestPath)!);
        var destination = Path.GetFullPath(Path.Combine(rootDir, manifest.Id));

        if (destination.Equals(pluginDir, StringComparison.OrdinalIgnoreCase) ||
            destination.StartsWith(pluginDir + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("不能安装到插件自身目录");

        if (Directory.Exists(destination))
            throw new InvalidDataException($"插件 {manifest.Id} 已存在，请先卸载");

        Directory.CreateDirectory(rootDir);
        CopyDirectory(pluginDir, destination);
        return destination;
    }

    public static string InstallFromZip(string zipPath, string? root = null)
    {
        var temp = Path.Combine(Path.GetTempPath(),
            "robo-os-imager-plugin-" + Guid.NewGuid().ToString("N"));

        try
        {
            ZipFile.ExtractToDirectory(zipPath, temp);
            var manifestPath = Directory
                .EnumerateFiles(temp, "manifest.json", SearchOption.AllDirectories)
                .FirstOrDefault()
                ?? throw new InvalidDataException("ZIP 里没有找到 manifest.json");

            return Install(Path.GetDirectoryName(manifestPath)!, root);
        }
        finally
        {
            try { Directory.Delete(temp, true); } catch { /* ignore */ }
        }
    }

    public static void Uninstall(InstalledPlugin plugin)
    {
        var normalized = plugin.Directory.Replace('\\', '/');
        if (normalized.Contains("/examples/", StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("示例插件位于仓库 examples 目录，已拒绝删除");

        if (!Directory.Exists(plugin.Directory))
            throw new DirectoryNotFoundException(plugin.Directory);

        Directory.Delete(plugin.Directory, recursive: true);
    }

    private static PluginManifest ReadManifest(string path)
    {
        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        return JsonSerializer.Deserialize<PluginManifest>(File.ReadAllText(path), options)
               ?? throw new InvalidDataException("empty manifest");
    }

    private static void CopyDirectory(string source, string destination)
    {
        Directory.CreateDirectory(destination);
        foreach (var file in Directory.EnumerateFiles(source, "*", SearchOption.AllDirectories))
        {
            var relative = Path.GetRelativePath(source, file);
            var target = Path.Combine(destination, relative);
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            File.Copy(file, target, true);
        }
    }
}
