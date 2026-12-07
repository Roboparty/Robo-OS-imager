using RoboOSImager.Providers;
using RoboOSImager.Services;

namespace RoboOSImager.Plugins;

// Windows-native replacement for the bmaptool plugin. bmaptool itself has no
// Windows build (it relies on Linux block-device APIs), so on Windows we keep
// the same plugin id/forms but write the image with the built-in raw-disk
// writer instead of spawning the external tool.
public sealed class NativeBmapProvider : IFlashProvider
{
    private readonly IFlashProvider _inner;

    public NativeBmapProvider(IFlashProvider inner) => _inner = inner;

    public string Id => _inner.Id;
    public string DisplayName => _inner.DisplayName;
    public string? Version => _inner.Version;
    public IReadOnlyList<string>? Platforms => _inner.Platforms;
    public IReadOnlyList<string> Modes => _inner.Modes;
    public FlashClass Class => _inner.Class;
    public IReadOnlyList<ModeSpec> Forms => _inner.Forms;

    public Task<IReadOnlyList<DeviceInfo>> DetectAsync(
        IReadOnlyDictionary<string, string> options, Action<string> log,
        CancellationToken ct = default)
        => Task.FromResult<IReadOnlyList<DeviceInfo>>(Array.Empty<DeviceInfo>());

    public async Task<FlashResult> FlashAsync(FlashRequest request, Action<string> log,
        IProgress<FlashProgress>? progress = null, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(request.ImagePath))
            throw new InvalidOperationException("image required");

        var device = request.Options.Get("device");
        if (string.IsNullOrWhiteSpace(device))
            throw new InvalidOperationException("device required");

        log("bmaptool: Windows native writer (bmap acceleration not used)");
        var sha256 = await DiskImageWriter.WriteAsync(
            request.ImagePath, device!, verify: false, log, ct).ConfigureAwait(false);
        return new FlashResult(true, sha256);
    }
}
