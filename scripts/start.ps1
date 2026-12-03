param(
    [string]$Serial,
    [switch]$VerifyOnly,
    [switch]$Duplex
)
$ErrorActionPreference = 'Stop'
if (!$Serial) {
    $devices = @(adb devices | ForEach-Object {
        if ($_ -match '^(\S+)\s+device$') { $Matches[1] }
    })
    if ($LASTEXITCODE) { throw 'ADB failed. Check Android platform-tools.' }
    if ($devices.Count -ne 1) { throw 'Connect one Echo by USB or specify -Serial.' }
    $Serial = $devices[0]
}
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (!(Test-Path .venv\Scripts\python.exe)) { throw 'Run scripts/setup.ps1 first.' }
    $arguments = @('-u', '-m', 'scripts.echo-session', $Serial)
    if ($VerifyOnly) { $arguments += '--verify-only' }
    if ($Duplex) { $arguments += '--duplex' }
    & .\.venv\Scripts\python.exe @arguments
    if ($LASTEXITCODE) { throw 'Gemini Echo session failed.' }
} finally {
    Pop-Location
}
