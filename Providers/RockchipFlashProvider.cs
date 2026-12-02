using RoboOSImager.Services;

namespace RoboOSImager.Providers;

public sealed class RockchipFlashProvider : IFlashProvider
{
    public string Id => "rockchip";
    public string DisplayName => "Rockchip (maskrom)";
    public IReadOnlyList<string> Modes { get; } = new[] { "flash", "erase-qspi" };

    public async Task<IReadOnlyList<DeviceInfo>> DetectAsync(IReadOnlyDictionary<string, string> options,
        Action<string> log, CancellationToken ct = default)
    {
        var svc = new RkFlashService(options.Get("rkdeveloptool"));
        var lines = await svc.ListDevicesAsync(log, ct).ConfigureAwait(false);
        var devices = new List<DeviceInfo>();
        for (var i = 0; i < lines.Count; i++)
        {
            var line = lines[i].Trim();
            if (line.Length > 0)
                devices.Add(new DeviceInfo(i.ToString(), line));
        }
        return devices;
    }

    public async Task<FlashResult> FlashAsync(FlashRequest request, Action<string> log,
        IProgress<FlashProgress>? progress = null, CancellationToken ct = default)
    {
        var svc = new RkFlashService(request.Options.Get("rkdeveloptool"));
        var loader = request.Options.Get("loader") ?? Paths.FindLoader()
            ?? throw new InvalidOperationException("built-in MiniLoaderAll.bin not found");

        switch (request.Mode)
        {
            case "flash":
            {
                var storage = request.Options.Get("storage");
                await svc.FlashAsync(loader, request.ImagePath, storage, log, ct).ConfigureAwait(false);
                return new FlashResult(true);
            }
            case "erase-qspi":
                await svc.EraseQspiAsync(loader, log, ct).ConfigureAwait(false);
                return new FlashResult(true);
            default:
                throw new ArgumentException($"unsupported mode: {request.Mode}");
        }
    }
}
