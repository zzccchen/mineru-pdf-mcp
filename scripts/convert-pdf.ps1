[CmdletBinding(DefaultParameterSetName = "Convert")]
param(
    [Parameter(Mandatory, ParameterSetName = "Convert")][string[]]$InputPdf,
    [Parameter(ParameterSetName = "Convert")][string]$OutputDirectory,
    [Parameter(Mandatory, ParameterSetName = "Release")][switch]$Release
)
$ErrorActionPreference = "Stop"
$arguments = @("$PSScriptRoot\convert_pdf.py")
if ($Release) {
    $arguments += "--release"
} else {
    $arguments += "--input"
    $arguments += $InputPdf
    if ($OutputDirectory) { $arguments += @("--output-dir", $OutputDirectory) }
}
& "$PSScriptRoot\..\.venv-standard\Scripts\python.exe" -X utf8 @arguments
exit $LASTEXITCODE
