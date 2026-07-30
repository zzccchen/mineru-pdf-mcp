[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$mcpExe = Join-Path $projectRoot ".venv\Scripts\paddleocr_mcp.exe"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

& $pythonExe (Join-Path $PSScriptRoot "doctor.py")
if ($LASTEXITCODE -ne 0) {
    throw "Python/GPU diagnostics failed with exit code $LASTEXITCODE."
}

if (-not (Test-Path -LiteralPath $mcpExe)) {
    throw "paddleocr_mcp.exe was not installed."
}

& $mcpExe --help | Select-Object -First 8
if ($LASTEXITCODE -ne 0) {
    throw "PaddleOCR MCP CLI check failed with exit code $LASTEXITCODE."
}

Write-Host "Diagnostics passed. Model weights are intentionally not downloaded by this check."
