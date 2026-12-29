[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv-standard\Scripts\python.exe"
$launcher = Join-Path $PSScriptRoot "pdf_mcp_server.py"
$serverName = "mineru-pdf-mcp"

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
# The CLI replaces an existing entry. Keep it intact until the add succeeds.
& codex mcp add $serverName -- $pythonExe $launcher
if ($LASTEXITCODE -ne 0) {
    throw "Failed to register MinerU Standard PDF MCP with Codex."
}

$codexHome = if ($env:CODEX_HOME) {
    $env:CODEX_HOME
} else {
    Join-Path ([Environment]::GetFolderPath("UserProfile")) ".codex"
}
$configPath = Join-Path $codexHome "config.toml"
$configText = [System.IO.File]::ReadAllText($configPath)
$sectionHeader = "[mcp_servers.$serverName]"
$sectionStart = $configText.IndexOf($sectionHeader, [StringComparison]::Ordinal)
if ($sectionStart -lt 0) {
    throw "Codex MCP configuration was added, but its TOML section could not be located."
}
$nextSection = $configText.IndexOf("`n[", $sectionStart + $sectionHeader.Length, [StringComparison]::Ordinal)
$sectionEnd = if ($nextSection -ge 0) { $nextSection + 1 } else { $configText.Length }
$sectionText = $configText.Substring($sectionStart, $sectionEnd - $sectionStart)
$missing = @()
if ($sectionText -notmatch "(?m)^\s*startup_timeout_sec\s*=") {
    $missing += "startup_timeout_sec = 30"
}
if ($sectionText -notmatch "(?m)^\s*tool_timeout_sec\s*=") {
    $missing += "tool_timeout_sec = 86400"
}
if ($missing.Count) {
    $newline = if ($configText.Contains("`r`n")) { "`r`n" } else { "`n" }
    $insertAt = $configText.IndexOf($newline, $sectionStart, [StringComparison]::Ordinal) + $newline.Length
    $timeoutConfig = ($missing -join $newline) + $newline
    $configText = $configText.Insert($insertAt, $timeoutConfig)
    [System.IO.File]::WriteAllText(
        $configPath,
        $configText,
        [System.Text.UTF8Encoding]::new($false)
    )
}

Write-Host "Registered '$serverName' with Codex."
Write-Host "Local MinerU 4.3 Standard: pdf_to_markdown and pdf_batch_to_markdown."
Write-Host "Timeout defaults: startup 30 seconds, tool call 86400 seconds."
Write-Host "Restart Codex to load the new MCP server."
