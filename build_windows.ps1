# Run from a Python environment with requirements-windows.txt and Inno Setup 6.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $version = python -c "from appinfo import VERSION; print(VERSION)"
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw 'Version unavailable' }
    $name = "Datei-Sortierer-$version"
    $compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $iscc = if ($compiler) { $compiler.Source } else { Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe' }
    if (-not (Test-Path -LiteralPath $iscc)) { throw 'Install Inno Setup 6 or add ISCC.exe to PATH.' }

    New-Item -ItemType Directory -Force -Path 'build' | Out-Null
    $numbers = $version.Replace('.', ', ') + ', 0'
    $metadata = @"
VSVersionInfo(
    ffi=FixedFileInfo(filevers=($numbers), prodvers=($numbers),
                      mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable('040704B0', [
            StringStruct('FileDescription', 'Datei-Sortierer'),
            StringStruct('FileVersion', '$version'),
            StringStruct('ProductName', 'Datei-Sortierer'),
            StringStruct('ProductVersion', '$version'),
            StringStruct('OriginalFilename', '$name.exe')
        ])]),
        VarFileInfo([VarStruct('Translation', [1031, 1200])])
    ])
"@
    $metadata | Set-Content -LiteralPath 'build\version.txt' -Encoding ascii

    $options = @(
        '--noconfirm', '--clean', '--onefile', '--windowed', '--noupx',
        '--name', $name, '--specpath', 'build', '--collect-all', 'tkinterdnd2',
        '--version-file', "$PSScriptRoot\build\version.txt",
        '--add-data', "$PSScriptRoot\config.txt:.",
        '--add-data', "$PSScriptRoot\ignore.txt:.",
        '--add-data', "$PSScriptRoot\profile:profile",
        'gui.py'
    )
    python -m PyInstaller @options
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
    & $iscc "/DMyAppVersion=$version" 'setup.iss'
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed' }

    $packages = @("dist\$name.exe", "dist\$name-Setup.exe")
    $packages | ForEach-Object {
        $hash = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $(Split-Path -Leaf $_)"
    } | Set-Content -LiteralPath 'dist\SHA256SUMS.txt' -Encoding ascii
    Copy-Item -LiteralPath 'KURZSTART.txt' -Destination 'dist\KURZSTART.txt' -Force
    Get-Content -LiteralPath 'dist\SHA256SUMS.txt'
} finally {
    Pop-Location
}
