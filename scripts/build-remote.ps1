param([string]$Go = 'go')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:GOOS = 'linux'
$env:GOARCH = 'arm'
$env:GOARM = '7'
$env:CGO_ENABLED = '0'
$build = Join-Path $root 'native/build'
New-Item -ItemType Directory -Force $build | Out-Null
& $Go build -trimpath -ldflags '-s -w' -o (Join-Path $build 'gemini-echo-tunnel') (Join-Path $root 'native/remote-tunnel.go')
if ($LASTEXITCODE) { throw 'ARMv7 tunnel build failed.' }
