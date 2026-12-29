$ErrorActionPreference = "Stop"
& "$PSScriptRoot\..\.venv-standard\Scripts\python.exe" -X utf8 "$PSScriptRoot\doctor.py"
exit $LASTEXITCODE
