<#
.SYNOPSIS
    Build the Listenar Python sidecars (listenar-server.exe, listenar-mcp.exe)
    on Windows.

.DESCRIPTION
    Mirrors scripts/build-server.sh, which only runs on macOS and Linux.

    The CPU-only PyTorch build is installed first on purpose: the plain PyPI
    wheel for Windows carries the CUDA runtime (about 2.5 GB) and PyInstaller
    would pack all of that into the sidecar. The bundled sidecar is what the
    NSIS setup installer ships, so its size is what the installer size is
    made of.

    The results are copied into tauri\src-tauri\binaries with the platform
    suffix the Tauri bundler expects, because externalBin entries are looked
    up as <name>-<target-triple>.exe.

.PARAMETER SkipSetup
    Reuse the existing backend\venv instead of installing the Python
    dependencies again.

.EXAMPLE
    pwsh -File scripts\build-server.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipSetup
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot 'backend'
$venvDir = Join-Path $backendDir 'venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
$binariesDir = Join-Path $repoRoot 'tauri\src-tauri\binaries'

function Write-Step {
    param([string]$Message)
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Invoke-Native {
    param([string]$FilePath, [string[]]$Arguments, [string]$WorkingDirectory)

    Write-Host "    $FilePath $($Arguments -join ' ')" -ForegroundColor DarkGray
    Push-Location $WorkingDirectory
    try {
        & $FilePath @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$FilePath exited with code $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }
}

Write-Step 'Locating Python 3.12'
$systemPython = $null
foreach ($candidate in @('py', 'python', 'python3')) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        $systemPython = $candidate
        break
    }
}
if (-not $systemPython) {
    throw 'Python was not found. Install Python 3.12 from python.org and tick "Add python.exe to PATH".'
}
if (-not (Test-Path $venvPython)) {
    Write-Step 'Creating backend\venv'
    Invoke-Native -FilePath $systemPython -Arguments @('-m', 'venv', $venvDir) -WorkingDirectory $repoRoot
}
else {
    Write-Step 'Reusing the existing backend\venv'
}

if (-not $SkipSetup) {
    Write-Step 'Installing the build tooling'
    Invoke-Native -FilePath $venvPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip') -WorkingDirectory $repoRoot
    Invoke-Native -FilePath $venvPython -Arguments @('-m', 'pip', 'install', 'pyinstaller') -WorkingDirectory $repoRoot

    Write-Step 'Installing CPU-only PyTorch (keeps the CUDA runtime out of the binary)'
    Invoke-Native -FilePath $venvPython -Arguments @(
        '-m', 'pip', 'install',
        'torch==2.10.0+cpu', 'torchaudio==2.10.0+cpu',
        '--index-url', 'https://download.pytorch.org/whl/cpu'
    ) -WorkingDirectory $repoRoot

    Write-Step 'Installing the Python dependencies'
    Invoke-Native -FilePath $venvPython -Arguments @('-m', 'pip', 'install', '-r', 'requirements.txt') -WorkingDirectory $backendDir
    # These three pin versions that clash with ours, so they go in without
    # their own dependency trees. The same three lines run in CI.
    Invoke-Native -FilePath $venvPython -Arguments @(
        '-m', 'pip', 'install', '--no-deps', 'chatterbox-tts', 'hume-tada', 'omnivoice'
    ) -WorkingDirectory $repoRoot
}

Write-Step 'Building the server sidecar (this takes a while)'
Invoke-Native -FilePath $venvPython -Arguments @('build_binary.py') -WorkingDirectory $backendDir

Write-Step 'Building the MCP shim sidecar'
Invoke-Native -FilePath $venvPython -Arguments @('build_binary.py', '--shim') -WorkingDirectory $backendDir

Write-Step 'Copying the sidecars next to the Tauri project'
New-Item -ItemType Directory -Force -Path $binariesDir | Out-Null
$target = 'x86_64-pc-windows-msvc'
if (Get-Command rustc -ErrorAction SilentlyContinue) {
    $rustTriple = (rustc --print host-tuple).Trim()
    if ($rustTriple) {
        $target = $rustTriple
    }
}
$copied = @()
foreach ($name in @('listenar-server', 'listenar-mcp')) {
    $built = Join-Path $backendDir "dist\$name.exe"
    if (-not (Test-Path $built)) {
        throw "$built was not produced"
    }
    $target_path = Join-Path $binariesDir "$name-$target.exe"
    Copy-Item -Path $built -Destination $target_path -Force
    $copied += $target_path
}

foreach ($path in $copied) {
    $size = [math]::Round((Get-Item $path).Length / 1MB, 1)
    Write-Host ("    {0}  ({1} MB)" -f (Split-Path -Leaf $path), $size) -ForegroundColor Green
}

Write-Host ''
Write-Host 'Sidecars are ready.' -ForegroundColor Green
