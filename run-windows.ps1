param(
    [string]$Serial,
    [switch]$VerifyOnly
)
$ErrorActionPreference = 'Stop'
$bootstrap = Join-Path $PSScriptRoot 'scripts/launch.py'
$arguments = @($bootstrap)
if ($Serial) { $arguments += @('--serial', $Serial) }
if ($VerifyOnly) { $arguments += '--verify-only' }
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 @arguments
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    & python @arguments
} else {
    throw 'Install Python 3.11 or newer and retry.'
}
exit $LASTEXITCODE
