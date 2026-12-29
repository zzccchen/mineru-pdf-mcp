[CmdletBinding()]
param(
    [string]$InputPdf
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv-standard\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

$arguments = @((Join-Path $PSScriptRoot "smoke_pdf_mcp.py"))
if ($InputPdf) {
    $arguments += @("--input", $InputPdf)
}
& $pythonExe -X utf8 @arguments
if ($LASTEXITCODE -ne 0) {
    throw "MinerU PDF MCP smoke test failed."
}
