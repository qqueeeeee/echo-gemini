$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/windows-path.ps1')
Add-GeminiToolPath -Root $PSScriptRoot

function Install-WithWinget([string]$Id) {
    if (!(Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'Install or enable App Installer (Winget), then rerun this script.'
    }
    & winget install --id $Id --exact --source winget --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE) { throw "Winget could not install $Id." }
    Add-GeminiToolPath -Root $PSScriptRoot
}

if (!(Find-GeminiPython)) { Install-WithWinget 'Python.Python.3.14' }
if (!(Get-Command git -CommandType Application -ErrorAction SilentlyContinue)) {
    Install-WithWinget 'Git.Git'
}
if (!(Get-Command adb -CommandType Application -ErrorAction SilentlyContinue)) {
    $toolsDirectory = Join-Path $PSScriptRoot '.tools'
    New-Item -ItemType Directory -Force $toolsDirectory | Out-Null
    $archive = Join-Path $toolsDirectory 'platform-tools-windows.zip'
    try {
        Invoke-WebRequest -UseBasicParsing -Uri 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile $archive
        Expand-Archive -LiteralPath $archive -DestinationPath $toolsDirectory -Force
    } finally {
        if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
    }
}

Add-GeminiToolPath -Root $PSScriptRoot
if (!(Find-GeminiPython) -or !(Get-Command git -ErrorAction SilentlyContinue) -or
    !(Get-Command adb -ErrorAction SilentlyContinue)) {
    throw 'A required tool is still unavailable. Open a new PowerShell window and rerun setup.'
}
Write-Host 'Setup complete. Connect the Echo and run run-windows.ps1.'
