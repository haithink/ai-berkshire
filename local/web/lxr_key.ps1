#Requires -Version 5.1
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Security
$folder=Join-Path $env:LOCALAPPDATA 'AI-Berkshire'
$path=Join-Path $folder 'lixinger.dpapi'
if (Test-Path -LiteralPath $path) {
    if ((Read-Host '已有配置。若要替换请输入 YES，其他输入退出') -cne 'YES') {exit}
}
$key=Read-Host '请粘贴理杏仁开放平台 Token（输入隐藏，仅保存在本机）' -AsSecureString
$address=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($key)
try {
    $value=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($address).Trim()
    if ($value -notmatch '^[\x21-\x7e]{8,512}$') {throw 'Token 格式不符，未保存。'}
    $buf=[Text.Encoding]::UTF8.GetBytes($value)
    $protected=[Security.Cryptography.ProtectedData]::Protect($buf,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    [IO.Directory]::CreateDirectory($folder) | Out-Null
    [IO.File]::WriteAllBytes($path,$protected)
    Write-Host '已用 Windows 当前用户加密保存。请刷新本地数据中心。没有发送请求。'
} finally {
    if ($buf) {[Array]::Clear($buf,0,$buf.Length)}
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($address)
    $key.Dispose()
}
