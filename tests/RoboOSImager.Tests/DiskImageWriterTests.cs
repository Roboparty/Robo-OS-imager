using System.IO.Compression;
using System.Security.Cryptography;
using RoboOSImager.Services;
using Xunit;

namespace RoboOSImager.Tests;

public class DiskImageWriterTests
{
    [Fact]
    public async Task WritesGzipAndVerifies()
    {
        if (OperatingSystem.IsWindows())
            return;

        using var temp = new TempDir();
        var data = Enumerable.Range(0, 1 << 16).Select(i => (byte)i).ToArray();

        var source = temp.File("src.img");
        File.WriteAllBytes(source, data);

        var gz = temp.File("src.img.gz");
        using (var file = File.Create(gz))
        using (var gzip = new GZipStream(file, CompressionLevel.Optimal))
            gzip.Write(data);

        var device = temp.File("out.img");
        File.WriteAllBytes(device, Array.Empty<byte>());

        var logs = new List<string>();
        var sha = await DiskImageWriter.WriteAsync(gz, device, verify: true, logs.Add);

        var expected = Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant();
        Assert.Equal(expected, sha);
        Assert.Equal(data, File.ReadAllBytes(device));
    }
}
