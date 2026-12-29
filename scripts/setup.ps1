[CmdletBinding(DefaultParameterSetName = "Download")]
param(
    [Parameter(ParameterSetName = "Download")][switch]$DirectDownload,
    [Parameter(ParameterSetName = "Existing")][switch]$SkipModelDownload
)
$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT" -or $env:PROCESSOR_ARCHITECTURE -ne "AMD64") {
    throw "This runtime requires Windows x64 and a 64-bit PowerShell session."
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "Install uv first: https://docs.astral.sh/uv/getting-started/installation/"
}
$root = Split-Path -Parent $PSScriptRoot
$previous = $env:UV_PROJECT_ENVIRONMENT
try {
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $root ".venv-standard"
    if (-not (Test-Path -LiteralPath $env:UV_PROJECT_ENVIRONMENT)) {
        uv venv --relocatable --python 3.12 $env:UV_PROJECT_ENVIRONMENT
        if ($LASTEXITCODE) { throw "Could not create the MinerU environment." }
    }
    uv sync --project $root --locked --python 3.12
    if ($LASTEXITCODE) { throw "Could not install the locked MinerU environment." }
    $python = Join-Path $env:UV_PROJECT_ENVIRONMENT "Scripts\python.exe"
    $checkArgs = @((Join-Path $PSScriptRoot "doctor.py"))
    if (-not $SkipModelDownload) { $checkArgs += "--download" }
    if ($DirectDownload) { $checkArgs += "--direct-download" }
    & $python -X utf8 @checkArgs
    if ($LASTEXITCODE) { throw "Model installation or verification failed." }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previous
}
