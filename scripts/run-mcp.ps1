$ErrorActionPreference = "Stop"
& "$PSScriptRoot\..\.venv-standard\Scripts\python.exe" "$PSScriptRoot\pdf_mcp_server.py"
exit $LASTEXITCODE
