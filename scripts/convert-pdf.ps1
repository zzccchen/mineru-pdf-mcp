[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$InputPdf,

    [string]$OutputDirectory,

    [switch]$PreserveCharts,

    [switch]$SkipFormulaRepair,

    [ValidateSet("auto", "mineru", "paddle")]
    [string]$Backend = "auto",

    [ValidateSet("auto", "cpu", "gpu")]
    [string]$Device = "auto"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$converter = Join-Path $PSScriptRoot "convert_pdf.py"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

$arguments = @(
    $converter,
    "--input", $InputPdf,
    "--backend", $Backend,
    "--device", $Device
)
if ($OutputDirectory) {
    $arguments += @("--output-dir", $OutputDirectory)
}
if ($PreserveCharts) {
    $arguments += "--preserve-charts"
}
if ($SkipFormulaRepair) {
    $arguments += "--skip-formula-repair"
}

& $pythonExe @arguments
if ($LASTEXITCODE -ne 0) {
    throw "PDF conversion failed with exit code $LASTEXITCODE."
}
