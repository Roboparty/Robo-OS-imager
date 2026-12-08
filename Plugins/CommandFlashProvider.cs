using System.Diagnostics;
using System.Text;
using System.Text.RegularExpressions;
using RoboOSImager.Providers;
using RoboOSImager.Services;

namespace RoboOSImager.Plugins;

// Runs manifest-declared command templates. One process per step.
// A token may reference {field}, {image}, {assets} or {pluginDir}.
public sealed class CommandFlashProvider : IFlashProvider
{
    private static readonly Regex Token = new(@"\{([A-Za-z0-9_.\-]+)\}", RegexOptions.Compiled);

    private readonly PluginManifest _manifest;
    private readonly string _pluginDir;

    public CommandFlashProvider(PluginManifest manifest, string pluginDir)
    {
        _manifest = manifest;
        _pluginDir = pluginDir;
        Forms = PluginForms.Build(manifest);
    }

    public string Id => _manifest.Id;
    public string DisplayName => _manifest.Name;
    public string? Version => _manifest.Version;
    public IReadOnlyList<string>? Platforms => _manifest.Platforms;
    public IReadOnlyList<string> Modes => _manifest.Modes;
    public FlashClass Class => _manifest.ResolvedClass;
    public IReadOnlyList<ModeSpec> Forms { get; }
    public IReadOnlyDictionary<string, Dictionary<string, string>>? DeviceDefaults => _manifest.DeviceDefaults;

    public async Task<IReadOnlyList<DeviceInfo>> DetectAsync(
        IReadOnlyDictionary<string, string> options, Action<string> log, CancellationToken ct = default)
    {
        if (_manifest.EffectiveCommands is null ||
            !_manifest.EffectiveCommands.TryGetValue("detect", out var steps))
            return Array.Empty<DeviceInfo>();

        var output = await RunStepsAsync(steps, string.Empty, WithAssets(options), log, ct).ConfigureAwait(false);
        var devices = new List<DeviceInfo>();
        var index = 0;
        foreach (var line in output.Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
            devices.Add(new DeviceInfo((index++).ToString(), line));
        return devices;
    }

    public async Task<FlashResult> FlashAsync(FlashRequest request, Action<string> log,
        IProgress<FlashProgress>? progress = null, CancellationToken ct = default)
    {
        if (_manifest.EffectiveCommands is null ||
            !_manifest.EffectiveCommands.TryGetValue(request.Mode, out var steps))
            throw new InvalidOperationException($"{Id}: no command template for mode '{request.Mode}'");

        await RunStepsAsync(steps, request.ImagePath, WithAssets(request.Options), log, ct).ConfigureAwait(false);
        return new FlashResult(true);
    }

    private Dictionary<string, string> WithAssets(IReadOnlyDictionary<string, string> options)
    {
        var merged = new Dictionary<string, string>(options);

        // Per-board defaults first (user options still win): specific device, then "*".
        if (_manifest.DeviceDefaults is { Count: > 0 } dd)
        {
            var dev = merged.TryGetValue("device", out var d) ? d : "";
            if (!string.IsNullOrEmpty(dev) && dd.TryGetValue(dev, out var perDev))
                foreach (var kv in perDev)
                    if (!merged.ContainsKey(kv.Key)) merged[kv.Key] = kv.Value;
            if (dd.TryGetValue("*", out var wild))
                foreach (var kv in wild)
                    if (!merged.ContainsKey(kv.Key)) merged[kv.Key] = kv.Value;
        }

        // Apply form defaults (tool paths, addresses, ...) so detect/detect-like
        // commands and CLI calls do not fail on missing {tokens}.
        foreach (var form in Forms)
            foreach (var field in form.Fields)
                if (!merged.ContainsKey(field.Name) && !string.IsNullOrEmpty(field.Default))
                    merged[field.Name] = field.Default!;

        merged.TryAdd("assets", Path.Combine(AppContext.BaseDirectory, "Assets"));
        merged.TryAdd("pluginDir", _pluginDir);
        return merged;
    }

    private async Task<string> RunStepsAsync(IEnumerable<List<string>> steps, string image,
        Dictionary<string, string> vars, Action<string> log, CancellationToken ct)
    {
        vars["image"] = image;
        var output = new StringBuilder();

        foreach (var step in steps)
        {
            if (step.Count == 0)
                continue;
            var argv = step.Select(token => Substitute(token, vars)).ToList();
            var (code, text) = await RunAsync(argv, log, ct).ConfigureAwait(false);
            output.Append(text);
            if (code != 0)
                throw new InvalidOperationException($"{Id}: command failed: {string.Join(' ', argv)}");
        }

        return output.ToString();
    }

    private static string Substitute(string token, IReadOnlyDictionary<string, string> vars) =>
        Token.Replace(token, match => vars.TryGetValue(match.Groups[1].Value, out var value)
            ? value
            : throw new InvalidOperationException(
                $"{match.Groups[1].Value} is not set (missing form value?)"));

    private async Task<(int Code, string Output)> RunAsync(List<string> argv,
        Action<string> log, CancellationToken ct)
    {
        var program = ProgramResolver.Resolve(argv[0]);
        if (!ProgramResolver.IsResolved(program) &&
            !program.Contains('/') && !program.Contains('\\'))
        {
            var hint = OperatingSystem.IsWindows()
                ? @"把可执行文件放到 tools\windows\ 或加入 PATH"
                : "安装到 PATH 或放到 tools/linux/";
            throw new InvalidOperationException(
                $"找不到工具 '{argv[0]}'（插件 {Id}）。{hint}。");
        }

        var arguments = argv.Skip(1).ToList();
        if (program.EndsWith(".py", StringComparison.OrdinalIgnoreCase))
        {
            // Windows cannot execute a .py file directly (no shebang support),
            // so run it through the Python interpreter.
            var interpreter = ProgramResolver.ResolveInterpreter("python3");
            if (!ProgramResolver.IsResolved(interpreter))
                throw new InvalidOperationException(
                    $"插件 {Id} 需要 Python 来运行 {program}，但找不到解释器。");
            arguments.Insert(0, program);
            program = interpreter;
        }

        var psi = new ProcessStartInfo
        {
            FileName = program,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            WorkingDirectory = _pluginDir,
        };
        foreach (var arg in arguments)
            psi.ArgumentList.Add(arg);

        log("+ " + string.Join(' ', argv));

        Process proc;
        try
        {
            proc = Process.Start(psi) ?? throw new InvalidOperationException($"cannot start {argv[0]}");
        }
        catch (Exception ex) when (ex is not InvalidOperationException)
        {
            throw new InvalidOperationException($"cannot start {argv[0]}: {ex.Message}");
        }

        using (proc)
        {
            var buffer = new StringBuilder();
            proc.OutputDataReceived += (_, e) => { if (e.Data is not null) { log(e.Data); buffer.AppendLine(e.Data); } };
            proc.ErrorDataReceived += (_, e) => { if (e.Data is not null) { log(e.Data); buffer.AppendLine(e.Data); } };
            proc.BeginOutputReadLine();
            proc.BeginErrorReadLine();

            try
            {
                await proc.WaitForExitAsync(ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                try { proc.Kill(true); } catch { /* ignore */ }
                throw;
            }

            return (proc.ExitCode, buffer.ToString());
        }
    }
}
