# Windows desktop only. stdout is reserved for an encrypted profile or the model result.
param([ValidateSet('setup','import','check','chat','test','market','selftest')][string]$Operation)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Security
$utf=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=$utf
function Read-Profile([string]$json) {
    $obj=ConvertFrom-Json -InputObject $json -ErrorAction Stop
    $e=$obj.env
    if ($null -eq $e -or $e -is [array]) {throw 'env'}
    $base=$e.ANTHROPIC_BASE_URL
    if($base -isnot [string]) {throw 'base'}
    $base=$base.Trim().TrimEnd('/') -creplace '/v1/messages$','' -creplace '/v1$',''
    $model=$null
    foreach ($v in @($e.ANTHROPIC_MODEL,$e.ANTHROPIC_DEFAULT_SONNET_MODEL,$e.ANTHROPIC_DEFAULT_OPUS_MODEL,$e.ANTHROPIC_DEFAULT_HAIKU_MODEL)) {
        if($v -is [string] -and $v.Trim()) {$model=$v.Trim();break}
    }
    $key=$e.ANTHROPIC_AUTH_TOKEN
    $auth='anthropic'
    if(!$key){$key=$e.ANTHROPIC_API_KEY;$auth='anthropic-key'}
    if($key -isnot [string] -or $key.Trim() -cnotmatch '^[!-~]{8,1024}$' -or $key -match '^sk-x+$'){throw 'token'}
    if($base -cnotmatch '^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~-]+)*$' -or
        $model -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$' -or !$model -or
        $base.Contains($key.Trim()) -or $model.Contains($key.Trim()) -or $base -match 'sk-' -or $model -match 'sk-'){throw 'fields'}
    return @{base=$base;model=$model;protocol=$auth;token=$key.Trim()}
}
function Protect-Token([string]$value,[string]$endpoint,[string]$protocol) {
    $bytes=$utf.GetBytes($value)
    try {
        $entropy=$utf.GetBytes("AI Berkshire/$protocol/$endpoint")
        return [Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Protect($bytes,$entropy,'CurrentUser'))
    } finally {[Array]::Clear($bytes,0,$bytes.Length)}
}
function Open-Token($config) {
    $entropy=$utf.GetBytes("AI Berkshire/$($config.protocol)/$($config.endpoint)")
    $bytes=[Security.Cryptography.ProtectedData]::Unprotect([Convert]::FromBase64String($config.sealed),$entropy,'CurrentUser')
    try {return $utf.GetString($bytes)} finally {[Array]::Clear($bytes,0,$bytes.Length)}
}
function New-Dialog {
    Add-Type -AssemblyName PresentationFramework
    [xml]$xaml=@'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="AI Berkshire · 本机密钥配置"
  Width="560" SizeToContent="Height" ResizeMode="NoResize" WindowStartupLocation="CenterScreen" Topmost="True" FontFamily="Microsoft YaHei UI" FontSize="14" Background="#F5F7FB">
 <StackPanel Margin="26">
  <TextBlock Name="Heading" FontWeight="Bold" Foreground="#162338" FontSize="20" Margin="0,0,0,10"/>
  <TextBlock Name="Prompt" TextWrapping="Wrap" Foreground="#41516B" Margin="0,0,0,14"/>
  <PasswordBox Name="Secret" Padding="8" MaxLength="1024"/>
  <Button Name="Paste" Padding="12,9" Content="粘贴 CC Switch JSON（Ctrl+V）"/>
  <TextBlock Name="Status" Margin="0,12,0,12" Foreground="#164595" TextWrapping="Wrap"/>
  <TextBlock Text="仅保存在当前 Windows 用户下。不会发起联网请求。请核对平台域名，完成后清理剪贴板中的密钥。" TextWrapping="Wrap" Foreground="#576783"/>
  <StackPanel Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,18,0,0">
   <Button IsCancel="True" Padding="18,8" Content="取消" Margin="0,0,12,0"/>
   <Button Name="Submit" IsDefault="True" Padding="18,8" Background="#275FF3" Foreground="White" BorderThickness="0"/>
  </StackPanel>
 </StackPanel>
</Window>
'@
    $reader=[Xml.XmlNodeReader]::new($xaml)
    return [Windows.Markup.XamlReader]::Load($reader)
}
if($Operation -eq 'selftest'){
    $win=New-Dialog
    if(!$win.FindName('Secret')){exit 1}
    $win.Close()
    $test=Read-Profile '{"env":{"ANTHROPIC_BASE_URL":"https://example.org/v1","ANTHROPIC_AUTH_TOKEN":"synthetic-example","ANTHROPIC_DEFAULT_HAIKU_MODEL":"flash"}}'
    if($test.base -ne 'https://example.org' -or $test.model -ne 'flash'){exit 2}
    $cfg=@{endpoint='https://example.org/v1/messages';protocol='anthropic'}
    $cfg.sealed=Protect-Token $test.token $cfg.endpoint $cfg.protocol
    if((Open-Token $cfg) -cne $test.token){exit 3}
    $cfg.endpoint='https://example.net/v1/messages'
    try { $null=Open-Token $cfg;exit 4 } catch {}
    exit 0
}
try {
    $cfg=ConvertFrom-Json -InputObject ($utf.GetString([Convert]::FromBase64String([Console]::ReadLine())))
    if($Operation -in 'setup','import'){
        $win=New-Dialog
        $status=$win.FindName('Status');$box=$win.FindName('Secret');$submit=$win.FindName('Submit');$paste=$win.FindName('Paste')
        if($Operation -eq 'import'){
            $win.FindName('Heading').Text='导入 CC Switch 配置'
            $win.FindName('Prompt').Text='复制整段 JSON，点击下方粘贴。只提取 Anthropic 地址、模型和密钥，忽略其他字段。'
            $box.Visibility='Collapsed';$submit.Content='带回网页核对';$submit.IsEnabled=$false
            $handlePaste={
                $submit.IsEnabled=$false
                $script:chosen=$null
                try {
                    $script:chosen=Read-Profile ([Windows.Clipboard]::GetText())
                    $status.Text="目标地址  $($script:chosen.base)/v1/messages`n模型  $($script:chosen.model)`n密钥已识别，尚未保存。"
                    $submit.IsEnabled=$true
                } catch { $status.Text='无法识别，请检查 JSON 的 env、HTTPS 地址、模型及真实密钥。' }
            }
            $paste.Add_Click($handlePaste)
            $win.Add_PreviewKeyDown({param($sender,$ev)
                if($ev.Key -eq 'V' -and [Windows.Input.Keyboard]::Modifiers -eq 'Control'){$ev.Handled=$true;& $handlePaste}
            })
        }else{
            $win.FindName('Heading').Text='输入第三方平台密钥'
            $win.FindName('Prompt').Text="请核对目标  $($cfg.endpoint)  ·  $($cfg.model)"
            $paste.Visibility='Collapsed';$submit.Content='加密并启用'
            $win.Add_ContentRendered({[void]$box.Focus()})
        }
        $submit.Add_Click({$win.DialogResult=$true})
        $timer=[Windows.Threading.DispatcherTimer]::new()
        $timer.Interval=[TimeSpan]::FromSeconds(270)
        $timer.Add_Tick({$timer.Stop();$win.Close()});$timer.Start()
        if($win.ShowDialog() -ne $true){exit 21}
        $timer.Stop()
        if($Operation -eq 'import'){
            $v=$script:chosen
            $sealed=Protect-Token $v.token ($v.base+'/v1/messages') $v.protocol
            [Console]::Write((ConvertTo-Json -Compress -InputObject @{base=$v.base;model=$v.model;protocol=$v.protocol;sealed=$sealed}))
        }else{
            $value=$box.Password.Trim();$box.Clear()
            if($value -cnotmatch '^[!-~]{8,1024}$' -or $value -match '^sk-x+$'){exit 22}
            [Console]::Write((Protect-Token $value $cfg.endpoint $cfg.protocol))
        }
        exit 0
    }
    $key=Open-Token $cfg
    if(!$key){exit 23}
    if($Operation -eq 'check'){exit 0}
} catch {exit 23}
try {
    Add-Type -AssemblyName System.Net.Http
    $handler=[Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect=$false;$handler.UseCookies=$false
    $client=[Net.Http.HttpClient]::new($handler)
    $client.Timeout=[TimeSpan]::FromSeconds($(if($Operation -eq 'test'){35}else{600}))
    if($cfg.protocol -eq 'anthropic-key'){$client.DefaultRequestHeaders.Add('x-api-key',$key)}
    else{$client.DefaultRequestHeaders.Authorization=[Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer',$key)}
    if($cfg.protocol -ne 'openai'){$client.DefaultRequestHeaders.Add('anthropic-version','2023-06-01')}
    $content=[Net.Http.StringContent]::new($cfg.body,$utf,'application/json')
    if($Operation -eq 'market'){$bjt=[DateTime]::UtcNow.AddHours(8)
    if([int]$bjt.DayOfWeek -in 1..5 -and ($bjt.Hour -in 9..11 -or $bjt.Hour -in 14..17)){exit 25}}
    $response=$client.PostAsync($cfg.endpoint,$content).GetAwaiter().GetResult()
    if(!$response.IsSuccessStatusCode){exit ([int]$response.StatusCode)}
    $result=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    if($result.Contains($key)){exit 24}
    [Console]::Write($result)
} catch {exit 12}
finally {
    if($response){$response.Dispose()}
    if($content){$content.Dispose()}
    if($client){$client.Dispose()}
}
