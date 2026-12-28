# Hailstone Windows Installer & Shortcut Builder (The Right Thing Studio)
param(
    [switch]$Bundle
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required. Install from https://docs.astral.sh/uv/"
}

if (-not (Test-Path ".venv")) {
    uv venv --python 3.12 .venv
}

uv pip install -r requirements.txt
if ($Bundle) {
    uv pip install pyinstaller
}

& .\.venv\Scripts\python.exe scripts\generate_assets.py
if ($Bundle) {
    & .\.venv\Scripts\python.exe scripts\build_windows.py --bundle
} else {
    & .\.venv\Scripts\python.exe scripts\build_windows.py
}

Write-Host "`nHailstone is ready! Launch from Desktop or Start Menu." -ForegroundColor Cyan
