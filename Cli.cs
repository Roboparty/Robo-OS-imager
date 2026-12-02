using RoboOSImager.Services;

namespace RoboOSImager;

public static class Cli
{
    public static int Run(string[] args)
    {
        try
        {
            if (args.Length == 0 || args[0] is "-h" or "--help")
            {
                PrintHelp();
                return 0;
            }

            var command = args[0];
            var opts = ParseOptions(args[1..]);
            var log = new Action<string>(Console.WriteLine);

            switch (command)
            {
                case "ld":
                {
                    var svc = new RkFlashService(Opt(opts, "rkdeveloptool"));
                    svc.ListDevicesAsync(log).GetAwaiter().GetResult();
                    return 0;
                }
                case "rkflash":
                {
                    var image = Require(opts, "image");
                    var loader = Opt(opts, "loader") ?? Paths.FindLoader()
                        ?? throw new InvalidOperationException("built-in miniloader not found");
                    var storage = Opt(opts, "storage");
                    var svc = new RkFlashService(Opt(opts, "rkdeveloptool"));
                    svc.FlashAsync(loader, image, storage, log).GetAwaiter().GetResult();
                    return 0;
                }
                case "erase-qspi":
                {
                    if (!opts.ContainsKey("yes"))
                        throw new InvalidOperationException("erase-qspi wipes SPI NOR flash; pass --yes");
                    var loader = Opt(opts, "loader") ?? Paths.FindLoader()
                        ?? throw new InvalidOperationException("built-in miniloader not found");
                    var svc = new RkFlashService(Opt(opts, "rkdeveloptool"));
                    svc.EraseQspiAsync(loader, log).GetAwaiter().GetResult();
                    return 0;
                }
                case "write":
                {
                    var image = Require(opts, "image");
                    var device = Require(opts, "device");
                    DiskImageWriter.WriteAsync(image, device, opts.ContainsKey("verify"), log)
                        .GetAwaiter().GetResult();
                    return 0;
                }
                default:
                    Console.Error.WriteLine($"error: unknown command '{command}'");
                    PrintHelp();
                    return 2;
            }
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("error: " + ex.Message);
            return 1;
        }
    }

    private static void PrintHelp()
    {
        Console.WriteLine("""
            RoboParty Imager (C#) CLI

              --cli ld
              --cli rkflash --image <raw.img> [--storage emmc|sd] [--loader <bin>] [--rkdeveloptool <path>]
              --cli erase-qspi [--loader <bin>] --yes [--rkdeveloptool <path>]
              --cli write --image <img[.xz|.gz|.zip]> --device <path> [--verify]
            """);
    }

    private static Dictionary<string, string?> ParseOptions(string[] args)
    {
        var map = new Dictionary<string, string?>(StringComparer.Ordinal);
        for (var i = 0; i < args.Length; i++)
        {
            if (!args[i].StartsWith("--"))
                throw new ArgumentException($"unexpected argument: {args[i]}");
            var key = args[i][2..];
            if (i + 1 < args.Length && !args[i + 1].StartsWith("--"))
                map[key] = args[++i];
            else
                map[key] = null;
        }
        return map;
    }

    private static string? Opt(Dictionary<string, string?> opts, string key) =>
        opts.TryGetValue(key, out var v) ? v : null;

    private static string Require(Dictionary<string, string?> opts, string key) =>
        (opts.TryGetValue(key, out var v) && !string.IsNullOrEmpty(v))
            ? v!
            : throw new ArgumentException($"--{key} is required");
}
