$ErrorActionPreference = 'Stop'
$taskName = 'AI-Berkshire-Local'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$python = (& py -3.12 -I -S -c "import sys; print(sys.executable)").Trim()
$pythonw = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
$hostFile = Join-Path $PSScriptRoot 'service_host.py'
if (!(Test-Path -LiteralPath $pythonw) -or !(Test-Path -LiteralPath $hostFile)) { throw 'Missing runtime' }
$arguments = '-I -B -X utf8 -S "' + $hostFile + '" watch'
$old = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue
if ($old) {
    if ($old.Actions.Execute -ne $pythonw -or $old.Actions.Arguments -ne $arguments) { throw 'Task name already in use' }
} else {
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $PSScriptRoot
    $logon = New-ScheduledTaskTrigger -AtLogOn -User $user
    $periodic = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 2)
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartInterval (New-TimeSpan -Minutes 1) -RestartCount 3
    Register-ScheduledTask -TaskPath '\' -TaskName $taskName -Description 'AI Berkshire local workspace, 127.0.0.1:18761. Restores only confirmed download queues.' -Action $action -Trigger @($logon,$periodic) -Principal $principal -Settings $settings | Select-Object TaskName,State
}
Start-ScheduledTask -TaskPath '\' -TaskName $taskName
