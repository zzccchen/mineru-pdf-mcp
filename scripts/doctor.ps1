$ErrorActionPreference = "Stop"
& "$PSScriptRoot\..\.venv-standard\Scripts\python.exe" "$PSScriptRoot\doctor.py"
exit $LASTEXITCODE
