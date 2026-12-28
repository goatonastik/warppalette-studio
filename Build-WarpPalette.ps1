param(
    [string]$Python = 'python',
    [switch]$Zip
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$previousPythonPath = $env:PYTHONPATH
try {
    $build = Join-Path $PSScriptRoot '.build'
    $depth = Join-Path $build 'depth-runtime'
    New-Item -ItemType Directory -Path $depth -Force | Out-Null
    $model = Join-Path $depth 'depth.onnx'
    $digest = 'afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c'
    if (!(Test-Path $model) -or (Get-FileHash $model).Hash -ne $digest) {
        Invoke-WebRequest 'https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model.onnx' -OutFile $model
    }
    if ((Get-FileHash $model).Hash -ne $digest) { throw 'Depth model checksum mismatch.' }
    if (!(Test-Path "$depth/onnxruntime-1.23.2.dist-info/METADATA")) {
        & $Python -m pip install --no-compile --no-deps --target $depth 'https://files.pythonhosted.org/packages/c0/b4/569d298f9fc4d286c11c45e85d9ffa9e877af12ace98af8cab52396e8f46/onnxruntime-1.23.2-cp312-cp312-win_amd64.whl#sha256=25de5214923ce941a3523739d34a520aac30f21e631de53bba9174dc9c004435'
        if ($LASTEXITCODE) { throw 'Could not install the pinned Windows Python 3.12 depth runtime.' }
    }
    $env:PYTHONPATH = "$depth;$previousPythonPath"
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
    Copy-Item -LiteralPath $model -Destination "$app/_internal/depth.onnx"
    Copy-Item 'assets/Depth-Anything-*.txt' -Destination "$app/licenses"
    foreach ($notice in 'LICENSE','ThirdPartyNotices.txt','Privacy.md') {
        Copy-Item -LiteralPath "$depth/onnxruntime/$notice" -Destination "$app/licenses/onnxruntime-$notice"
    }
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
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}
