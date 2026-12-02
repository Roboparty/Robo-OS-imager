namespace RoboOSImager.Providers;

public sealed record DeviceInfo(string Id, string Name);

public sealed record FlashProgress(int? Percent, string Message);

public sealed record FlashRequest(
    string Mode,
    string ImagePath,
    IReadOnlyDictionary<string, string> Options);

public sealed record FlashResult(bool Success, string? Sha256 = null);

// A flashing backend. Built-in providers implement this today; external
// process plugins can be adapted to it later.
public interface IFlashProvider
{
    string Id { get; }
    string DisplayName { get; }
    IReadOnlyList<string> Modes { get; }

    Task<IReadOnlyList<DeviceInfo>> DetectAsync(IReadOnlyDictionary<string, string> options,
        Action<string> log, CancellationToken ct = default);

    Task<FlashResult> FlashAsync(FlashRequest request, Action<string> log,
        IProgress<FlashProgress>? progress = null, CancellationToken ct = default);
}

public static class FlashOptions
{
    public static string? Get(this IReadOnlyDictionary<string, string> options, string key) =>
        options.TryGetValue(key, out var value) ? value : null;
}
