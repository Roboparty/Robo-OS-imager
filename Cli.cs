using RoboOSImager.Providers;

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
            var parsed = ParseOptions(args[1..]);
            var log = new Action<string>(Console.WriteLine);
            var registry = ProviderRegistry.CreateDefault();

            switch (command)
            {
                case "ld":
                {
                    var options = Options(("rkdeveloptool", Opt(parsed, "rkdeveloptool")));
                    var devices = registry.Get("rockchip").DetectAsync(options, log).GetAwaiter().GetResult();
                    foreach (var d in devices)
                        Console.WriteLine($"{d.Id}: {d.Name}");
                    return 0;
                }
                case "rkflash":
                {
                    var image = Require(parsed, "image");
                    var options = Options(
                        ("loader", Opt(parsed, "loader")),
                        ("storage", Opt(parsed, "storage")),
                        ("rkdeveloptool", Opt(parsed, "rkdeveloptool")));
                    registry.Get("rockchip")
                        .FlashAsync(new FlashRequest("flash", image, options), log)
                        .GetAwaiter().GetResult();
                    return 0;
                }
                case "erase-qspi":
                {
                    if (!parsed.ContainsKey("yes"))
                        throw new InvalidOperationException("erase-qspi wipes SPI NOR flash; pass --yes");
                    var options = Options(
                        ("confirm", "true"),
                        ("loader", Opt(parsed, "loader")),
                        ("rkdeveloptool", Opt(parsed, "rkdeveloptool")));
                    registry.Get("rockchip")
                        .FlashAsync(new FlashRequest("erase-qspi", string.Empty, options), log)
                        .GetAwaiter().GetResult();
                    return 0;
                }
                case "write":
                {
                    var image = Require(parsed, "image");
                    var device = Require(parsed, "device");
                    var options = Options(
                        ("device", device),
                        ("verify", parsed.ContainsKey("verify") ? "true" : "false"));
                    var result = registry.Get("sdcard")
                        .FlashAsync(new FlashRequest("write", image, options), log)
                        .GetAwaiter().GetResult();
                    if (result.Sha256 is not null)
                        log($"sha256={result.Sha256}");
                    return 0;
                }
                case "providers":
                {
                    foreach (var provider in registry.All)
                    {
                        Console.WriteLine($"{provider.Id}  ({provider.DisplayName})  modes={string.Join(',', provider.Modes)}");
                        foreach (var form in provider.Forms)
                        {
                            var fields = string.Join(", ", form.Fields.Select(f =>
                                $"{f.Name}:{f.Kind}{(f.Required ? "*" : "")}"));
                            Console.WriteLine($"  {form.Id}: {form.Label} [{fields}]");
                        }
                    }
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
              --cli providers
            """);
    }

    private static IReadOnlyDictionary<string, string> Options(params (string Key, string? Value)[] items)
    {
        var map = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var (key, value) in items)
            if (!string.IsNullOrEmpty(value))
                map[key] = value!;
        return map;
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
