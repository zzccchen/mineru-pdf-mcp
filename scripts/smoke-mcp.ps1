[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

& $pythonExe (Join-Path $PSScriptRoot "smoke_mcp.py")
if ($LASTEXITCODE -ne 0) {
    throw "MCP smoke test failed with exit code $LASTEXITCODE."
}

