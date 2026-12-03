param(
    [string]$Serial,
    [switch]$VerifyOnly
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts/windows-path.ps1')
Add-GeminiToolPath -Root $PSScriptRoot
$bootstrap = Join-Path $PSScriptRoot 'scripts/launch.py'
$arguments = @($bootstrap)
if ($Serial) { $arguments += @('--serial', $Serial) }
if ($VerifyOnly) { $arguments += '--verify-only' }
$python = Find-GeminiPython
if (!$python) { throw 'Run setup-windows.ps1 to install Python.' }
$executable = $python[0]
$prefix = @($python | Select-Object -Skip 1)
& $executable @prefix @arguments
exit $LASTEXITCODE
