[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

& $pythonExe (Join-Path $PSScriptRoot "doctor.py")
if ($LASTEXITCODE -ne 0) {
    throw "Adaptive runtime diagnostics failed with exit code $LASTEXITCODE."
}

Write-Host "Diagnostics passed. Model weights are intentionally not downloaded by this check."
