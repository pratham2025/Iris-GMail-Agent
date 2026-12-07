param(
    [switch]$StartNow
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$VenvPythonW = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
$IconPath = Join-Path $ProjectRoot "data\iris.ico"
$TaskName = "IrisEmailAgent"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found at $VenvPython. Run pip install -e '.[dev]' first."
}

$LauncherExe = if (Test-Path $VenvPythonW) { $VenvPythonW } else { $VenvPython }

Write-Host "Exporting Iris icon..." -ForegroundColor Cyan
Push-Location $ProjectRoot
try {
    & $VenvPython -m app.cli export-icon --out $IconPath
} finally {
    Pop-Location
}

# Register AppUserModelId so Windows 10/11 displays Iris toast banners & audio
$AumidKey = "HKCU:\Software\Classes\AppUserModelId\Iris"
New-Item -Path $AumidKey -Force | Out-Null
Set-ItemProperty -Path $AumidKey -Name DisplayName -Value "Iris"
Set-ItemProperty -Path $AumidKey -Name ShowInSettings -Value 1 -Type DWord
Set-ItemProperty -Path $AumidKey -Name IconUri -Value $IconPath

function New-Shortcut {
    param(
        [string]$ShortcutPath,
        [string]$TargetPath,
        [string]$Arguments,
        [string]$WorkingDirectory,
        [string]$IconLocation,
        [string]$Description
    )
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $TargetPath
    $Shortcut.Arguments = $Arguments
    $Shortcut.WorkingDirectory = $WorkingDirectory
    $Shortcut.IconLocation = $IconLocation
    $Shortcut.Description = $Description
    $Shortcut.Save()
}

# 1. Create Desktop & Start Menu App Shortcuts (opens Iris window + starts background tray if needed)
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ProgramsDir = [Environment]::GetFolderPath("Programs")
$DesktopShortcut = Join-Path $DesktopDir "Iris.lnk"
$MenuShortcut = Join-Path $ProgramsDir "Iris.lnk"

New-Shortcut `
    -ShortcutPath $DesktopShortcut `
    -TargetPath $LauncherExe `
    -Arguments "-m app.cli open" `
    -WorkingDirectory $ProjectRoot `
    -IconLocation $IconPath `
    -Description "Open Iris Mail Agent"

New-Shortcut `
    -ShortcutPath $MenuShortcut `
    -TargetPath $LauncherExe `
    -Arguments "-m app.cli open" `
    -WorkingDirectory $ProjectRoot `
    -IconLocation $IconPath `
    -Description "Open Iris Mail Agent"

Write-Host "Created shortcuts:" -ForegroundColor Green
Write-Host "  - $DesktopShortcut"
Write-Host "  - $MenuShortcut"

# 2. Register silent On-Logon auto-start (Task Scheduler, with Startup-folder fallback)
$StartupShortcut = Join-Path ([Environment]::GetFolderPath("Startup")) "IrisBackground.lnk"
try {
    $Action = New-ScheduledTaskAction `
        -Execute $LauncherExe `
        -Argument "-m app.cli tray" `
        -WorkingDirectory $ProjectRoot

    $Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $Settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 1)

    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Description "Iris background email agent and 6-hour scheduler" `
        -Force | Out-Null

    if (Test-Path $StartupShortcut) {
        Remove-Item $StartupShortcut -Force
    }
    Write-Host "Registered Windows Scheduled Task '$TaskName' (runs silently at logon)." -ForegroundColor Green
} catch {
    Write-Warning "Task Scheduler registration fell back to Startup folder: $_"
    New-Shortcut `
        -ShortcutPath $StartupShortcut `
        -TargetPath $LauncherExe `
        -Arguments "-m app.cli tray" `
        -WorkingDirectory $ProjectRoot `
        -IconLocation $IconPath `
        -Description "Iris background email agent"
    Write-Host "Created Startup folder launcher: $StartupShortcut" -ForegroundColor Green
}

if ($StartNow) {
    Write-Host "Stopping any existing Iris background process..." -ForegroundColor Cyan
    $Existing = Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -match '^pythonw?\.exe$') -and ($_.CommandLine -match 'app\.cli\s+(tray|serve)')
    }
    foreach ($proc in $Existing) {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($Existing) {
        Start-Sleep -Seconds 1
    }

    Write-Host "Launching Iris background tray..." -ForegroundColor Cyan
    Start-Process -FilePath $LauncherExe -ArgumentList "-m app.cli tray" -WorkingDirectory $ProjectRoot
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 300
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 1 -UseBasicParsing
            if ($resp.StatusCode -eq 200) { break }
        } catch {}
    }
    Start-Process -FilePath $LauncherExe -ArgumentList "-m app.cli open" -WorkingDirectory $ProjectRoot
}

Write-Host "`nDone! Double-click 'Iris' on your Desktop anytime, or look for the Iris icon in your system tray." -ForegroundColor Cyan
