param([string]$Python = 'python', [switch]$Zip)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build/pyinstaller-cache'
& '.\build-native.cmd'
if ($LASTEXITCODE -ne 0) { throw 'Could not build the x64 diffusion library.' }
& $Python -m PyInstaller --noconfirm --clean studio.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
$target = Join-Path $PSScriptRoot 'dist/CellPaletteStudio'
foreach ($item in @('README.md', 'USER-GUIDE.md', 'THIRD-PARTY.md', 'Update-Studio.ps1', 'examples', 'licenses')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item) -Destination $target -Recurse -Force
}
if ($Zip) {
    $entries = @(Get-ChildItem -LiteralPath $target -Force -Name)
    $version = (Get-Item -LiteralPath (Join-Path $target 'CellPaletteStudio.exe')).VersionInfo.ProductVersion
    & tar.exe -a -c -f "dist/CellPaletteStudio-$version-Windows-x64.zip" -C $target -- @entries
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the portable ZIP.' }
}
