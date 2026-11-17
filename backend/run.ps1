# Start the EchoVision API on http://127.0.0.1:8000
# Usage (PowerShell, from anywhere):  .\backend\run.ps1
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
