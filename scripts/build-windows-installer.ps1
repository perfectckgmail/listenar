<#
.SYNOPSIS
    Build the Windows setup installer (NSIS setup.exe) on a Windows machine.

.DESCRIPTION
    One command from a clean checkout to an installable setup.exe:

        pwsh -File scripts\build-windows-installer.ps1

    It builds the Python sidecars, the frontend and the Tauri bundle, then
    reports where the installer landed and how big it is. The installer
    detects the machine it is run on, installs the WebView2 runtime and the
    Visual C++ runtime when they are missing, and needs nothing else from
    the person installing it.

    The GitHub Actions workflow (.github\workflows\release.yml) does the same
    thing on a Windows runner; this script is for building it locally.

.PARAMETER SkipSidecars
    Reuse the sidecars that are already in tauri\src-tauri\binaries instead
    of building them again.

.PARAMETER SkipFrontend
    Reuse the frontend build that is already in tauri\dist.
#>
[CmdletBinding()]
param(
    [switch]$SkipSidecars,
    [switch]$SkipFrontend
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$tauriDir = Join-Path $repoRoot 'tauri'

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

function Assert-Tool {
    param([string]$Name, [string]$Hint, [string[]]$Probe)

    foreach ($candidate in $Probe) {
        if (Get-Command $candidate -ErrorAction SilentlyContinue) {
            return $candidate
        }
    }
    throw "$Name was not found. $Hint"
}

Write-Step 'Checking the build tools'
$bun = Assert-Tool -Name 'Bun' -Hint 'Install it with: powershell -c "irm bun.sh/install.ps1 | iex"' -Probe @('bun')
$rustc = Assert-Tool -Name 'Rust' -Hint 'Install it with: https://rustup.rs (the MSVC toolchain needs Visual Studio Build Tools).' -Probe @('rustc')
$python = Assert-Tool -Name 'Python' -Hint 'Install Python 3.12 from python.org and tick "Add python.exe to PATH".' -Probe @('py', 'python', 'python3')
Write-Host "    bun    $((& $bun --version).Trim())"
Write-Host "    rustc  $((& $rustc --version).Trim())"
Write-Host "    python $((& $python --version) 2>&1)"

if (-not $SkipSidecars) {
    Write-Step 'Building the Python sidecars'
    Invoke-Native -FilePath 'pwsh' -Arguments @('-NoProfile', '-File', (Join-Path $PSScriptRoot 'build-server.ps1')) -WorkingDirectory $repoRoot
}
else {
    Write-Step 'Reusing the existing sidecars'
}

Write-Step 'Installing the JavaScript dependencies'
Invoke-Native -FilePath $bun -Arguments @('install') -WorkingDirectory $repoRoot

if (-not $SkipFrontend) {
    Write-Step 'Building the frontend'
    Invoke-Native -FilePath $bun -Arguments @('run', 'build') -WorkingDirectory $tauriDir
}
else {
    Write-Step 'Reusing the existing frontend build'
}

Write-Step 'Building the NSIS setup installer (this takes a while)'
Invoke-Native -FilePath $bun -Arguments @('run', 'tauri', 'build', '--bundles', 'nsis') -WorkingDirectory $tauriDir

$nsisDir = Join-Path $tauriDir 'src-tauri\target\release\bundle\nsis'
$installers = @(Get-ChildItem -Path $nsisDir -Filter '*setup.exe' -ErrorAction SilentlyContinue)
if ($installers.Count -eq 0) {
    throw "No setup.exe was produced in $nsisDir"
}

Write-Host ''
Write-Host 'The Windows installer is ready:' -ForegroundColor Green
foreach ($installer in $installers) {
    $size = [math]::Round($installer.Length / 1MB, 1)
    Write-Host ("    {0}" -f $installer.FullName) -ForegroundColor Green
    Write-Host ("    {0} MB" -f $size) -ForegroundColor Green
}
Write-Host ''
Write-Host 'Double-click it on the target machine. It checks the machine, installs what is missing and starts the app.' -ForegroundColor Green
