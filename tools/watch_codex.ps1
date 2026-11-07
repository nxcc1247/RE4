# Codex 监工：轮询协作文件，检测到完成就弹通知
# 用法：powershell -ExecutionPolicy Bypass -File watch_codex.ps1
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms

$collab   = 'D:\RE4\COLLAB.md'
$doneFlag = 'D:\RE4\DONE.flag'
$stateFile= 'D:\RE4\.watch-state.json'
$logFile  = 'D:\RE4\watch.log'

function Log($msg){
  $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg
  Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8
}

function Toast($title, $text){
  $ni = New-Object System.Windows.Forms.NotifyIcon
  $ni.Icon = [System.Drawing.SystemIcons]::Information
  $ni.BalloonTipTitle = $title
  $ni.BalloonTipText  = $text
  $ni.Visible = $true
  $ni.ShowBalloonTip(30000)
  Start-Sleep -Seconds 12
  $ni.Dispose()
}

function Get-Hash($path){
  if(-not (Test-Path -LiteralPath $path)){ return '' }
  return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
}

Log "监工启动"
$lastHash = Get-Hash $collab
$notified = $false

while($true){
  Start-Sleep -Seconds 45

  # 1) 完成标记文件
  if(Test-Path -LiteralPath $doneFlag){
    if(-not $notified){
      $content = ''
      try { $content = (Get-Content -LiteralPath $doneFlag -Raw -Encoding UTF8) } catch {}
      Log "检测到 DONE.flag: $content"
      Toast 'Codex 任务完成' ($content)
      $notified = $true
    }
    continue
  }

  # 2) COLLAB.md 变更
  $h = Get-Hash $collab
  if($h -ne $lastHash){
    $lastHash = $h
    Log "COLLAB.md 有更新"
    # 找完成关键字
    $txt = ''
    try { $txt = Get-Content -LiteralPath $collab -Raw -Encoding UTF8 } catch {}
    if($txt -match '(?m)^##\s*✅\s*完成' -or $txt -match '(?i)\[DONE\]'){
      if(-not $notified){
        Log 'COLLAB.md 出现完成标记'
        Toast 'Codex 任务完成' 'COLLAB.md 出现完成标记，去看一眼'
        $notified = $true
      }
    }
  }

  # 3) Codex 进程消失也算结束
  $codex = Get-Process -Name 'codex' -ErrorAction SilentlyContinue
  if(-not $codex -and -not $notified){
    Log 'codex 进程已退出'
    Toast 'Codex 已退出' 'codex 进程不在了，任务可能结束或被关闭'
    $notified = $true
  }
}
