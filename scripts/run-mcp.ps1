$ErrorActionPreference = "Stop"
& "$PSScriptRoot\..\.venv-standard\Scripts\python.exe" -X utf8 "$PSScriptRoot\pdf_mcp_server.py"
exit $LASTEXITCODE
