param([Parameter(Mandatory)][string]$Serial)
$ErrorActionPreference = 'Stop'
$reference = Join-Path (Split-Path -Parent $PSScriptRoot) 'upstream/echo-dot-assist/devices/biscuit/probe.md5'
$build = adb -s $Serial shell getprop ro.build.display.id
if ($LASTEXITCODE) { throw 'Could not read firmware build.' }
Write-Host "Device firmware $build, upstream reference NS65741 build 8146"
$paths = Get-Content -LiteralPath $reference | ForEach-Object {
    $fields = $_ -split '\s+'
    [pscustomobject]@{ Expected = $fields[0]; Path = "/system/$($fields[1])" }
}
foreach ($entry in $paths) {
    $output = adb -s $Serial shell md5sum $entry.Path
    if ($LASTEXITCODE -or $output -notmatch '^([0-9a-f]{32})\s+') {
        throw "Could not hash $($entry.Path)"
    }
    $actual = $Matches[1]
    [pscustomobject]@{
        Path = $entry.Path
        Match = $actual -eq $entry.Expected
        Actual = $actual
        Reference = $entry.Expected
    }
}
