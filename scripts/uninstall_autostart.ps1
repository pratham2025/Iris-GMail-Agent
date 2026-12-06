$ErrorActionPreference = "SilentlyContinue"

$TaskName = "IrisEmailAgent"
$DesktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "Iris.lnk"
$MenuShortcut = Join-Path ([Environment]::GetFolderPath("Programs")) "Iris.lnk"
$StartupShortcut = Join-Path ([Environment]::GetFolderPath("Startup")) "IrisBackground.lnk"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed Scheduled Task '$TaskName'." -ForegroundColor Green
}

foreach ($path in @($DesktopShortcut, $MenuShortcut, $StartupShortcut)) {
    if (Test-Path $path) {
        Remove-Item $path -Force
        Write-Host "Removed shortcut: $path" -ForegroundColor Green
    }
}

Write-Host "Iris auto-start and shortcuts removed. (Your data/ database was kept intact.)" -ForegroundColor Cyan
