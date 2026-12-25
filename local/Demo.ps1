$ErrorActionPreference = 'Stop'
$screen = Join-Path $PSScriptRoot 'Screen.ps1'
$sample = Join-Path $PSScriptRoot 'demo.example.json'
$original = (Get-FileHash -LiteralPath $sample).Hash
Write-Host 'AI Berkshire | 仅演示七项初筛，按回车只看预览。' -ForegroundColor Cyan
& $screen
if ((Read-Host '确认以上内容可外发且同意调用一次付费 DeepSeek API？输入 YES 发送，直接回车退出') -cne 'YES') { return }
if ((Get-FileHash -LiteralPath $sample).Hash -ne $original) { throw '输入有变化，请重新预览。' }
& $screen -Send
