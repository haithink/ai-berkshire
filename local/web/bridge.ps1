param([switch]$Send,[ValidateSet(900,1800)][int]$Limit=900)
$ErrorActionPreference='Stop'
if ($Send) {
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop
}
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$ds=Join-Path $HOME '.codex\skills\deepseek-delegate\scripts\deepseek.ps1'
$task=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::ReadLine()))
if ($Send) { & $ds -Task $task -MaxTokens $Limit -Send }
else {
    $body=& $ds -Task $task -MaxTokens $Limit
    $body[1]
}
