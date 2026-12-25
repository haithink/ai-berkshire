[CmdletBinding()]
param([string]$Data = (Join-Path $PSScriptRoot 'demo.example.json'), [switch]$Send)
$ErrorActionPreference = 'Stop'
$inputFile = (Resolve-Path -LiteralPath $Data).ProviderPath
$raw = & py -3 -I -B -S (Join-Path $PSScriptRoot 'metrics.py') $inputFile
if ($LASTEXITCODE -ne 0) { throw '数据不完整或验算失败，未发送。' }
$m = $raw | ConvertFrom-Json
$hits = if ($m.hits.Count) { $m.hits -join ',' } else { '无' }
Write-Host "本地验算 | 利息覆盖倍数 $($m.cover) | 命中规则编号：$hits（未考虑豁免）"
$task = @"
对匿名非金融企业做七项初筛练习。按顺序核对：①十年平均ROE $($m.roe)%（低于8%标记）；②五年累计自由现金流符号 $($m.fcf_sign)（负数标记）；③利息覆盖 $($m.cover) 倍（低于2标记）；④长期毛利率 $($m.gross)%（低于15%标记）；⑤五年平均经营现金流/净利润 $($m.cash)（低于0.7标记）；⑥长期净利率 $($m.net)%（低于5%标记）；⑦五年非并购股本增幅 $($m.shares)%（高于20%标记）。只列命中编号、依据和一项后续核查，未命中写无。不判断豁免，不补充外部事实，不给买卖建议，限140字。
"@
$ds = Join-Path $HOME '.codex\skills\deepseek-delegate\scripts\deepseek.ps1'
if (!$Send) { & $ds -Task $task -MaxTokens 320; return }
$result = (& $ds -Task $task -MaxTokens 320 -Send) | ConvertFrom-Json
Write-Host "模型 $($result.model) | 输入 $($result.prompt_tokens) | 输出 $($result.completion_tokens) | 总计 $($result.total_tokens) | $($result.finish_reason)"
if ($result.finish_reason -ne 'stop') { throw '输出不完整，停止。未自动重试。' }
Write-Output 'DeepSeek 意见（待与本地结果核对）：'
Write-Output $result.draft
