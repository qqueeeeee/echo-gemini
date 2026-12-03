param(
    [Parameter(Mandatory)][string]$Serial,
    [Parameter(Mandatory)][string]$Config
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $root 'native/build'
$upstream = Join-Path $build 'upstream/v2026.12.03.000000-beta'
$target = '/data/local/tmp/gemini-echo-remote'

function Invoke-Adb {
    & adb -s $Serial @args
    if ($LASTEXITCODE) { throw "ADB command failed ($LASTEXITCODE)." }
}

$device = Invoke-Adb shell getprop ro.product.device
if ("$device".Trim() -ne 'biscuit_puffin') { throw 'Expected a Biscuit Echo Dot.' }
$configPath = (Resolve-Path -LiteralPath $Config).Path
$payloads = @{
    'hassmic' = Join-Path $upstream 'hassmic'
    'runas' = Join-Path $upstream 'runas'
    'gemini-echo-tunnel' = Join-Path $build 'gemini-echo-tunnel'
    'remote-session.sh' = Join-Path $root 'native/remote-session.sh'
}
foreach ($path in $payloads.Values) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing build artifact $path." }
}
Invoke-Adb shell mkdir $target
Invoke-Adb shell chmod 711 $target
Invoke-Adb shell mkdir "$target/state" "$target/secrets"
Invoke-Adb shell chmod 700 "$target/secrets"
Invoke-Adb shell chown 5100:2901 "$target/state"
foreach ($file in $payloads.GetEnumerator()) {
    Invoke-Adb push $file.Value "$target/$($file.Key)"
    Invoke-Adb shell chmod 755 "$target/$($file.Key)"
}
Invoke-Adb push $configPath "$target/secrets/tunnel.json"
Invoke-Adb shell chmod 600 "$target/secrets/tunnel.json"
Write-Host 'Remote binaries staged. The Echo is still running stock Alexa.'
