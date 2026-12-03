# Check which catalog tools are available on Windows.
# Looks on PATH and in this directory (tools/windows).
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$manifest = Get-Content (Join-Path $here "tools.manifest.json") -Raw | ConvertFrom-Json

"{0,-16} {1,-16} {2}" -f "TOOL", "WINDOWS", "STATUS"
foreach ($tool in $manifest.tools) {
    $found = $null
    foreach ($exe in ($tool.exe -split " ")) {
        $cmd = Get-Command $exe -ErrorAction SilentlyContinue
        if ($cmd) { $found = $cmd.Source; break }
        $candidate = Join-Path $here $exe
        if (Test-Path $candidate) { $found = $candidate; break }
    }
    $status = if ($found) { "OK  $found" } else { "missing ($($tool.windows))" }
    "{0,-16} {1,-16} {2}" -f $tool.id, $tool.windows, $status
}
