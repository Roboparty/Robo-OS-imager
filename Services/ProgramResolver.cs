namespace RoboOSImager.Services;

// Resolves bare program names through bundled tools/ and PATH. On Windows,
// appends known extensions and falls back from python3 to python/py.
public static class ProgramResolver
{
    public static string Resolve(string name)
    {
        if (string.IsNullOrWhiteSpace(name))
            return name;
        if (name.Contains('/') || name.Contains('\\'))
            return name;

        var extensions = OperatingSystem.IsWindows()
            ? new[] { ".exe", ".cmd", ".bat", string.Empty }
            : new[] { string.Empty };

        foreach (var dir in SearchDirectories())
        {
            foreach (var ext in extensions)
            {
                var candidate = Path.Combine(dir, name + ext);
                if (File.Exists(candidate))
                    return candidate;
            }
        }

        return name;
    }

    public static string ResolveInterpreter(string name)
    {
        var resolved = Resolve(name);
        if (IsResolved(resolved))
            return resolved;

        if (OperatingSystem.IsWindows())
        {
            foreach (var alternate in new[] { "python", "py", "python3" })
            {
                if (string.Equals(alternate, name, StringComparison.OrdinalIgnoreCase))
                    continue;
                var candidate = Resolve(alternate);
                if (IsResolved(candidate))
                    return candidate;
            }
        }

        return resolved;
    }

    public static bool IsResolved(string candidate) =>
        candidate.Contains('/') || candidate.Contains('\\')
            ? File.Exists(candidate)
            : false;

    private static IEnumerable<string> SearchDirectories()
    {
        var osName = OperatingSystem.IsWindows() ? "windows"
            : OperatingSystem.IsMacOS() ? "macos"
            : OperatingSystem.IsLinux() ? "linux" : "other";

        var baseDir = AppContext.BaseDirectory;
        var cwd = Directory.GetCurrentDirectory();
        foreach (var root in new[] { baseDir, cwd })
        {
            yield return Path.Combine(root, "tools", osName);
            yield return Path.Combine(root, "tools", "windows");
            yield return Path.Combine(root, "tools");
            yield return root;
        }

        foreach (var dir in (Environment.GetEnvironmentVariable("PATH") ?? string.Empty)
                     .Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
            yield return dir;
    }
}
