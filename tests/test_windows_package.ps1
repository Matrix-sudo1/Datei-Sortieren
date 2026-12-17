# Only run on a disposable GitHub-hosted Windows runner.
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'This installation test requires a disposable GitHub-hosted Windows runner.'
}
$version = python -c "from appinfo import VERSION; print(VERSION)"
$package = "dist\Datei-Sortierer-$version"
$target = Join-Path $env:RUNNER_TEMP 'Sortierer Test'
$installed = Join-Path $target 'Datei-Sortierer.exe'
$prefs = Join-Path $env:LOCALAPPDATA 'Datei-Sortierer\config.txt'
$quiet = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')

function Invoke-PackageCheck([string]$File, [string[]]$Arguments) {
    Write-Host "Testing $File"
    $process = Start-Process -FilePath $File -ArgumentList $Arguments -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0) {
        Get-ChildItem -LiteralPath $env:TEMP -Filter 'sortierer-test-*.log' | Get-Content
        throw "$File failed with exit code $($process.ExitCode)"
    }
}

$info = (Get-Item -LiteralPath "$package.exe").VersionInfo
if ($info.ProductVersion -ne $version) { throw "Wrong product version $($info.ProductVersion)" }
Invoke-PackageCheck "$package.exe" @('--self-test')
if (-not (Test-Path -LiteralPath $prefs)) { throw 'No persistent configuration' }
$hash = (Get-FileHash -LiteralPath $prefs).Hash
Invoke-PackageCheck "$package-Setup.exe" ($quiet + ('/DIR="' + $target + '"'))
try {
    if ((Get-FileHash -LiteralPath $installed).Hash -ne (Get-FileHash -LiteralPath "$package.exe").Hash) {
        throw 'Installed binary differs from portable build'
    }
    Invoke-PackageCheck $installed @('--self-test')
} finally {
    Invoke-PackageCheck (Join-Path $target 'unins000.exe') $quiet
}
if (Test-Path -LiteralPath $installed) { throw 'Removal failed' }
if ((Get-FileHash -LiteralPath $prefs).Hash -ne $hash) { throw 'User configuration changed' }
Write-Host 'Both packages passed, uninstalled cleanly and kept user settings.'
