using System.Diagnostics;
using System.Text.Json;
using RoboOSImager.Providers;
using RoboOSImager.Services;

namespace RoboOSImager.Plugins;

// Adapts an external process plugin to IFlashProvider using a JSON-lines
// protocol on stdin/stdout. One command per process; the process prints JSON
// lines and exits.
public sealed class ProcessFlashProvider : IFlashProvider
{
    private readonly PluginManifest _manifest;
    private readonly string _pluginDir;

    public ProcessFlashProvider(PluginManifest manifest, string pluginDir)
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
    public IReadOnlyList<BoardInfo> Boards => _manifest.ResolvedBoards;
    public IReadOnlyList<SocInfo> Socs => _manifest.ResolvedSocs;
    public string? Soc => _manifest.Soc;
    public string? SocName => _manifest.SocName;
    public string SocLabel => _manifest.SocLabel;

    public async Task<IReadOnlyList<DeviceInfo>> DetectAsync(
        IReadOnlyDictionary<string, string> options, Action<string> log, CancellationToken ct = default)
    {
        var command = new { cmd = "detect", options = WithAssets(options) };
        var result = await ExecuteAsync(command, log, null, ct).ConfigureAwait(false);
        return result.Devices;
    }

    public async Task<FlashResult> FlashAsync(FlashRequest request, Action<string> log,
        IProgress<FlashProgress>? progress = null, CancellationToken ct = default)
    {
        var command = new
        {
            cmd = "flash",
            mode = request.Mode,
            image = request.ImagePath,
            options = WithAssets(request.Options),
        };
        var result = await ExecuteAsync(command, log, progress, ct).ConfigureAwait(false);
        return new FlashResult(true, result.Sha256);
    }

    private Dictionary<string, string> WithAssets(IReadOnlyDictionary<string, string> options)
    {
        // Per-board defaults + "*" + form defaults (user options win).
        var merged = _manifest.ApplyDefaults(options);
        merged.TryAdd("assets", Path.Combine(AppContext.BaseDirectory, "Assets"));
        merged.TryAdd("pluginDir", _pluginDir);
        return merged;
    }

    private async Task<PluginResult> ExecuteAsync(object command, Action<string> log,
        IProgress<FlashProgress>? progress, CancellationToken ct)
    {
        var exec = Path.Combine(_pluginDir, _manifest.EffectiveExec);
        if (!File.Exists(exec))
            throw new InvalidOperationException($"插件 {Id} 缺少文件: {exec}");

        var interpreter = _manifest.EffectiveInterpreter;
        var psi = new ProcessStartInfo
        {
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            WorkingDirectory = _pluginDir,
        };
        if (!string.IsNullOrEmpty(interpreter))
        {
            psi.FileName = ProgramResolver.ResolveInterpreter(interpreter);
            psi.ArgumentList.Add(exec);
        }
        else
        {
            psi.FileName = exec;
        }

        var toolDirs = ProgramResolver.ToolDirectories();
        if (toolDirs.Count > 0)
        {
            var existingPath = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
            psi.Environment["PATH"] = string.Join(Path.PathSeparator, toolDirs)
                                      + Path.PathSeparator + existingPath;
        }

        Process proc;
        try
        {
            proc = Process.Start(psi) ?? throw new InvalidOperationException($"cannot start plugin {Id}");
        }
        catch (Exception ex)
        {
            throw new InvalidOperationException($"cannot start plugin {Id}: {ex.Message}");
        }

        using (proc)
        {
            proc.ErrorDataReceived += (_, e) => { if (e.Data is not null) log(e.Data); };
            proc.BeginErrorReadLine();

            var line = JsonSerializer.Serialize(command);
            await proc.StandardInput.WriteLineAsync(line).ConfigureAwait(false);
            proc.StandardInput.Close();

            var result = new PluginResult();
            try
            {
                string? outLine;
                while ((outLine = await proc.StandardOutput.ReadLineAsync(ct).ConfigureAwait(false)) is not null)
                {
                    if (string.IsNullOrWhiteSpace(outLine))
                        continue;
                    HandleLine(outLine, result, log, progress);
                }

                await proc.WaitForExitAsync(ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                try { proc.Kill(true); } catch { /* ignore */ }
                throw;
            }

            if (result.Error is not null)
                throw new InvalidOperationException($"{Id}: {result.Error}");
            if (!result.Done && proc.ExitCode != 0)
                throw new InvalidOperationException($"{Id}: plugin exited with code {proc.ExitCode}");

            return result;
        }
    }

    private static void HandleLine(string line, PluginResult result,
        Action<string> log, IProgress<FlashProgress>? progress)
    {
        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(line);
        }
        catch (JsonException)
        {
            log(line);
            return;
        }

        using (doc)
        {
            var root = doc.RootElement;

            if (root.TryGetProperty("log", out var logValue) && logValue.ValueKind == JsonValueKind.String)
                log(logValue.GetString() ?? string.Empty);

            if (root.TryGetProperty("devices", out var devices) && devices.ValueKind == JsonValueKind.Array)
                foreach (var d in devices.EnumerateArray())
                {
                    var id = d.TryGetProperty("id", out var i) ? i.GetString() ?? string.Empty : string.Empty;
                    var name = d.TryGetProperty("name", out var n) ? n.GetString() ?? string.Empty : string.Empty;
                    result.Devices.Add(new DeviceInfo(id, name));
                }

            if (root.TryGetProperty("progress", out var pr) && pr.ValueKind == JsonValueKind.Object)
            {
                int? percent = null;
                if (pr.TryGetProperty("percent", out var p) && p.ValueKind == JsonValueKind.Number)
                    percent = p.GetInt32();
                var message = pr.TryGetProperty("message", out var m) && m.ValueKind == JsonValueKind.String
                    ? m.GetString() ?? string.Empty
                    : string.Empty;
                progress?.Report(new FlashProgress(percent, message));
            }

            if (root.TryGetProperty("sha256", out var sha) && sha.ValueKind == JsonValueKind.String)
                result.Sha256 = sha.GetString();

            if (root.TryGetProperty("done", out var done) && done.ValueKind == JsonValueKind.True)
                result.Done = true;

            if (root.TryGetProperty("error", out var error) && error.ValueKind == JsonValueKind.String)
                result.Error = error.GetString();
        }
    }

    private sealed class PluginResult
    {
        public List<DeviceInfo> Devices { get; } = new();
        public bool Done { get; set; }
        public string? Sha256 { get; set; }
        public string? Error { get; set; }
    }
}
