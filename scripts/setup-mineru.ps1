[CmdletBinding()]
param(
    [ValidateSet("auto", "cpu", "gpu")]
    [string]$Device = "auto"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$environment = Join-Path $projectRoot ".venv-mineru"
$pythonExe = Join-Path $environment "Scripts\python.exe"
$lmdeployWheel = "https://github.com/InternLM/lmdeploy/releases/download/v0.11.1/lmdeploy-0.11.1%2Bcu128-cp312-cp312-win_amd64.whl"

function Resolve-DeviceProfile {
    param([string]$RequestedDevice)

    if ($RequestedDevice -ne "auto") {
        return $RequestedDevice
    }
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($null -eq $nvidiaSmi) {
        return "cpu"
    }
    $gpuNames = & $nvidiaSmi.Source --query-gpu=name --format=csv,noheader 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $gpuNames) {
        return "cpu"
    }
    $configuredCuda = $env:CUDA_PATH
    if ($configuredCuda -and (Test-Path -LiteralPath (Join-Path $configuredCuda "bin"))) {
        return "gpu"
    }
    $cudaRoot = Join-Path $env:ProgramFiles "NVIDIA GPU Computing Toolkit\CUDA"
    $cudaInstall = Get-ChildItem -LiteralPath $cudaRoot -Directory -ErrorAction SilentlyContinue |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName "bin") } |
        Select-Object -First 1
    if ($null -ne $cudaInstall) {
        return "gpu"
    }
    return "cpu"
}

$selectedDevice = Resolve-DeviceProfile $Device
if ($selectedDevice -eq "gpu") {
    $configuredCuda = $env:CUDA_PATH
    $hasCudaToolkit = $configuredCuda -and (
        Test-Path -LiteralPath (Join-Path $configuredCuda "bin")
    )
    if (-not $hasCudaToolkit) {
        $cudaRoot = Join-Path $env:ProgramFiles "NVIDIA GPU Computing Toolkit\CUDA"
        $hasCudaToolkit = $null -ne (
            Get-ChildItem -LiteralPath $cudaRoot -Directory -ErrorAction SilentlyContinue |
                Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName "bin") } |
                Select-Object -First 1
        )
    }
    if (-not $hasCudaToolkit) {
        throw "GPU profile requires an installed CUDA Toolkit. Use -Device cpu or install CUDA first."
    }
}

Push-Location $projectRoot
try {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv is not installed or is not available on PATH."
    }

    uv venv $environment --clear --python 3.12
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create the MinerU virtual environment."
    }

    $mineruPackage = if ($selectedDevice -eq "gpu") {
        "mineru[all]==3.4.4"
    }
    else {
        "mineru[pipeline]==3.4.4"
    }
    uv pip install --python $pythonExe $mineruPackage
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install MinerU."
    }

    if ($selectedDevice -eq "gpu") {
        # RTX 50-series GPUs require the CUDA 12.8 LMDeploy and PyTorch builds.
        uv pip install --python $pythonExe --reinstall --no-deps $lmdeployWheel
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install the CUDA 12.8 LMDeploy wheel."
        }
        uv pip install --python $pythonExe --index-url https://download.pytorch.org/whl/cu128 --reinstall "torch==2.8.0" "torchvision==0.23.0"
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install CUDA 12.8 PyTorch."
        }
    }

    uv pip check --python $pythonExe
    if ($LASTEXITCODE -ne 0) {
        throw "MinerU dependency validation failed."
    }

    if ($selectedDevice -eq "gpu") {
        & $pythonExe -c "import torch, lmdeploy; assert torch.cuda.is_available(); print(f'MinerU GPU runtime ready: {torch.cuda.get_device_name(0)}, torch={torch.__version__}, lmdeploy={lmdeploy.__version__}')"
    }
    else {
        & $pythonExe -c "import torch, onnxruntime, importlib.metadata as m; print(f'MinerU CPU runtime ready: mineru={m.version(''mineru'')}, torch={torch.__version__}, onnxruntime={onnxruntime.__version__}')"
    }
    if ($LASTEXITCODE -ne 0) {
        throw "MinerU $selectedDevice validation failed."
    }

    Write-Host "MinerU environment ready: $environment"
    Write-Host "Selected device profile: $selectedDevice"
    Write-Host "The first PDF conversion downloads MinerU model weights."
}
finally {
    Pop-Location
}
