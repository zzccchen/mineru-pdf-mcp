[CmdletBinding()]
param()
$ErrorActionPreference = "Stop"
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
    & $python (Join-Path $PSScriptRoot "doctor.py") --download
    if ($LASTEXITCODE) { throw "Model installation or verification failed." }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previous
}
