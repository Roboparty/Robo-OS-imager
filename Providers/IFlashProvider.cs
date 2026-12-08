namespace RoboOSImager.Providers;

public sealed record DeviceInfo(string Id, string Name);

public sealed record FlashProgress(int? Percent, string Message);

public sealed record FlashRequest(
    string Mode,
    string ImagePath,
    IReadOnlyDictionary<string, string> Options);

public sealed record FlashResult(bool Success, string? Sha256 = null);

public enum FieldKind
{
    File,
    Text,
    Bool,
    Choice,
}

// "Board" = flash the board's onboard storage (eMMC / SPI / NAND) over a vendor
// download protocol (BROM / EDL / Maskrom / FEL ...). "Storage" = write an image
// to a block device (SD card, USB drive, or eMMC exposed as a mass-storage device).
public enum FlashClass
{
    Board,
    Storage,
}

public sealed record FieldSpec(
    string Name,
    string Label,
    FieldKind Kind,
    bool Required = false,
    string? Default = null,
    IReadOnlyList<string>? Choices = null);

public sealed record ModeSpec(string Id, string Label, IReadOnlyList<FieldSpec> Fields);

// A flashing backend. Built-in providers implement this today; external
// process plugins are adapted to it.
public interface IFlashProvider
{
    string Id { get; }
    string DisplayName { get; }
    string? Version => null;
    IReadOnlyList<string>? Platforms => null;
    IReadOnlyList<string> Modes { get; }

    // Which unified flashing flow this provider belongs to.
    FlashClass Class => FlashClass.Board;

    // UI form metadata. Providers override this; the default is a single
    // image field so simple plugins still render something usable.
    IReadOnlyList<ModeSpec> Forms => Modes
        .Select(mode => new ModeSpec(mode, mode, new[]
        {
            new FieldSpec("image", "Image", FieldKind.File,
                Required: !mode.Contains("erase", StringComparison.OrdinalIgnoreCase)),
        }))
        .ToList();

    // Per-board (device) defaults the GUI uses to auto-fill internal fields
    // (partition/loader/…) when the user picks a board variant. "*" is the fallback.
    IReadOnlyDictionary<string, Dictionary<string, string>>? DeviceDefaults => null;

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
