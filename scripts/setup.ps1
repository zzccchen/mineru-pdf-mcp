[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot

Push-Location $projectRoot
try {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv is not installed or is not available on PATH."
    }

    uv sync --python 3.12
    if ($LASTEXITCODE -ne 0) {
        throw "uv sync failed with exit code $LASTEXITCODE."
    }

    New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "output") | Out-Null
    Write-Host "Environment ready: $projectRoot\.venv"
    Write-Host "For the faster MinerU backend, also run: .\scripts\setup-mineru.ps1"
    Write-Host "Next: .\scripts\doctor.ps1"
}
finally {
    Pop-Location
}
