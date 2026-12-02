using System.IO.Compression;
using SharpCompress.Compressors.Xz;

namespace RoboOSImager.Services;

public static class ImageStreams
{
    // Returns a readable stream of the uncompressed image bytes.
    public static Stream Open(string path)
    {
        var lower = path.ToLowerInvariant();
        if (lower.EndsWith(".xz"))
            return new XZStream(File.OpenRead(path));
        if (lower.EndsWith(".gz"))
            return new GZipStream(File.OpenRead(path), CompressionMode.Decompress);
        if (lower.EndsWith(".zst") || lower.EndsWith(".zstd"))
            throw new NotSupportedException("decompress .zst/.zstd first (zstd support not built in)");
        if (lower.EndsWith(".zip"))
        {
            var fs = File.OpenRead(path);
            var zip = new ZipArchive(fs, ZipArchiveMode.Read);
            if (zip.Entries.Count == 0)
                throw new InvalidDataException("zip archive is empty");
            return zip.Entries[0].Open();
        }
        return File.OpenRead(path);
    }
}
