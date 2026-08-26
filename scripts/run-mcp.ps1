[CmdletBinding()]
param(
    [ValidateSet("auto", "cpu", "gpu")]
    [string]$Device = "auto"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$launcher = Join-Path $PSScriptRoot "run_mcp.py"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "PaddleOCR MCP is not installed. Run .\scripts\setup.ps1 first."
}

if ($Device -eq "auto") {
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($null -ne $nvidiaSmi) {
        $gpuNames = & $nvidiaSmi.Source --query-gpu=name --format=csv,noheader 2>$null
        $Device = if ($LASTEXITCODE -eq 0 -and $gpuNames) { "gpu" } else { "cpu" }
    }
    else {
        $Device = "cpu"
    }
}

$env:PADDLEOCR_MCP_MODEL = "PaddleOCR-VL-1.6"
$env:PADDLEOCR_MCP_PPOCR_SOURCE = "local"
$env:PADDLEOCR_MCP_DEVICE = if ($Device -eq "gpu") { "gpu:0" } else { "cpu" }
$env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK = "True"

& $pythonExe $launcher
exit $LASTEXITCODE
