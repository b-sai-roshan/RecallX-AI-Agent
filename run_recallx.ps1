$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot
if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
}
if (Test-Path ".venv\Scripts\python.exe") {
    & ".venv\Scripts\python.exe" main.py
} else {
    python main.py
}
