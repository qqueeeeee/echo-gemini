function Add-GeminiToolPath([string]$Root) {
    $directories = @(
        (Join-Path $Root '.tools/platform-tools'),
        [Environment]::GetEnvironmentVariable('Path', 'Machine'),
        [Environment]::GetEnvironmentVariable('Path', 'User'),
        (Join-Path $env:ProgramFiles 'Git/cmd'),
        (Join-Path $env:LOCALAPPDATA 'Programs/Git/cmd'),
        (Join-Path $env:LOCALAPPDATA 'Programs/Python/Python314')
    )
    $env:Path = (($directories + $env:Path) -split ';' |
        Where-Object { $_ } | Select-Object -Unique) -join ';'
}

function Find-GeminiPython {
    foreach ($candidate in @('py', 'python')) {
        if (!(Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue)) { continue }
        $options = @()
        if ($candidate -eq 'py') { $options += '-3' }
        $version = & $candidate @options -c 'import sys; print(int(sys.version_info >= (3, 11)))' 2>$null
        if ($LASTEXITCODE -eq 0 -and $version -eq '1') {
            return ,(@($candidate) + $options)
        }
    }
}
