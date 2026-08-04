[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$environment = Join-Path $projectRoot ".venv-mineru"
$pythonExe = Join-Path $environment "Scripts\python.exe"
$lmdeployWheel = "https://github.com/InternLM/lmdeploy/releases/download/v0.11.1/lmdeploy-0.11.1%2Bcu128-cp312-cp312-win_amd64.whl"

Push-Location $projectRoot
try {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv is not installed or is not available on PATH."
    }

    uv venv $environment --python 3.12
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create the MinerU virtual environment."
    }

    uv pip install --python $pythonExe "mineru[all]==3.4.4"
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install MinerU."
    }

    # The ordinary Windows dependency resolution selects CPU PyTorch and a
    # non-CUDA LMDeploy wheel. RTX 50-series GPUs require these cu128 builds.
    uv pip install --python $pythonExe --reinstall --no-deps $lmdeployWheel
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install the CUDA 12.8 LMDeploy wheel."
    }
    uv pip install --python $pythonExe --index-url https://download.pytorch.org/whl/cu128 --reinstall "torch==2.8.0" "torchvision==0.23.0"
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install CUDA 12.8 PyTorch."
    }

    uv pip check --python $pythonExe
    if ($LASTEXITCODE -ne 0) {
        throw "MinerU dependency validation failed."
    }

    & $pythonExe -c "import torch, lmdeploy; assert torch.cuda.is_available(); print(f'MinerU GPU runtime ready: {torch.cuda.get_device_name(0)}, torch={torch.__version__}, lmdeploy={lmdeploy.__version__}')"
    if ($LASTEXITCODE -ne 0) {
        throw "MinerU CUDA validation failed."
    }

    Write-Host "MinerU environment ready: $environment"
    Write-Host "The first PDF conversion downloads MinerU model weights."
}
finally {
    Pop-Location
}
