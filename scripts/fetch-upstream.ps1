$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$upstream = Join-Path $root 'upstream/echo-dot-assist'
$release = 'v2026.12.03.000000-beta'
$downloads = Join-Path $root 'native/build/upstream'
$unpacked = Join-Path $downloads $release
New-Item -ItemType Directory -Force $downloads | Out-Null
$bundle = Join-Path $downloads 'hassmic-biscuit.bundle'
foreach ($suffix in @('', '.sig')) {
    $source = "https://github.com/Gamer92000/echo-dot-assist/releases/download/$release/hassmic-biscuit.bundle$suffix"
    Invoke-WebRequest -UseBasicParsing -Uri $source -OutFile "$bundle$suffix"
}
$python = Join-Path $root '.venv/Scripts/python.exe'
$tool = Join-Path $upstream 'scripts/otatool.py'
$key = Join-Path $upstream 'keys/release.pub'
& $python $tool verify $key $bundle "$bundle.sig"
if ($LASTEXITCODE) { throw 'Upstream bundle signature verification failed.' }
if (!(Test-Path -LiteralPath $unpacked)) {
    & $python $tool install $key $bundle "$bundle.sig" $unpacked
    if ($LASTEXITCODE) { throw 'Could not unpack the verified upstream bundle.' }
}
foreach ($name in @('hassmic', 'mixcap', 'mixplay', 'runas')) {
    if (!(Test-Path -LiteralPath (Join-Path $unpacked $name))) {
        throw "Expected upstream binary is missing: $name"
    }
}
Write-Host "Verified upstream binaries are available at $unpacked"
