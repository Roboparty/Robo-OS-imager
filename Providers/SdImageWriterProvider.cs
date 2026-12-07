using System.Management;
using System.Runtime.Versioning;
using RoboOSImager.Services;

namespace RoboOSImager.Providers;

public sealed class SdImageWriterProvider : IFlashProvider
{
    public string Id => "sdcard";
    public string DisplayName => "Write SD / USB";
    public IReadOnlyList<string> Modes { get; } = new[] { "write" };
    public FlashClass Class => FlashClass.Storage;

    public IReadOnlyList<ModeSpec> Forms { get; } = new[]
    {
        new ModeSpec("write", "Write image", new FieldSpec[]
        {
            new("image", "Image (.img / .img.xz / .img.gz / .zip / hybrid .iso)", FieldKind.File, Required: true),
            new("device",
                OperatingSystem.IsWindows() ? @"Physical drive (\\.\PhysicalDriveN)" : "Device (/dev/sdX)",
                FieldKind.Text, Required: true),
            new("verify", "Verify after write", FieldKind.Bool, Default: "true"),
        }),
    };

    public Task<IReadOnlyList<DeviceInfo>> DetectAsync(IReadOnlyDictionary<string, string> options,
        Action<string> log, CancellationToken ct = default)
    {
        var devices = new List<DeviceInfo>();

        if (OperatingSystem.IsWindows())
        {
            var windowsDevices = DetectWindowsDisks();
            if (windowsDevices.Count == 0)
            {
                foreach (var (number, size) in WindowsRawDisk.EnumerateDisks())
                    windowsDevices.Add(new DeviceInfo($@"\\.\PhysicalDrive{number}",
                        $"PhysicalDrive{number} ({FormatSize(size)})"));
            }
            return Task.FromResult<IReadOnlyList<DeviceInfo>>(windowsDevices);
        }

        if (!OperatingSystem.IsLinux())
            return Task.FromResult<IReadOnlyList<DeviceInfo>>(devices);

        const string sysBlock = "/sys/block";
        if (!Directory.Exists(sysBlock))
            return Task.FromResult<IReadOnlyList<DeviceInfo>>(devices);

        foreach (var dir in Directory.EnumerateDirectories(sysBlock))
        {
            var name = Path.GetFileName(dir);
            if (name.StartsWith("loop") || name.StartsWith("ram") || name.StartsWith("zram"))
                continue;

            long bytes = 0;
            var sizeFile = Path.Combine(dir, "size");
            if (File.Exists(sizeFile) && long.TryParse(File.ReadAllText(sizeFile).Trim(), out var sectors))
                bytes = sectors * 512;

            devices.Add(new DeviceInfo($"/dev/{name}", $"{name} ({FormatSize(bytes)})"));
        }

        return Task.FromResult<IReadOnlyList<DeviceInfo>>(devices);
    }

    public async Task<FlashResult> FlashAsync(FlashRequest request, Action<string> log,
        IProgress<FlashProgress>? progress = null, CancellationToken ct = default)
    {
        if (request.Mode != "write")
            throw new ArgumentException($"unsupported mode: {request.Mode}");

        var device = request.Options.Get("device")
            ?? throw new ArgumentException("missing option: device");
        var verify = string.Equals(request.Options.Get("verify"), "true", StringComparison.OrdinalIgnoreCase);

        var sha = await DiskImageWriter.WriteAsync(request.ImagePath, device, verify, log, ct)
            .ConfigureAwait(false);
        return new FlashResult(true, sha);
    }

    [SupportedOSPlatform("windows")]
    private static List<DeviceInfo> DetectWindowsDisks()
    {
        var devices = new List<DeviceInfo>();
        try
        {
            using var searcher = new ManagementObjectSearcher(
                "SELECT Index, Size, Model FROM Win32_DiskDrive");
            var found = new List<(int Index, long Size, string Model)>();

            foreach (ManagementObject disk in searcher.Get())
            {
                using (disk)
                {
                    var index = Convert.ToInt32(disk["Index"] ?? 0);
                    long size = 0;
                    if (disk["Size"] is not null)
                        long.TryParse(disk["Size"].ToString(), out size);
                    var model = disk["Model"]?.ToString()?.Trim() ?? "disk";
                    found.Add((index, size, model));
                }
            }

            foreach (var (index, size, model) in found.OrderBy(d => d.Index))
                devices.Add(new DeviceInfo($@"\\.\PhysicalDrive{index}",
                    $"PhysicalDrive{index}  {model}  ({FormatSize(size)})"));
        }
        catch
        {
            // WMI is unavailable in some minimal environments; the raw-handle
            // fallback in the caller still gets a chance.
        }

        return devices;
    }

    private static string FormatSize(long bytes)
    {
        string[] units = { "B", "KiB", "MiB", "GiB", "TiB" };
        double value = bytes;
        var unit = 0;
        while (value >= 1024 && unit < units.Length - 1)
        {
            value /= 1024;
            unit++;
        }
        return $"{value:0.#} {units[unit]}";
    }
}
