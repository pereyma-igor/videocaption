$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

. .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pyinstaller --noconfirm VideoCaption.spec

Write-Host ""
Write-Host "Build completed:"
Write-Host "dist\VideoCaption\VideoCaption.exe"
