param(
    [string]$Python = 'python',
    [switch]$Zip
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $build = Join-Path $PSScriptRoot '.build'
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $build 'cache'
    $dist = Join-Path $build 'dist'
    & $Python -c 'from PySide6 import QtWebChannel, QtWebEngineCore, QtWebEngineWidgets'
    if ($LASTEXITCODE -ne 0) {
        throw 'Use a Python environment with matching PySide6 Essentials and Addons installed together.'
    }

    & $Python -m PyInstaller --noconfirm --workpath (Join-Path $build 'pyinstaller') --distpath $dist WarpPalette.spec
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }

    $app = Join-Path $dist 'WarpPaletteStudio'
    $webRuntime = @(
        'PySide6/QtWebChannel.pyd'
        'PySide6/QtWebEngineCore.pyd'
        'PySide6/QtWebEngineWidgets.pyd'
        'PySide6/QtWebEngineProcess.exe'
        'Qt6WebChannel.dll'
        'Qt6WebEngineCore.dll'
        'Qt6WebEngineWidgets.dll'
        'PySide6/resources/icudtl.dat'
        'PySide6/resources/qtwebengine_resources.pak'
        'PySide6/translations/qtwebengine_locales/en-US.pak'
    )
    foreach ($file in $webRuntime) {
        if (!(Test-Path -LiteralPath (Join-Path $app "_internal/$file") -PathType Leaf)) {
            throw "PyInstaller omitted $file. Check for conflicting PySide6 installations on the Python search path."
        }
    }
    foreach ($file in @('THIRD-PARTY.md', 'licenses')) {
        Copy-Item -LiteralPath (Join-Path 'sources/palette' $file) -Destination $app -Recurse -Force
    }
    Copy-Item -LiteralPath 'PROTOTYPE.md' -Destination (Join-Path $app 'README.md') -Force
    Copy-Item -LiteralPath 'sources/warp/Update-Studio.ps1' -Destination $app -Force
    if ($Zip) {
        $version = (Get-Item -LiteralPath (Join-Path $app 'WarpPaletteStudio.exe')).VersionInfo.ProductVersion
        if (!$version) { throw 'The built executable has no product version.' }
        $archive = Join-Path $dist "WarpPaletteStudio-$version-Windows-x64.zip"
        $staged = Join-Path $dist ([Guid]::NewGuid().ToString('N') + '.zip')
        try {
            [IO.Compression.ZipFile]::CreateFromDirectory($app, $staged, [IO.Compression.CompressionLevel]::Optimal, $false)
            if ([IO.File]::Exists($archive)) {
                [IO.File]::Replace($staged, $archive, [System.Management.Automation.Language.NullString]::Value)
            } else {
                [IO.File]::Move($staged, $archive)
            }
        } finally {
            if ([IO.File]::Exists($staged)) { [IO.File]::Delete($staged) }
        }
        $checksum = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
        [IO.File]::WriteAllText($archive + '.sha256', $checksum + [Environment]::NewLine)
        Write-Output $archive
    }
} finally {
    Pop-Location
}
