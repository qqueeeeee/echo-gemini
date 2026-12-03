$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (!(Test-Path .venv\Scripts\python.exe)) {
        py -3 -m venv .venv
        if ($LASTEXITCODE) { throw 'Could not create the virtual environment.' }
    }
    & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
    if (!(Test-Path .env)) { Copy-Item .env.example .env }
} finally {
    Pop-Location
}
