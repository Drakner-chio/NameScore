# Removes the NameScore uploader from autostart and stops it.
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'NameScore Uploader.lnk'
if (Test-Path $lnk) { Remove-Item $lnk }
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.CommandLine -like '*NameScoreUploader.ps1*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Write-Host 'NameScore uploader removed.'
