[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

& $pythonExe (Join-Path $PSScriptRoot "e2e_test.py")
if ($LASTEXITCODE -ne 0) {
    throw "End-to-end inference test failed with exit code $LASTEXITCODE."
}

