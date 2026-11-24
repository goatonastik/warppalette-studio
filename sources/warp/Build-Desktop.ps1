param([Parameter(Mandatory = $true)][string]$WebView2Sdk)

$ErrorActionPreference = 'Stop'
$engine = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'warp.js'))
$version = [regex]::Match($engine, 'const VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"').Groups[1].Value
if (!$version) { throw 'Could not read the Warp Studio version.' }

$sdk = (Resolve-Path -LiteralPath $WebView2Sdk).Path
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$core = Join-Path $sdk 'lib\net462\Microsoft.Web.WebView2.Core.dll'
$forms = Join-Path $sdk 'lib\net462\Microsoft.Web.WebView2.WinForms.dll'
$release = Join-Path $PSScriptRoot 'release'
$name = "Warp-Studio-$version-Windows-x64"
$bundle = Join-Path $release $name
$assets = Join-Path $bundle 'app'
[void][IO.Directory]::CreateDirectory($assets)

& (Join-Path $PSScriptRoot 'Build-Portable.ps1')
Copy-Item -LiteralPath (Join-Path $release 'Warp Studio.html') -Destination (Join-Path $assets 'index.html') -Force

$assemblyInfo = Join-Path $release 'WarpDesktop.AssemblyInfo.cs'
$source = @"
using System.Reflection;
[assembly: AssemblyTitle("Warp Studio")]
[assembly: AssemblyProduct("Warp Studio")]
[assembly: AssemblyVersion("$version.0")]
[assembly: AssemblyFileVersion("$version.0")]
[assembly: AssemblyInformationalVersion("$version")]
"@
[IO.File]::WriteAllText($assemblyInfo, $source)
$exe = Join-Path $bundle 'Warp Studio.exe'
$program = Join-Path $PSScriptRoot 'desktop\Program.cs'
$recentProjects = Join-Path $PSScriptRoot 'desktop\RecentProjects.cs'
$manifest = Join-Path $PSScriptRoot 'desktop\app.manifest'
$icon = Join-Path $PSScriptRoot 'warp-studio.ico'
& (Join-Path $framework 'csc.exe') /nologo /target:winexe /platform:x64 /optimize+ "/win32manifest:$manifest" "/win32icon:$icon" "/out:$exe" "/r:$core" "/r:$forms" /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll $program $recentProjects $assemblyInfo
if ($LASTEXITCODE -ne 0) { throw 'Windows desktop compilation failed.' }

Copy-Item -LiteralPath $core,$forms,(Join-Path $sdk 'runtimes\win-x64\native\WebView2Loader.dll') -Destination $bundle -Force
Copy-Item -LiteralPath (Join-Path $sdk 'LICENSE.txt') -Destination (Join-Path $bundle 'WebView2-LICENSE.txt') -Force
Copy-Item -LiteralPath (Join-Path $sdk 'NOTICE.txt') -Destination (Join-Path $bundle 'WebView2-NOTICE.txt') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Update-Studio.ps1') -Destination $bundle -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'README.md') -Destination $bundle -Force
$files = @(Get-ChildItem -LiteralPath $bundle | ForEach-Object FullName)
Compress-Archive -LiteralPath $files -DestinationPath (Join-Path $release "$name.zip") -Force
