param([switch]$ToOneDrive)

$ErrorActionPreference = 'Stop'
$utf8 = [Text.UTF8Encoding]::new($false)
$template = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'index.html'))
$engine = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'warp.js'))
$version = [regex]::Match($engine, 'const VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"').Groups[1].Value
if (!$version) { throw 'Could not read the Warp Studio version.' }

# Keep script order and defer semantics, including when opened directly from disk.
$assetTag = '<script defer src="(?<js>[\w.-]+\.js)"></script>|<link rel="stylesheet" href="(?<css>[\w.-]+\.css)">'
$portable = [regex]::Replace($template, $assetTag, {
    param($tag)
    $scriptName = $tag.Groups['js'].Value
    $asset = if ($scriptName) { $scriptName } else { $tag.Groups['css'].Value }
    $bytes = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot $asset))
    $encoded = [Convert]::ToBase64String($bytes)
    if ($scriptName) { return '<script defer src="data:text/javascript;charset=utf-8;base64,' + $encoded + '"></script>' }
    return '<link rel="stylesheet" href="data:text/css;charset=utf-8;base64,' + $encoded + '">'
})
$iconBytes = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'warp-studio.ico'))
$iconUrl = 'data:image/vnd.microsoft.icon;base64,' + [Convert]::ToBase64String($iconBytes)
$portable = $portable.Replace('href="warp-studio.ico"', ('href="' + $iconUrl + '"'))
$portable = $portable.Replace('src="warp-studio.ico"', ('src="' + $iconUrl + '"'))
if ($portable -match '<(?:script|link|img)\b[^>]*(?:src|href)="(?!data:)') {
    throw 'A script, stylesheet, or image still needs to be embedded.'
}
$license = [Net.WebUtility]::HtmlEncode([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'ag-psd-LICENSE.txt')))
if (!$portable.Contains('</body>') -or !$portable.Contains('<title>Warp Studio</title>')) {
    throw 'The portable template needs a title and a closing body tag.'
}
$portable = $portable.Replace('<title>Warp Studio</title>', "<title>Warp Studio $version</title>")
$portable = $portable.Replace('</body>', "<template id='ag-psd-license'><pre>$license</pre></template></body>")

function Write-Release([string]$directory) {
    [void][IO.Directory]::CreateDirectory($directory)
    $target = Join-Path $directory 'Warp Studio.html'
    $temporary = Join-Path $directory ('.warp-' + [guid]::NewGuid() + '.tmp')
    try {
        [IO.File]::WriteAllText($temporary, $portable, $utf8)
        if ([IO.File]::Exists($target)) {
            [IO.File]::Replace($temporary, $target, [System.Management.Automation.Language.NullString]::Value)
        } else {
            [IO.File]::Move($temporary, $target)
        }
    } finally {
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
    Write-Output "Warp Studio $version saved to $target"
}

Write-Release (Join-Path $PSScriptRoot 'release')
if ($ToOneDrive) {
    $root = $env:OneDriveConsumer
    if (!$root) { $root = $env:OneDrive }
    if (!$root -or ![IO.Directory]::Exists($root)) {
        throw 'Start OneDrive and sign in, or copy the file from the release folder yourself.'
    }
    Write-Release (Join-Path $root 'Codex Releases\Warp Studio')
    Write-Output 'OneDrive will transfer the file when its sync client is running and connected.'
}
