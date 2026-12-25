param([string]$DataDrive='D',[string]$BackupDrive='F')
$ErrorActionPreference='Stop'
function Get-StorageVolumeId([string]$Drive) {
    $letter=$Drive.TrimEnd(':')
    if($letter -notmatch '^[A-Za-z]$'){throw 'Use a single drive letter.'}
    $volume=Get-Volume -DriveLetter $letter
    $match=[regex]::Match($volume.UniqueId,'\\{[A-Fa-f0-9-]{36}\\}')
    if(!$match.Success){throw 'Cannot resolve volume identity.'}
    return $match.Value.ToLowerInvariant()
}
$config=@{data=(Get-StorageVolumeId $DataDrive);backup=(Get-StorageVolumeId $BackupDrive)}
$folder=Join-Path $env:LOCALAPPDATA 'AI-Berkshire'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$json=ConvertTo-Json -InputObject $config
[IO.File]::WriteAllText((Join-Path $folder 'volumes.local.json'),$json,[Text.UTF8Encoding]::new($false))
Write-Host 'Volume identities saved for the current Windows user.'
