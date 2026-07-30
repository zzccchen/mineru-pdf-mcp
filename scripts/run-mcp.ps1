[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$launcher = Join-Path $PSScriptRoot "run_mcp.py"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "PaddleOCR MCP is not installed. Run .\scripts\setup.ps1 first."
}

$env:PADDLEOCR_MCP_MODEL = "PaddleOCR-VL-1.6"
$env:PADDLEOCR_MCP_PPOCR_SOURCE = "local"
$env:PADDLEOCR_MCP_DEVICE = "gpu:0"
$env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK = "True"

& $pythonExe $launcher
exit $LASTEXITCODE
