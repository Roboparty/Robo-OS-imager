namespace RoboOSImager.Services;

public static class Paths
{
    public static string? FindLoader()
    {
        var candidates = new[]
        {
            Path.Combine(AppContext.BaseDirectory, "Assets", "MiniLoaderAll.bin"),
            Path.Combine(AppContext.BaseDirectory, "MiniLoaderAll.bin"),
            Path.Combine(Directory.GetCurrentDirectory(), "Assets", "MiniLoaderAll.bin"),
            Path.Combine(Directory.GetCurrentDirectory(), "MiniLoaderAll.bin"),
        };
        return candidates.FirstOrDefault(File.Exists);
    }

    public static string FindRkTool()
    {
        var overridePath = Environment.GetEnvironmentVariable("RKDEVELOPTOOL");
        if (!string.IsNullOrWhiteSpace(overridePath) && File.Exists(overridePath))
            return overridePath;

        var names = OperatingSystem.IsWindows()
            ? new[] { "rkdeveloptool.exe", "rkdeveloptool" }
            : new[] { "rkdeveloptool" };

        var dirs = new[]
        {
            AppContext.BaseDirectory,
            Path.Combine(AppContext.BaseDirectory, "tools"),
        };
        foreach (var dir in dirs)
            foreach (var name in names)
            {
                var candidate = Path.Combine(dir, name);
                if (File.Exists(candidate))
                    return candidate;
            }

        return names[0];
    }
}
