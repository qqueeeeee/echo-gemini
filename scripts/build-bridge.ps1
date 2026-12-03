$ErrorActionPreference = 'Stop'
$sdk = $env:ANDROID_HOME
if (!$sdk) { $sdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
$tools = Join-Path $sdk 'build-tools\36.0.0'
$platform = Join-Path $sdk 'platforms\android-37.0\android.jar'

function Invoke-BuildTool($Exe, $Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE) { throw "Build command failed: $Exe" }
}

Push-Location (Join-Path (Split-Path -Parent $PSScriptRoot) 'native')
try {
    New-Item -ItemType Directory -Force build\classes, build\dex | Out-Null
    Invoke-BuildTool javac @('--release', '8', '-classpath', $platform, '-d', 'build/classes', 'BridgeService.java')
    Invoke-BuildTool jar @('cf', 'build/classes.jar', '-C', 'build/classes', '.')
    Invoke-BuildTool (Join-Path $tools 'd8.bat') @('--lib', $platform, '--min-api', '23', '--output', 'build/dex', 'build/classes.jar')
    Invoke-BuildTool (Join-Path $tools 'aapt.exe') @('package', '-f', '-M', 'AndroidManifest.xml', '-I', $platform, '-F', 'build/unsigned.apk')
    Push-Location build\dex
    try {
        Invoke-BuildTool (Join-Path $tools 'aapt.exe') @('add', '../unsigned.apk', 'classes.dex')
    } finally {
        Pop-Location
    }
    Invoke-BuildTool (Join-Path $tools 'zipalign.exe') @('-f', '4', 'build/unsigned.apk', 'build/aligned.apk')
    if (!(Test-Path build\bridge-debug.jks)) {
        Invoke-BuildTool keytool @('-genkeypair', '-keystore', 'build/bridge-debug.jks', '-storepass', 'android', '-keypass', 'android', '-alias', 'bridge-debug', '-keyalg', 'RSA', '-keysize', '2048', '-validity', '3650', '-dname', 'CN=Gemini Echo Local Debug')
    }
    Invoke-BuildTool (Join-Path $tools 'apksigner.bat') @('sign', '--ks', 'build/bridge-debug.jks', '--ks-pass', 'pass:android', '--out', 'build/gemini-echo-bridge.apk', 'build/aligned.apk')
    Invoke-BuildTool (Join-Path $tools 'apksigner.bat') @('verify', '--verbose', 'build/gemini-echo-bridge.apk')
} finally {
    Pop-Location
}
