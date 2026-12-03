using System.Diagnostics;
using System.Text.RegularExpressions;

namespace RoboOSImager.Services;

public sealed class RkFlashService
{
    private static readonly Regex MaskromRe = new("maskrom", RegexOptions.IgnoreCase);
    private static readonly Regex LoaderRe = new("loader", RegexOptions.IgnoreCase);

    public string Tool { get; }

    public RkFlashService(string? tool = null)
    {
        Tool = ProgramResolver.Resolve(tool ?? Paths.FindRkTool());
    }

    public async Task<IReadOnlyList<string>> ListDevicesAsync(Action<string> log, CancellationToken ct = default)
    {
        var lines = new List<string>();
        var code = await RunAsync(new[] { "ld" }, line =>
        {
            lines.Add(line);
            log(line);
        }, ct, capture: true).ConfigureAwait(false);
        if (code != 0)
            throw new InvalidOperationException("rkdeveloptool ld failed; is the board in maskrom and USB connected?");
        return lines;
    }

    public async Task EnsureMaskromAsync(Action<string> log, CancellationToken ct = default)
    {
        var lines = await ListDevicesAsync(log, ct).ConfigureAwait(false);
        var text = string.Join('\n', lines);
        if (MaskromRe.IsMatch(text))
            return;
        if (LoaderRe.IsMatch(text))
            throw new InvalidOperationException("device is in loader mode, not maskrom; re-enter maskrom");
        throw new InvalidOperationException("no Rockusb device in maskrom found");
    }

    public async Task FlashAsync(string loader, string image, string? storage,
        Action<string> log, CancellationToken ct = default)
    {
        if (!File.Exists(loader))
            throw new FileNotFoundException("miniloader not found", loader);
        if (!File.Exists(image))
            throw new FileNotFoundException("image not found", image);
        if (IsCompressed(image))
            throw new InvalidOperationException("image must be a raw .img (decompress it first)");

        await EnsureMaskromAsync(log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "db", loader }, "downloading miniloader", log, ct).ConfigureAwait(false);
        if (!string.IsNullOrEmpty(storage))
            await RunCheckedAsync(new[] { "cs", StorageCode(storage) }, "selecting storage", log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "wl", "0", image }, "writing image", log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "rd" }, "reset", log, ct).ConfigureAwait(false);
    }

    public async Task EraseQspiAsync(string loader, Action<string> log, CancellationToken ct = default)
    {
        if (!File.Exists(loader))
            throw new FileNotFoundException("miniloader not found", loader);

        await EnsureMaskromAsync(log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "db", loader }, "downloading miniloader", log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "cs", "9" }, "selecting SPINOR", log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "ef" }, "erasing SPI NOR flash", log, ct).ConfigureAwait(false);
        await RunCheckedAsync(new[] { "rd" }, "reset", log, ct).ConfigureAwait(false);
    }

    private async Task RunCheckedAsync(string[] args, string stage, Action<string> log, CancellationToken ct)
    {
        var code = await RunAsync(args, log, ct, capture: false).ConfigureAwait(false);
        if (code != 0)
            throw new InvalidOperationException($"{stage} failed (rkdeveloptool {string.Join(' ', args)})");
    }

    private async Task<int> RunAsync(string[] args, Action<string> log, CancellationToken ct, bool capture)
    {
        var psi = new ProcessStartInfo(Tool)
        {
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
        };
        foreach (var a in args)
            psi.ArgumentList.Add(a);

        log($"+ {Tool} {string.Join(' ', args)}");
        using var proc = StartTool(psi);

        proc.OutputDataReceived += (_, e) => { if (e.Data is not null) log(e.Data); };
        proc.ErrorDataReceived += (_, e) => { if (e.Data is not null) log(e.Data); };
        proc.BeginOutputReadLine();
        proc.BeginErrorReadLine();

        await proc.WaitForExitAsync(ct).ConfigureAwait(false);
        return proc.ExitCode;
    }

    private Process StartTool(ProcessStartInfo psi)
    {
        try
        {
            return Process.Start(psi)
                ?? throw new InvalidOperationException($"cannot start '{Tool}'");
        }
        catch (Exception ex) when (ex is not InvalidOperationException)
        {
            throw new InvalidOperationException($"cannot start '{Tool}': {ex.Message}");
        }
    }

    private static string StorageCode(string storage) => storage.ToLowerInvariant() switch
    {
        "emmc" => "1",
        "sd" => "2",
        _ => throw new ArgumentException($"unknown storage: {storage}"),
    };

    private static bool IsCompressed(string path) =>
        path.EndsWith(".xz", StringComparison.OrdinalIgnoreCase) ||
        path.EndsWith(".gz", StringComparison.OrdinalIgnoreCase) ||
        path.EndsWith(".zst", StringComparison.OrdinalIgnoreCase) ||
        path.EndsWith(".zstd", StringComparison.OrdinalIgnoreCase) ||
        path.EndsWith(".zip", StringComparison.OrdinalIgnoreCase);
}
