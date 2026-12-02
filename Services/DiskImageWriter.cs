using System.Security.Cryptography;

namespace RoboOSImager.Services;

public static class DiskImageWriter
{
    // Writes the decompressed image bytes to a block device.
    // Linux: /dev/sdX. Windows: \\.\PhysicalDriveN (needs Administrator).
    // Returns the sha256 of the bytes written; optionally verifies by read-back.
    public static Task<string> WriteAsync(string imagePath, string devicePath,
        bool verify, Action<string> log, CancellationToken ct = default)
    {
        if (OperatingSystem.IsWindows())
            return WindowsRawDisk.WriteAsync(imagePath, devicePath, verify, log, ct);
        return WritePosixAsync(imagePath, devicePath, verify, log, ct);
    }

    private static async Task<string> WritePosixAsync(string imagePath, string devicePath,
        bool verify, Action<string> log, CancellationToken ct)
    {
        if (!File.Exists(imagePath))
            throw new FileNotFoundException("image not found", imagePath);

        log($"opening {devicePath}");
        var buffer = new byte[1 << 20];
        long total = 0;
        string hex;

        using (var src = ImageStreams.Open(imagePath))
        using (var dst = new FileStream(devicePath, FileMode.Open, FileAccess.Write,
                   FileShare.None, 1 << 20, FileOptions.SequentialScan))
        using (var sha = SHA256.Create())
        {
            var lastReport = DateTime.UtcNow;
            int n;
            while ((n = await src.ReadAsync(buffer, ct).ConfigureAwait(false)) > 0)
            {
                await dst.WriteAsync(buffer.AsMemory(0, n), ct).ConfigureAwait(false);
                sha.TransformBlock(buffer, 0, n, null, 0);
                total += n;
                if ((DateTime.UtcNow - lastReport).TotalSeconds >= 1)
                {
                    log($"{total / (1024 * 1024)} MiB written");
                    lastReport = DateTime.UtcNow;
                }
            }
            sha.TransformFinalBlock(Array.Empty<byte>(), 0, 0);

            await dst.FlushAsync(ct).ConfigureAwait(false);
            dst.Flush(true);
            hex = Convert.ToHexString(sha.Hash!).ToLowerInvariant();
        }

        log($"written {total} bytes, sha256={hex}");

        if (verify)
        {
            log("verifying...");
            using var back = new FileStream(devicePath, FileMode.Open, FileAccess.Read,
                FileShare.Read, 1 << 20, FileOptions.SequentialScan);
            var vhex = await ReadBackHashAsync(back, total, buffer, ct).ConfigureAwait(false);
            if (!string.Equals(hex, vhex, StringComparison.Ordinal))
                throw new InvalidDataException($"verify failed: written {hex} != device {vhex}");
            log("verify ok");
        }

        return hex;
    }

    internal static async Task<string> ReadBackHashAsync(Stream source, long length,
        byte[] buffer, CancellationToken ct)
    {
        using var sha = SHA256.Create();
        var remaining = length;
        while (remaining > 0)
        {
            var want = (int)Math.Min(buffer.Length, remaining);
            var got = await source.ReadAsync(buffer.AsMemory(0, want), ct).ConfigureAwait(false);
            if (got <= 0)
                throw new InvalidDataException("device returned fewer bytes than were written");
            sha.TransformBlock(buffer, 0, got, null, 0);
            remaining -= got;
        }
        sha.TransformFinalBlock(Array.Empty<byte>(), 0, 0);
        return Convert.ToHexString(sha.Hash!).ToLowerInvariant();
    }
}
