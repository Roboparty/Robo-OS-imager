# Build the native MSVC (cl.exe) ports of rkdeveloptool and rpiboot.
#
# Prerequisites:
#   - Visual Studio 2022 Build Tools with the VC++ v143 x64/x86 toolset and
#     Windows 11 SDK (see patches/rkdeveloptool-windows.md / rpiboot-windows.patch)
#   - libusb-1.0.30 (official .7z), extracted — we link the VS2022 import lib
#     and ship the matching libusb-1.0.dll next to each exe.
#
# Usage:  powershell -ExecutionPolicy Bypass -File build-msvc.ps1
$ErrorActionPreference = "Stop"

$Root     = Split-Path -Parent $PSScriptRoot   # tools\windows
$Shims    = Join-Path $PSScriptRoot "shims"
$Ports    = "C:\Users\yjb23.MIKU\AppData\Local\Temp\opencode\ports"
$Libusb   = Join-Path $Ports "libusb"
$LibusbInc  = Join-Path $Libusb "include"
$LibusbLib  = Join-Path $Libusb "VS2022\MS64\dll\libusb-1.0.lib"
$LibusbDll  = Join-Path $Libusb "VS2022\MS64\dll\libusb-1.0.dll"

$vswhere = "C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) { throw "vswhere.exe not found — is VS Build Tools installed?" }
$Vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $Vs) { throw "MSVC VC.Tools.x86.x64 not found — run: winget install Microsoft.VisualStudio.2022.BuildTools" }
$Vcvars = Join-Path $Vs "VC\Auxiliary\Build\vcvars64.bat"
if (-not (Test-Path $Vcvars)) { throw "vcvars64.bat not found under $Vs" }

function Invoke-Cl([string]$srcDir, [string]$files, [string]$outName) {
    $cmd = "call `"$Vcvars`" >nul && cd /d `"$srcDir`" && cl /nologo /O2 /EHsc /D_CRT_SECURE_NO_WARNINGS /I`"$Shims`" /FI`"$Shims\win32_compat.h`" /I`"$LibusbInc`" $files /link /OUT:$outName `"$LibusbLib`""
    cmd /c $cmd
    if ($LASTEXITCODE -ne 0) { throw "cl failed for $outName" }
}

# --- rkdeveloptool (C++) ---
$rk = Join-Path $Ports "rkdeveloptool"
if (-not (Test-Path (Join-Path $rk "config.h"))) {
    Set-Content -Path (Join-Path $rk "config.h") -Value '#define PACKAGE_VERSION "1.32"' -Encoding ascii
}
Invoke-Cl $rk "main.cpp crc.cpp RKBoot.cpp RKComm.cpp RKDevice.cpp RKImage.cpp RKLog.cpp RKScan.cpp" "rkdeveloptool.exe"

# --- rpiboot (C) ---
$rp = Join-Path $Ports "usbboot"
Invoke-Cl $rp "main.c bootfiles.c decode_duid.c" "rpiboot.exe"

# --- install into tools\windows ---
function Install-Tool([string]$exe, [string]$destDir) {
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    Copy-Item $exe $destDir -Force
    Copy-Item $LibusbDll (Join-Path $destDir "libusb-1.0.dll") -Force
}

Install-Tool (Join-Path $rk "rkdeveloptool.exe") (Join-Path $Root "rkdeveloptool")
Install-Tool (Join-Path $rp "rpiboot.exe") (Join-Path $Root "rpiboot")

Write-Host "Done. rkdeveloptool.exe and rpiboot.exe installed under $Root"
