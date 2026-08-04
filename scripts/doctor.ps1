[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$mcpExe = Join-Path $projectRoot ".venv\Scripts\paddleocr_mcp.exe"
$mineruPython = Join-Path $projectRoot ".venv-mineru\Scripts\python.exe"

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

if (Test-Path -LiteralPath $mineruPython) {
    & $mineruPython -c 'import torch, lmdeploy, importlib.metadata as m; assert torch.cuda.is_available(); print(f"MinerU {m.version(''mineru'')}: {torch.cuda.get_device_name(0)}, torch={torch.__version__}, lmdeploy={lmdeploy.__version__}")'
    if ($LASTEXITCODE -ne 0) {
        throw "MinerU GPU diagnostics failed with exit code $LASTEXITCODE."
    }
}
else {
    Write-Warning "MinerU runtime not installed; conversions will use the slower PaddleOCR fallback."
}

Write-Host "Diagnostics passed. Model weights are intentionally not downloaded by this check."
