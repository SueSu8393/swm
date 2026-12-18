param(
    [int]$Port = 8000,
    [switch]$Reload,
    [switch]$Install
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if ($Install) {
    Write-Host "Installing dependencies from requirements.txt ..." -ForegroundColor Cyan
    python -m pip install -r requirements.txt
}

$arguments = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port")
if ($Reload) { $arguments += "--reload" }

Write-Host "SWM platform: http://127.0.0.1:$Port" -ForegroundColor Green
python @arguments
