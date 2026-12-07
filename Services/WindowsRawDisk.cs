using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace RoboOSImager.Services;

// Windows raw-disk writer. Opens \\.\PhysicalDriveN, locks/dismounts the
// volumes on that disk, writes the image with sector-aligned writes, flushes,
// and optionally verifies by read-back. Requires Administrator (UAC manifest).
internal static class WindowsRawDisk
{
    private const uint GENERIC_READ = 0x80000000;
    private const uint GENERIC_WRITE = 0x40000000;
    private const uint FILE_SHARE_READ = 0x1;
    private const uint FILE_SHARE_WRITE = 0x2;
    private const uint OPEN_EXISTING = 3;

    private const uint FSCTL_LOCK_VOLUME = 0x00090018;
    private const uint FSCTL_UNLOCK_VOLUME = 0x0009001C;
    private const uint FSCTL_DISMOUNT_VOLUME = 0x00090020;
    private const uint IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x00560000;
    private const uint IOCTL_DISK_GET_DRIVE_GEOMETRY = 0x00070000;
    private const uint IOCTL_DISK_GET_LENGTH_INFO = 0x0007405C;

    private static readonly IntPtr InvalidHandleValue = new(-1);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern SafeFileHandle CreateFileW(string name, uint access, uint share,
        IntPtr security, uint disposition, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool DeviceIoControl(SafeFileHandle device, uint code,
        IntPtr inBuffer, int inSize, IntPtr outBuffer, int outSize, out int returned, IntPtr overlapped);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool DeviceIoControl(SafeFileHandle device, uint code,
        IntPtr inBuffer, int inSize, out long outBuffer, int outSize, out int returned, IntPtr overlapped);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern IntPtr FindFirstVolumeW(StringBuilder volume, uint length);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool FindNextVolumeW(IntPtr find, StringBuilder volume, uint length);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool FindVolumeClose(IntPtr find);

    public static async Task<string> WriteAsync(string imagePath, string devicePath,
        bool verify, Action<string> log, CancellationToken ct)
    {
        if (!File.Exists(imagePath))
            throw new FileNotFoundException("image not found", imagePath);

        var diskNumber = ParseDiskNumber(devicePath);
        var physical = $@"\\.\PhysicalDrive{diskNumber}";

        log($"opening {physical} (Administrator required)");
        using var disk = CreateFileW(physical, GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE, IntPtr.Zero, OPEN_EXISTING, 0, IntPtr.Zero);
        if (disk.IsInvalid)
            throw new IOException($"cannot open {physical}; run as Administrator and check the drive number (error {Marshal.GetLastWin32Error()})");

        var sector = GetSectorSize(disk);
        log($"sector size = {sector}");

        var lockedVolumes = DismountVolumes(diskNumber, log);

        try
        {
            using var dst = new FileStream(disk, FileAccess.ReadWrite, 1 << 20, isAsync: false);
            var buffer = new byte[1 << 20];
            long total = 0;
            long written = 0;
            string hex;

            using (var src = ImageStreams.Open(imagePath))
            using (var sha = SHA256.Create())
            {
                var lastReport = DateTime.UtcNow;
                while (true)
                {
                    var n = await ReadFullAsync(src, buffer, ct).ConfigureAwait(false);
                    if (n == 0)
                        break;

                    sha.TransformBlock(buffer, 0, n, null, 0);
                    total += n;

                    var toWrite = RoundUp(n, (int)sector);
                    if (toWrite > n)
                        Array.Clear(buffer, n, (int)(toWrite - n));

                    await dst.WriteAsync(buffer.AsMemory(0, (int)toWrite), ct).ConfigureAwait(false);
                    written += toWrite;

                    if ((DateTime.UtcNow - lastReport).TotalSeconds >= 1)
                    {
                        log($"{total / (1024 * 1024)} MiB written");
                        lastReport = DateTime.UtcNow;
                    }

                    if (n < buffer.Length)
                        break;
                }

                sha.TransformFinalBlock(Array.Empty<byte>(), 0, 0);
                hex = Convert.ToHexString(sha.Hash!).ToLowerInvariant();
            }

            await dst.FlushAsync(ct).ConfigureAwait(false);
            dst.Flush(true);

            log($"written {total} bytes, sha256={hex}");

            if (verify)
            {
                log("verifying...");
                var vhex = await VerifyAsync(dst, total, sector, buffer, ct).ConfigureAwait(false);
                if (!string.Equals(hex, vhex, StringComparison.Ordinal))
                    throw new InvalidDataException($"verify failed: written {hex} != device {vhex}");
                log("verify ok");
            }

            return hex;
        }
        finally
        {
            foreach (var v in lockedVolumes)
                v.Dispose();
        }
    }

    // Read until the buffer is full or EOF, so only the last chunk is partial.
    private static async Task<int> ReadFullAsync(Stream stream, byte[] buffer, CancellationToken ct)
    {
        var total = 0;
        while (total < buffer.Length)
        {
            var n = await stream.ReadAsync(buffer.AsMemory(total), ct).ConfigureAwait(false);
            if (n == 0)
                break;
            total += n;
        }
        return total;
    }

    private static async Task<string> VerifyAsync(FileStream device, long total, uint sector,
        byte[] buffer, CancellationToken ct)
    {
        using var sha = SHA256.Create();
        device.Seek(0, SeekOrigin.Begin);
        long hashed = 0;
        while (hashed < total)
        {
            var want = (int)Math.Min(buffer.Length, RoundUp(total - hashed, (int)sector));
            var got = await device.ReadAsync(buffer.AsMemory(0, want), ct).ConfigureAwait(false);
            if (got <= 0)
                throw new InvalidDataException("device returned fewer bytes than were written");
            var take = (int)Math.Min(got, total - hashed);
            sha.TransformBlock(buffer, 0, take, null, 0);
            hashed += take;
        }
        sha.TransformFinalBlock(Array.Empty<byte>(), 0, 0);
        return Convert.ToHexString(sha.Hash!).ToLowerInvariant();
    }

    private static List<SafeFileHandle> DismountVolumes(int diskNumber, Action<string> log)
    {
        var handles = new List<SafeFileHandle>();
        var volume = new StringBuilder(260);
        var find = FindFirstVolumeW(volume, (uint)volume.Capacity);
        if (find == InvalidHandleValue)
            return handles;

        try
        {
            do
            {
                var name = volume.ToString().TrimEnd('\\');
                var vol = CreateFileW(name, GENERIC_READ | GENERIC_WRITE,
                    FILE_SHARE_READ | FILE_SHARE_WRITE, IntPtr.Zero, OPEN_EXISTING, 0, IntPtr.Zero);
                if (vol.IsInvalid)
                    continue;
                if (VolumeOnDisk(vol) != diskNumber)
                {
                    vol.Dispose();
                    continue;
                }

                if (DeviceIoControl(vol, FSCTL_LOCK_VOLUME, IntPtr.Zero, 0, IntPtr.Zero, 0, out _, IntPtr.Zero))
                {
                    DeviceIoControl(vol, FSCTL_DISMOUNT_VOLUME, IntPtr.Zero, 0, IntPtr.Zero, 0, out _, IntPtr.Zero);
                    log($"dismounted {name}");
                    handles.Add(vol);
                }
                else
                {
                    vol.Dispose();
                }
            } while (FindNextVolumeW(find, volume, (uint)volume.Capacity));
        }
        finally
        {
            FindVolumeClose(find);
        }
        return handles;
    }

    private static int VolumeOnDisk(SafeFileHandle volume)
    {
        var buf = new byte[1024];
        var gch = GCHandle.Alloc(buf, GCHandleType.Pinned);
        try
        {
            if (!DeviceIoControl(volume, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS,
                    IntPtr.Zero, 0, gch.AddrOfPinnedObject(), buf.Length, out _, IntPtr.Zero))
                return -1;
            var count = BitConverter.ToUInt32(buf, 0);
            if (count == 0)
                return -1;
            // VOLUME_DISK_EXTENTS: DWORD count at 0, first DISK_EXTENT at offset 8; each 24 bytes.
            return (int)BitConverter.ToUInt32(buf, 8);
        }
        finally
        {
            gch.Free();
        }
    }

    private static uint GetSectorSize(SafeFileHandle disk)
    {
        var buf = new byte[24];
        var gch = GCHandle.Alloc(buf, GCHandleType.Pinned);
        try
        {
            if (DeviceIoControl(disk, IOCTL_DISK_GET_DRIVE_GEOMETRY,
                    IntPtr.Zero, 0, gch.AddrOfPinnedObject(), buf.Length, out _, IntPtr.Zero))
            {
                var bps = BitConverter.ToUInt32(buf, 20);
                if (bps is >= 512 and <= 65536)
                    return bps;
            }
        }
        finally
        {
            gch.Free();
        }
        return 512;
    }

    // Lists physical drives. Uses zero-access handles so it works without
    // Administrator; only metadata (size) is read.
    internal static IReadOnlyList<(int Number, long Size)> EnumerateDisks()
    {
        var result = new List<(int Number, long Size)>();

        for (var number = 0; number < 32; number++)
        {
            using var handle = CreateFileW($@"\\.\PhysicalDrive{number}", 0,
                FILE_SHARE_READ | FILE_SHARE_WRITE, IntPtr.Zero, OPEN_EXISTING, 0, IntPtr.Zero);
            if (handle.IsInvalid)
                continue;

            if (DeviceIoControl(handle, IOCTL_DISK_GET_LENGTH_INFO, IntPtr.Zero, 0,
                    out var length, sizeof(long), out _, IntPtr.Zero))
                result.Add((number, length));
        }

        return result;
    }

    private static int ParseDiskNumber(string devicePath)
    {
        var digits = new string(devicePath.Where(char.IsDigit).ToArray());
        if (int.TryParse(digits, out var n))
            return n;
        throw new ArgumentException($"cannot parse physical drive number from '{devicePath}' (use \\\\.\\PhysicalDriveN)");
    }

    private static long RoundUp(long value, int alignment) =>
        (value + alignment - 1) / alignment * alignment;
}
