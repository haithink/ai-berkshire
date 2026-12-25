# Use only the profile selected at preview. No key in arguments, logs or HTTP responses.
[CmdletBinding()]
param([ValidateSet('setup','check','search','fetch','chat','test')][string]$Operation='setup',
      [ValidateSet('dedicated','assistant')][string]$KeyProfile='dedicated', [switch]$OffPeak)
$ErrorActionPreference='Stop'
# PowerShell 7 can pass an incompatible module search path to Python's Windows PowerShell 5.1 child.
# Pin the matching built-in module for this process only.
try {
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop
} catch {exit 18}
$dir=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'AI-Berkshire'
$file=Join-Path $dir 'deepseek-research.dpapi'
if ($Operation -eq 'setup') {
    Write-Host '仅为 AI Berkshire 深度投研设置 DeepSeek 官方 API 密钥。当前用户加密保存，不进行联网测试。'
    $secure=Read-Host 'DeepSeek API Key（输入隐藏，留空取消）' -AsSecureString
    try {
        if (!$secure -or !$secure.Length) {return}
        $cipher=Microsoft.PowerShell.Security\ConvertFrom-SecureString -SecureString $secure
        [void][IO.Directory]::CreateDirectory($dir)
        [IO.File]::WriteAllText($file,$cipher)
        Write-Host '已保存。请返回投研页面重新预览任务。'
    } finally {if ($secure) {$secure.Dispose()}}
    return
}
# Setup above only writes the optional dedicated profile. Never copy or replace the assistant key.
if ($KeyProfile -eq 'assistant') {
    $file=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'QuantDeepSeek\api-key.dpapi'
}
if (!(Test-Path -LiteralPath $file -PathType Leaf)) {exit 11}
# The check path never constructs a plaintext bearer token or opens an HTTP client.
function Open-LocalConfig {
    try { $cipher=[IO.File]::ReadAllText($file).Trim() } catch {exit 13}
    if ([string]::IsNullOrWhiteSpace($cipher)) {exit 14}
    try { $value=Microsoft.PowerShell.Security\ConvertTo-SecureString -String $cipher -ErrorAction Stop }
    catch [System.Security.Cryptography.CryptographicException] {exit 15}
    catch [System.Management.Automation.CommandNotFoundException] {exit 18}
    catch {exit 16}
    if (!$value -or !$value.Length) {exit 14}
    return $value
}
if ($Operation -eq 'check') {
    $check=Open-LocalConfig
    if ($null -eq $check) {exit 16}
    $check.Dispose()
    exit 0
}
$routes=@{search='/v1/tools/search';fetch='/v1/tools/fetch';chat='/chat/completions';test='/chat/completions'}
$endpoint='https://api.deepseek.com'+$routes[$Operation]
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$body=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::ReadLine()))
Add-Type -AssemblyName System.Net.Http
$handler=[Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect=$false
$handler.UseCookies=$false
$client=[Net.Http.HttpClient]::new($handler)
$timeoutSeconds = if ($Operation -eq 'test') { 35 } elseif ($Operation -eq 'chat') { 600 } else { 360 }
$client.Timeout=[TimeSpan]::FromSeconds($timeoutSeconds)
$response=$null;$content=$null;$secure=$null
try {
    try {
        $secure=Open-LocalConfig
        $client.DefaultRequestHeaders.Authorization=[Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer',[Net.NetworkCredential]::new('', $secure).Password.Trim())
    } catch {exit 17}
    $content=[Net.Http.StringContent]::new($body,[Text.Encoding]::UTF8,'application/json')
    try {
        if($OffPeak){$bjt=[DateTime]::UtcNow.AddHours(8)
    if([int]$bjt.DayOfWeek -in 1..5 -and ($bjt.Hour -in 9..11 -or $bjt.Hour -in 14..17)){exit 25}}
        $response=$client.PostAsync($endpoint,$content).GetAwaiter().GetResult()
        if (!$response.IsSuccessStatusCode) {exit ([int]$response.StatusCode)}
        [Console]::Write($response.Content.ReadAsStringAsync().GetAwaiter().GetResult())
    } catch {exit 12}
} finally {
    if ($response) {$response.Dispose()}
    if ($content) {$content.Dispose()}
    if ($secure) {$secure.Dispose()}
    $client.Dispose()
}
