# Build standalone Windows x64 olx-ua-parser.exe natively on Windows
$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $ProjectDir
try {
    python -m venv .venv-build
    .\.venv-build\Scripts\python.exe -m pip install --upgrade pip
    .\.venv-build\Scripts\python.exe -m pip install pyinstaller .
    .\.venv-build\Scripts\pyinstaller.exe --clean --noconfirm olx-ua-parser.spec
    Write-Host "Built: $ProjectDir\dist\olx-ua-parser.exe" -ForegroundColor Green
}
finally {
    Pop-Location
}
