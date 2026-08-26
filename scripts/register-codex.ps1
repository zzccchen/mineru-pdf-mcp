[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$launcher = Join-Path $PSScriptRoot "pdf_mcp_server.py"
$serverName = "paddleocr_pdf_local"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "The local PDF MCP runtime is not installed. Run .\scripts\setup.ps1 first."
}
if (-not (Get-Command codex -ErrorAction SilentlyContinue)) {
    throw "codex is not installed or is not available on PATH."
}

& codex mcp get $serverName *> $null
$alreadyExists = $LASTEXITCODE -eq 0
if ($alreadyExists -and -not $Force) {
    throw "MCP server '$serverName' already exists. Re-run with -Force to replace it."
}
if ($alreadyExists) {
    & codex mcp remove $serverName
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to remove existing MCP configuration."
    }
}

& codex mcp add $serverName -- $pythonExe $launcher
if ($LASTEXITCODE -ne 0) {
    throw "Failed to register enhanced PaddleOCR PDF MCP with Codex."
}

$configPath = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".codex\config.toml"
$configText = [System.IO.File]::ReadAllText($configPath)
$sectionHeader = "[mcp_servers.$serverName]"
$sectionStart = $configText.IndexOf($sectionHeader, [StringComparison]::Ordinal)
if ($sectionStart -lt 0) {
    throw "Codex MCP configuration was added, but its TOML section could not be located."
}
$nextSection = $configText.IndexOf("`n[", $sectionStart + $sectionHeader.Length, [StringComparison]::Ordinal)
$sectionEnd = if ($nextSection -ge 0) { $nextSection + 1 } else { $configText.Length }
$sectionText = $configText.Substring($sectionStart, $sectionEnd - $sectionStart)
if ($sectionText -notmatch "(?m)^startup_timeout_sec\s*=") {
    $newline = if ($configText.Contains("`r`n")) { "`r`n" } else { "`n" }
    $insertAt = $configText.IndexOf($newline, $sectionStart, [StringComparison]::Ordinal) + $newline.Length
    $timeoutConfig = "startup_timeout_sec = 30${newline}tool_timeout_sec = 1800${newline}"
    $configText = $configText.Insert($insertAt, $timeoutConfig)
    [System.IO.File]::WriteAllText(
        $configPath,
        $configText,
        [System.Text.UTF8Encoding]::new($false)
    )
}

Write-Host "Registered '$serverName' with Codex."
Write-Host "The pdf_to_markdown tool automatically selects MinerU GPU Hybrid or CPU Pipeline."
Write-Host "Configured startup_timeout_sec = 30 and tool_timeout_sec = 1800."
Write-Host "Restart Codex to load the new MCP server."
