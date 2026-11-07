# Codex 监工 v2：轮询 → 完成 → Server酱推送（失败回落托盘气泡）
# SendKey 放 D:\RE4\.serverchan.key（一行，SCT 开头）
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms

$collab   = 'D:\RE4\COLLAB.md'
$doneFlag = 'D:\RE4\DONE.flag'
$keyFile  = 'D:\RE4\.serverchan.key'
$logFile  = 'D:\RE4\watch.log'

function Log($msg){
  Add-Content -LiteralPath $logFile -Value ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) -Encoding UTF8
}

function Get-Key {
  if(Test-Path -LiteralPath $keyFile){
    $k = Get-Content -LiteralPath $keyFile -Raw -ErrorAction SilentlyContinue
    if($k){ return $k.Trim() }
  }
  return ''
}

function Toast($title, $text){
  $ni = New-Object System.Windows.Forms.NotifyIcon
  $ni.Icon = [System.Drawing.SystemIcons]::Information
  $ni.BalloonTipTitle = $title
  $ni.BalloonTipText  = $text
  $ni.Visible = $true
  $ni.ShowBalloonTip(30000)
  Start-Sleep -Seconds 10
  $ni.Dispose()
}

function Push-ServerChan($title, $body){
  $k = Get-Key
  if(-not $k){ Log '未配置 SendKey，跳过推送'; return $false }
  $url = "https://sctapi.ftqq.com/$k.send"
  try{
    $r = Invoke-RestMethod -Uri $url -Method Post -Body @{ title = $title; desp = $body } -ContentType 'application/x-www-form-urlencoded' -TimeoutSec 20
    Log ("推送返回: " + ($r | ConvertTo-Json -Compress))
    if($r.code -eq 0){ return $true }
  }catch{
    Log ("推送异常: " + $_.Exception.Message)
  }
  return $false
}

function Notify($title, $body){
  Log "通知: $title | $body"
  $ok = Push-ServerChan $title $body
  if(-not $ok){ Toast $title $body; Log '推送未成功，改用托盘气泡' }
}

function Get-Hash($path){
  if(-not (Test-Path -LiteralPath $path)){ return '' }
  return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}

Log ("监工启动（SendKey: " + $(if((Get-Key)){'已配置'}else{'未配置'}) + "）")
$lastHash = Get-Hash $collab
$notified = $false

while($true){
  Start-Sleep -Seconds 45

  if(Test-Path -LiteralPath $doneFlag){
    if(-not $notified){
      $content = ''
      try { $content = (Get-Content -LiteralPath $doneFlag -Raw -Encoding UTF8) } catch {}
      if(-not $content){ $content = 'Codex 任务完成（未写摘要）' }
      Notify 'Codex 任务完成' $content
      $notified = $true
    }
    continue
  }

  $h = Get-Hash $collab
  if($h -ne $lastHash){
    $lastHash = $h
    Log 'COLLAB.md 有更新'
    $txt = ''
    try { $txt = Get-Content -LiteralPath $collab -Raw -Encoding UTF8 } catch {}
    if($txt -match '(?m)^###\s*✅\s*完成' -or $txt -match '(?i)\[DONE\]'){
      if(-not $notified){
        $snippet = ''
        $m = [regex]::Match($txt, '(?s)###\s*✅\s*完成.{0,400}')
        if($m.Success){ $snippet = $m.Value }
        Notify 'Codex 任务完成' $snippet
        $notified = $true
      }
    }
  }

  if(-not (Get-Process -Name 'codex' -ErrorAction SilentlyContinue) -and -not $notified){
    Notify 'Codex 已退出' 'codex 进程不在了，任务可能结束或被关闭'
    $notified = $true
  }
}
