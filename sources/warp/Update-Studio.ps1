param(
    [Parameter(Mandatory = $true)][ValidateSet('Warp','Palette','Combined')][string]$App,
    [Parameter(Mandatory = $true)][int]$ProcessId,
    [Parameter(Mandatory = $true)][string]$Executable,
    [Parameter(Mandatory = $true)][string]$CloseSignal,
    [switch]$KeepProject,
    [switch]$ConfirmInApp
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.IO.Compression.FileSystem

$products = @{
    Warp = @{Repo = 'goatonastik/warp-studio'; Prefix = 'Warp-Studio'; Exe = 'Warp Studio.exe'; Title = 'Warp Studio'}
    Palette = @{Repo = 'goatonastik/cell-palette-studio'; Prefix = 'CellPaletteStudio'; Exe = 'CellPaletteStudio.exe'; Title = 'Cell Palette Studio'}
    Combined = @{Prefix = 'WarpPaletteStudio'; Exe = 'WarpPaletteStudio.exe'; Title = 'WarpPalette Studio'}
}
$product = $products[$App]
$saveSession = $App -eq 'Combined' -and $KeepProject
$root = Split-Path -Parent ([IO.Path]::GetFullPath($Executable))
$work = Join-Path ([IO.Path]::GetTempPath()) ('Studio-update-' + [guid]::NewGuid())
$recovery = Join-Path $root '.studio-update-recovery'
$journal = Join-Path $recovery 'files.jsonl'
$record = [System.Collections.Generic.List[object]]::new()
$closed = $false
$committed = $false
$recovered = $true
$ownsRecovery = $false
$failed = $false
$mutex = $null
$locked = $false
$progressRunspace = $null
$progressShell = $null
$progressJob = $null
$progressState = [hashtable]::Synchronized(@{Current = $null; Stop = $false; Visible = $true})

function Start-UpdateProgress {
    $script:progressRunspace = [runspacefactory]::CreateRunspace()
    $progressRunspace.ApartmentState = 'STA'
    $progressRunspace.ThreadOptions = 'ReuseThread'
    $progressRunspace.Open()
    $script:progressShell = [powershell]::Create()
    $progressShell.Runspace = $progressRunspace
    [void]$progressShell.AddScript({
        param($state, $title)
        Add-Type -AssemblyName System.Windows.Forms
        Add-Type -AssemblyName System.Drawing
        [Windows.Forms.Application]::EnableVisualStyles()
        $form = New-Object Windows.Forms.Form
        $form.Text = "$title update"
        $form.ClientSize = New-Object Drawing.Size(420, 104)
        $form.AutoScaleMode = 'Dpi'
        $form.StartPosition = 'CenterScreen'
        $form.FormBorderStyle = 'FixedDialog'
        $form.ControlBox = $false
        $label = New-Object Windows.Forms.Label
        $label.SetBounds(16, 16, 388, 42)
        $label.Text = 'Preparing to check for updates...'
        $bar = New-Object Windows.Forms.ProgressBar
        $bar.SetBounds(16, 70, 388, 16)
        $form.Controls.AddRange(@($label, $bar))
        $timer = New-Object Windows.Forms.Timer
        $timer.Interval = 100
        $timer.Add_Tick({
            if ($state.Stop) {
                $timer.Stop()
                $form.Close()
                return
            }
            if ($state.Visible -ne $form.Visible) { $form.Visible = $state.Visible }
            $current = $state.Current
            if ($current) {
                $form.Text = "$title update - Step $($current.Step) of 7"
                $label.Text = "Step $($current.Step) of 7   $($current.Message)"
                $bar.Value = $current.Percent
            }
        })
        try {
            $timer.Start()
            [Windows.Forms.Application]::Run($form)
        } finally {
            $timer.Dispose()
            $form.Dispose()
        }
    }.ToString()).AddArgument($progressState).AddArgument($product.Title)
    $script:progressJob = $progressShell.BeginInvoke()
}

function Report-Update([int]$step, [string]$message, [int]$percent) {
    $progressState.Current = @{Step = $step; Message = $message; Percent = $percent}
    $progressState.Visible = $true
}

function Get-OneDriveRelease {
    $folders = @($env:OneDriveConsumer, $env:OneDrive, $env:OneDriveCommercial,
        (Join-Path $env:USERPROFILE 'OneDrive'))
    $directory = $folders | Where-Object { $_ } |
        ForEach-Object { Join-Path $_ 'Codex Releases\WarpPalette Studio' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Container } | Select-Object -First 1
    if (!$directory) { throw 'The WarpPalette Studio releases folder is unavailable. Check that OneDrive is running and synced.' }
    $releases = foreach ($item in (Get-ChildItem -LiteralPath $directory -File -Filter 'WarpPaletteStudio-*-Windows-x64.zip')) {
        if ($item.Name -match '^WarpPaletteStudio-([0-9]+\.[0-9]+\.[0-9]+)-Windows-x64\.zip$') {
            @{Version = [version]$Matches[1]; File = $item.FullName; Name = $item.Name}
        }
    }
    $latest = $releases | Sort-Object { $_.Version } -Descending | Select-Object -First 1
    if (!$latest) { throw 'There is no WarpPalette Studio Windows release in OneDrive.' }
    return $latest
}

function Tell([string]$message, [bool]$errorMessage = $false) {
    $progressState.Visible = $false
    $icon = if ($errorMessage) {'Error'} else {'Information'}
    [void][Windows.Forms.MessageBox]::Show($message, $product.Title, 'OK', $icon)
}

function Get-GitHubToken {
    $gh = Get-Command gh.exe -ErrorAction SilentlyContinue
    if ($gh) {
        $token = (& $gh.Source auth token --hostname github.com 2>$null | Out-String).Trim()
        if ($LASTEXITCODE -eq 0 -and $token) { return $token }
    }
    $git = Get-Command git.exe -ErrorAction SilentlyContinue
    if ($git) {
        $env:GIT_TERMINAL_PROMPT = '0'
        $env:GCM_INTERACTIVE = 'Never'
        $inputText = "protocol=https" + [Environment]::NewLine + "host=github.com" +
            [Environment]::NewLine + [Environment]::NewLine
        $credentials = $inputText | & $git.Source credential fill 2>$null | Out-String
        $token = [regex]::Match($credentials, '(?m)^password=([^\r\n]+)').Groups[1].Value
        if ($token) { return $token }
    }
    throw 'Sign in to GitHub CLI or Git Credential Manager with access to the private release, then try again.'
}

function Assert-NoLinks([string]$path, [string]$stop) {
    while ($path -and $path -ne $stop) {
        if (Test-Path -LiteralPath $path) {
            $item = Get-Item -LiteralPath $path -Force
            if ($item.LinkType) { throw "A shortcut or redirected path blocks this update: $path" }
        }
        $parent = Split-Path -Parent $path
        if (!$parent -or $parent -eq $path) { break }
        $path = $parent
    }
}

function Copy-WithRetry([string]$source, [string]$destination, [bool]$overwrite) {
    for ($attempt = 0; $attempt -lt 10; $attempt++) {
        try { [IO.File]::Copy($source, $destination, $overwrite); return }
        catch [IO.IOException] {
            if ($attempt -eq 9) { throw }
            Start-Sleep -Milliseconds 500
        }
    }
}

function Get-PackageSha256([string]$path) {
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($path)
    try {
        return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '')
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}

try {
    $current = Get-Item -LiteralPath $Executable
    if ($current.Name -ne $product.Exe) { throw 'The desktop executable name does not match the updater.' }
    $process = Get-Process -Id $ProcessId
    if ($process.Path -ne $current.FullName) { throw 'The running app does not match the update target.' }
    $signalPath = [IO.Path]::GetFullPath($CloseSignal)
    if ((Split-Path -Parent $signalPath) -ne [IO.Path]::GetTempPath().TrimEnd('\') -or
        (Split-Path -Leaf $signalPath) -notmatch '^Studio-close-[0-9a-f]{32}\.signal$') {
        throw 'The app close signal has an invalid location.'
    }
    $hasher = [Security.Cryptography.SHA256]::Create()
    try {
        $fingerprint = [BitConverter]::ToString($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($root.ToUpperInvariant())))
    } finally { $hasher.Dispose() }
    $mutex = [Threading.Mutex]::new($false, 'Local\StudioUpdate-' + $fingerprint)
    try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'An update is already running for this app folder.' }
    if ([IO.Directory]::Exists($recovery)) {
        throw "An earlier update was interrupted. Its backups and file journal are in $recovery."
    }
    $local = [version]$current.VersionInfo.ProductVersion
    Report-Update 1 'Checking for a newer version...' 5
    try { Start-UpdateProgress } catch { Write-Warning "Could not open update progress: $($_.Exception.Message)" }
    if ($App -eq 'Combined') {
        $localRelease = Get-OneDriveRelease
        $remote = $localRelease.Version.ToString()
    } else {
        $token = Get-GitHubToken
        $headers = @{Authorization = "Bearer $token"; Accept = 'application/vnd.github+json'}
        $api = 'https://api.github.com/repos/' + $product.Repo
        $release = Invoke-RestMethod -Uri "$api/releases/latest" -Headers $headers -TimeoutSec 30
        if ($release.tag_name -notmatch '^v([0-9]+\.[0-9]+\.[0-9]+)$') { throw 'The release has an unexpected version tag.' }
        $remote = $Matches[1]
    }
    if ([version]$remote -le $local) { Tell "You're up to date ($local)."; exit 0 }

    $name = "$($product.Prefix)-$remote-Windows-x64.zip"
    [void][IO.Directory]::CreateDirectory($work)
    $zip = Join-Path $work $name
    if ($App -eq 'Combined') {
        $checksum = $localRelease.File + '.sha256'
        if (Test-Path -LiteralPath $checksum -PathType Leaf) {
            if ((Get-Item -LiteralPath $checksum).Length -le 256) {
                $expected = ([string](Get-Content -Raw -LiteralPath $checksum)).Trim()
            }
        }
        if ($expected -notmatch '^[0-9a-fA-F]{64}$') {
            throw "Version $remote is missing its OneDrive checksum. Wait for OneDrive to finish syncing and try again."
        }
        Report-Update 2 "Copying version $remote from OneDrive..." 20
        [IO.File]::Copy($localRelease.File, $zip)
    } else {
        $asset = $release.assets | Where-Object { $_.name -eq $name -and $_.state -eq 'uploaded' } | Select-Object -First 1
        if (!$asset -or $asset.digest -notmatch '^sha256:([0-9a-f]{64})$') {
            throw 'The latest release has no verified Windows x64 package.'
        }
        $expected = $Matches[1]
        Report-Update 2 "Downloading version $remote from GitHub..." 20
        $downloadHeaders = @{Authorization = "Bearer $token"; Accept = 'application/octet-stream'}
        Invoke-WebRequest -UseBasicParsing -Uri "$api/releases/assets/$($asset.id)" -Headers $downloadHeaders -OutFile $zip -TimeoutSec 240
    }
    Report-Update 3 'Verifying and preparing the update...' 35
    if ((Get-PackageSha256 $zip) -ne $expected) { throw 'The package checksum differs from the release checksum.' }

    $expanded = Join-Path $work 'expanded'
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $expanded)
    $payload = $expanded
    if ($App -eq 'Warp' -and !(Test-Path -LiteralPath (Join-Path $payload $product.Exe) -PathType Leaf)) {
        $payload = Join-Path $expanded "$($product.Prefix)-$remote-Windows-x64"
    }
    $exe = Get-Item -LiteralPath (Join-Path $payload $product.Exe)
    if ($exe.VersionInfo.ProductVersion -ne $remote) { throw 'The downloaded executable has the wrong version.' }
    # Update the executable last so a partial transfer cannot advertise the new version.
    $packageFiles = @(Get-ChildItem -LiteralPath $payload -Recurse -File |
        Sort-Object { $_.FullName -eq $exe.FullName })
    $backup = Join-Path $recovery 'backup'
    foreach ($file in $packageFiles) {
        $relative = $file.FullName.Substring($payload.Length + 1)
        $destination = Join-Path $root $relative
        Assert-NoLinks $destination $root
        if (Test-Path -LiteralPath $destination -PathType Container) { throw "A folder blocks this update: $destination" }
    }

    Report-Update 4 'Waiting for your confirmation...' 50
    $progressState.Visible = $false
    $saveNote = 'Save your work before updating.'
    if ($saveSession) { $saveNote = 'Your current project will be saved temporarily and restored when the app reopens.' }
    $message = "Step 4 of 7. Version $remote is ready. $saveNote Close $($product.Title), install the update, and reopen it?"
    if ($App -eq 'Combined' -and $ConfirmInApp) {
        $promptPath = $signalPath + '.prompt'
        $replyPath = $signalPath + '.reply'
        $promptTemporary = $promptPath + '.tmp'
        [IO.File]::WriteAllText($promptTemporary, $message)
        [IO.File]::Move($promptTemporary, $promptPath)
        $deadline = [DateTime]::UtcNow.AddMinutes(10)
        while (![IO.File]::Exists($replyPath)) {
            if ($process.HasExited -or [DateTime]::UtcNow -ge $deadline) { exit 0 }
            Start-Sleep -Milliseconds 150
        }
        $reply = [IO.File]::ReadAllText($replyPath)
    } else {
        $reply = [Windows.Forms.MessageBox]::Show($message, $product.Title, 'OKCancel', 'Question')
    }
    if ($reply -ne 'OK') { exit 0 }
    if (Get-Process -Name $process.ProcessName -ErrorAction SilentlyContinue |
        Where-Object { $_.Id -ne $ProcessId -and $_.Path -eq $current.FullName }) {
        throw 'Close the other window of this app before updating.'
    }
    [void][IO.Directory]::CreateDirectory($backup)
    $ownsRecovery = $true
    if ($saveSession) {
        Report-Update 5 'Saving a recovery copy of the current project and closing...' 60
    } else {
        Report-Update 5 "Waiting for $($product.Title) to close..." 60
    }
    $process.Refresh()
    if (!$process.HasExited) {
        $closeMinutes = if ($saveSession) { 10 } else { 2 }
        $deadline = [DateTime]::UtcNow.AddMinutes($closeMinutes)
        [IO.File]::WriteAllText($signalPath, '')
        while (!$process.WaitForExit(500)) {
            if (![IO.File]::Exists($signalPath)) { exit 0 }
            if ([DateTime]::UtcNow -ge $deadline) { throw 'The app did not close in time. The update was canceled.' }
        }
    }
    $closed = $true
    $installedCount = 0
    foreach ($file in $packageFiles) {
        if ($installedCount -eq 0 -or $installedCount % 16 -eq 0) {
            $installPercent = 65 + [int](30 * $installedCount / $packageFiles.Count)
            Report-Update 6 "Installing files ($installedCount of $($packageFiles.Count))..." $installPercent
        }
        $relative = $file.FullName.Substring($payload.Length + 1)
        $destination = Join-Path $root $relative
        Assert-NoLinks $destination $root
        $oldFile = $null
        if ([IO.File]::Exists($destination)) {
            $oldFile = Join-Path $backup $relative
            [void][IO.Directory]::CreateDirectory((Split-Path -Parent $oldFile))
            Copy-WithRetry $destination $oldFile $true
        }
        $change = @{Destination = $destination; Backup = $oldFile}
        [IO.File]::AppendAllText($journal, (ConvertTo-Json $change -Compress) + [Environment]::NewLine)
        $record.Add($change)
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $destination))
        Copy-WithRetry $file.FullName $destination $true
        $installedCount++
    }
    if ((Get-Item -LiteralPath $Executable).VersionInfo.ProductVersion -ne $remote) {
        throw 'The installed executable failed its version check.'
    }
    Report-Update 7 "Restarting $($product.Title)..." 100
    Start-Process -FilePath $Executable -WorkingDirectory $root
    $committed = $true
} catch {
    $failed = $true
    $message = $_.Exception.Message
    $recovered = $true
    if ($record.Count) { Report-Update 6 'Restoring the previous installation...' 65 }
    for ($index = $record.Count - 1; $index -ge 0; $index--) {
        $change = $record[$index]
        try {
            if ($change.Backup) { Copy-WithRetry $change.Backup $change.Destination $true }
            elseif ([IO.File]::Exists($change.Destination)) { [IO.File]::Delete($change.Destination) }
        } catch { $recovered = $false }
    }
    if ($closed -and $recovered) {
        try { Start-Process -FilePath $Executable -WorkingDirectory $root } catch {}
    }
    if (!$recovered) { $message += " The backup is in $recovery." }
    Tell $message $true
} finally {
    $progressState.Stop = $true
    if (!$progressJob -or $progressJob.AsyncWaitHandle.WaitOne(2000)) {
        if ($progressJob) {
            try { [void]$progressShell.EndInvoke($progressJob) } catch {}
        }
        if ($progressShell) { $progressShell.Dispose() }
        if ($progressRunspace) { $progressRunspace.Dispose() }
    }
    if ($signalPath -and [IO.File]::Exists($signalPath) -and $locked) {
        try { [IO.File]::Delete($signalPath) } catch {}
    }
    foreach ($path in @($promptTemporary, $promptPath, $replyPath)) {
        if ($path) { try { [IO.File]::Delete($path) } catch {} }
    }
    if ($ownsRecovery -and ($committed -or $recovered)) {
        $verifiedRecovery = [IO.Path]::GetFullPath($recovery)
        if ($verifiedRecovery -eq (Join-Path ([IO.Path]::GetFullPath($root)) '.studio-update-recovery')) {
            try { [IO.Directory]::Delete($verifiedRecovery, $true) } catch {}
        }
    }
    if ([IO.Directory]::Exists($work)) {
        $verifiedWork = [IO.Path]::GetFullPath($work)
        $tempRoot = [IO.Path]::GetTempPath().TrimEnd('\') + '\'
        if ($verifiedWork.StartsWith($tempRoot + 'Studio-update-', [StringComparison]::OrdinalIgnoreCase)) {
            try { [IO.Directory]::Delete($verifiedWork, $true) } catch {}
        }
    }
    if ($mutex) {
        if ($locked) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}
if ($failed) { exit 1 }
