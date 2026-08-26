[CmdletBinding()]
param(
    [ValidateSet("auto", "cpu", "gpu")]
    [string]$Device = "auto"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot

function Resolve-DeviceProfile {
    param([string]$RequestedDevice)

    if ($RequestedDevice -ne "auto") {
        return $RequestedDevice
    }
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($null -eq $nvidiaSmi) {
        return "cpu"
    }
    $gpuNames = & $nvidiaSmi.Source --query-gpu=name --format=csv,noheader 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $gpuNames) {
        return "cpu"
    }
    $configuredCuda = $env:CUDA_PATH
    if ($configuredCuda -and (Test-Path -LiteralPath (Join-Path $configuredCuda "bin"))) {
        return "gpu"
    }
    $cudaRoot = Join-Path $env:ProgramFiles "NVIDIA GPU Computing Toolkit\CUDA"
    $cudaInstall = Get-ChildItem -LiteralPath $cudaRoot -Directory -ErrorAction SilentlyContinue |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName "bin") } |
        Select-Object -First 1
    if ($null -ne $cudaInstall) {
        return "gpu"
    }
    return "cpu"
}

$selectedDevice = Resolve-DeviceProfile $Device

Push-Location $projectRoot
try {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv is not installed or is not available on PATH."
    }

    $syncArguments = @("sync", "--python", "3.12")
    if ($selectedDevice -eq "gpu") {
        $syncArguments += @("--extra", "paddle-gpu")
    }
    & uv @syncArguments
    if ($LASTEXITCODE -ne 0) {
        throw "uv sync failed with exit code $LASTEXITCODE."
    }

    & (Join-Path $PSScriptRoot "setup-mineru.ps1") -Device $selectedDevice
    if ($LASTEXITCODE -ne 0) {
        throw "MinerU setup failed with exit code $LASTEXITCODE."
    }

    New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "output") | Out-Null
    Write-Host "Environment ready: $projectRoot\.venv"
    Write-Host "Selected device profile: $selectedDevice"
    Write-Host "Next: .\scripts\doctor.ps1"
}
finally {
    Pop-Location
}
