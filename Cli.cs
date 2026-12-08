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
                case "detect":
                {
                    var providerId = Opt(parsed, "provider")
                        ?? throw new ArgumentException("detect needs --provider <id>");
                    var options = new Dictionary<string, string>(StringComparer.Ordinal);
                    foreach (var pair in parsed)
                        if (pair.Key != "provider" && !string.IsNullOrEmpty(pair.Value))
                            options[pair.Key] = pair.Value!;

                    var devices = registry.Get(providerId)
                        .DetectAsync(options, log).GetAwaiter().GetResult();
                    foreach (var device in devices)
                        Console.WriteLine($"{device.Id}: {device.Name}");
                    if (devices.Count == 0)
                        Console.WriteLine("no devices");
                    return 0;
                }
                case "run":
                {
                    var (providerId, mode, image, options) = ParseRunArgs(args[1..]);
                    var result = registry.Get(providerId)
                        .FlashAsync(new FlashRequest(mode, image, options), log)
                        .GetAwaiter().GetResult();
                    if (result.Sha256 is not null)
                        log($"sha256={result.Sha256}");
                    return 0;
                }
                case "version":
                    Console.WriteLine($"robo-os-imager {AppInfo.Version}");
                    return 0;
                case "providers":
                {
                    foreach (var provider in registry.All)
                    {
                        var ver = string.IsNullOrEmpty(provider.Version) ? string.Empty : $" v{provider.Version}";
                        var os = provider.Platforms is { Count: > 0 } pl ? $" [{string.Join(',', pl)}]" : string.Empty;
                        var cls = provider.Class == FlashClass.Storage ? " [storage]" : " [board]";
                        Console.WriteLine($"{provider.Id}{ver}  ({provider.DisplayName}){os}{cls}  modes={string.Join(',', provider.Modes)}");
                        if (!string.IsNullOrWhiteSpace(provider.Soc) || !string.IsNullOrWhiteSpace(provider.SocName))
                            Console.WriteLine($"  soc: {provider.SocLabel} ({provider.Soc})");
                        if (provider.Socs.Count > 0)
                        {
                            var ids = provider.Socs.Select(s => s.Id).ToList();
                            var shown = string.Join(", ", ids.Take(16));
                            var more = ids.Count > 16 ? $" … (+{ids.Count - 16})" : string.Empty;
                            Console.WriteLine($"  socs({ids.Count}): {shown}{more}");
                        }
                        if (provider.Boards.Count > 0)
                            Console.WriteLine($"  boards: {string.Join(", ", provider.Boards.Select(b => $"{b.Id}={b.Name}"))}");
                        foreach (var form in provider.Forms)
                        {
                            var fields = string.Join(", ", form.Fields.Select(f =>
                                $"{f.Name}:{f.Kind}{(f.Required ? "*" : "")}"));
                            Console.WriteLine($"  {form.Id}: {form.Label} [{fields}]");
                        }
                    }
                    return 0;
                }
                case "socs":
                {
                    foreach (var provider in registry.All)
                    {
                        if (provider.Socs.Count == 0)
                            continue;
                        Console.WriteLine($"{provider.Id}: {provider.Socs.Count} SoCs");
                        Console.WriteLine("  " + string.Join(", ", provider.Socs.Select(s =>
                            s.Bl ? s.Id : $"{s.Id}(no-bl)")));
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
            Robo-OS Imager (C#) CLI

              --cli ld
              --cli rkflash --image <raw.img> [--storage emmc|sd] [--loader <bin>] [--rkdeveloptool <path>]
              --cli erase-qspi [--loader <bin>] --yes [--rkdeveloptool <path>]
              --cli write --image <img[.xz|.gz|.zip]> --device <path> [--verify]
              --cli detect --provider <id> [--opt key=value ...]
              --cli version
              --cli providers
              --cli socs
              --cli run --provider <id> --mode <mode> [--image <path>] [--opt key=value ...]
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

    private static (string Provider, string Mode, string Image, IReadOnlyDictionary<string, string> Options)
        ParseRunArgs(string[] args)
    {
        string? provider = null, mode = null, image = string.Empty;
        var options = new Dictionary<string, string>(StringComparer.Ordinal);

        for (var i = 0; i < args.Length; i++)
        {
            switch (args[i])
            {
                case "--provider":
                    provider = Next(args, ref i);
                    break;
                case "--mode":
                    mode = Next(args, ref i);
                    break;
                case "--image":
                    image = Next(args, ref i) ?? string.Empty;
                    break;
                case "--opt":
                    var pair = Next(args, ref i) ?? throw new ArgumentException("--opt needs key=value");
                    var split = pair.IndexOf('=');
                    if (split <= 0)
                        throw new ArgumentException("--opt needs key=value");
                    options[pair[..split]] = pair[(split + 1)..];
                    break;
                default:
                    throw new ArgumentException($"unexpected argument: {args[i]}");
            }
        }

        if (string.IsNullOrEmpty(provider) || string.IsNullOrEmpty(mode))
            throw new ArgumentException("run needs --provider and --mode");
        return (provider!, mode!, image, options);
    }

    private static string? Next(string[] args, ref int i) =>
        i + 1 < args.Length ? args[++i] : null;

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
