# Install the Python-based catalog tools on Windows.
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\windows\install-python-tools.ps1
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Resolve-Path (Join-Path $here '..\..')

# The machine-wide proxy is often dead; github/PyPI are reachable directly.
$env:NO_PROXY = '*'
$env:no_proxy = '*'

python -m pip install --disable-pip-version-check --upgrade mtkclient
python -m pip install --disable-pip-version-check --upgrade pyamlboot==1.0.0 snagboot==3.1.0

# bkerler/edl has no usable PyPI release; install from source.
try {
    python -m pip install --disable-pip-version-check --upgrade "git+https://github.com/bkerler/edl.git"
} catch {
    Write-Warning "git install failed; download codeload tarball and pip install the folder instead"
}

# edl 3.62 references ModuleType before importing it; patch it.
python (Join-Path $root 'tools\fix_edl_moduletype.py')

Write-Host "done: mtk, edl, boot-g12.py, snagrecover, snagflash"
