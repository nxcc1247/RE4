# 通过 MTP（DBI）把文件推到 Switch 的 SD 卡
# 用法: powershell -ExecutionPolicy Bypass -File push.ps1 -LocalFile <本地文件> -RemoteDir "atmosphere\exefs_patches\RE4-CRM" [-DeletePattern "*.ips"]
param(
  [Parameter(Mandatory=$true)][string]$LocalFile,
  [Parameter(Mandatory=$true)][string]$RemoteDir,
  [string]$DeletePattern = ""
)
$ErrorActionPreference = 'Stop'

if(-not (Test-Path -LiteralPath $LocalFile)){ throw "本地文件不存在: $LocalFile" }

$shell = New-Object -ComObject Shell.Application
$pc = $shell.Namespace(17)
$sw = $pc.Items() | Where-Object { $_.Name -eq 'Switch' } | Select-Object -First 1
if(-not $sw){ throw "找不到 Switch MTP 设备" }
$sd = $sw.GetFolder.Items() | Where-Object { $_.Name -like '*SD Card*' -and $_.Name -notlike '*install*' } | Select-Object -First 1
if(-not $sd){ throw "找不到 SD Card" }

$folder = $sd.GetFolder
$parts = $RemoteDir -split '\\'
foreach($p in $parts){
  if([string]::IsNullOrWhiteSpace($p)){ continue }
  $it = $folder.Items() | Where-Object { $_.Name -eq $p -and $_.IsFolder } | Select-Object -First 1
  if(-not $it){
    Write-Host "  创建目录: $p"
    $folder.NewFolder($p)
    Start-Sleep -Milliseconds 800
    $folder = $sd.GetFolder    # 重新展开，MTP 目录需刷新
    foreach($q in $parts[0..([array]::IndexOf($parts,$p))]){
      if([string]::IsNullOrWhiteSpace($q)){ continue }
      $x = $folder.Items() | Where-Object { $_.Name -eq $q -and $_.IsFolder } | Select-Object -First 1
      if($x){ $folder = $x.GetFolder }
    }
  } else {
    $folder = $it.GetFolder
  }
}

if($DeletePattern -ne ""){
  $old = $folder.Items() | Where-Object { -not $_.IsFolder -and $_.Name -like $DeletePattern }
  foreach($o in $old){
    Write-Host "  删除旧文件: $($o.Name)"
    try { $o.InvokeVerb('delete') } catch { Write-Host "    删除失败(忽略): $($_.Exception.Message)" }
  }
  Start-Sleep -Milliseconds 800
  $folder = $folder.Self.GetFolder
}

$dir = Split-Path -Parent $LocalFile
$name = Split-Path -Leaf $LocalFile
$src = $shell.Namespace($dir)
$item = $src.ParseName($name)
Write-Host "  推送: $name ($($item.Size) 字节) -> $RemoteDir"
$folder.CopyHere($item, 0x14)
Start-Sleep 4

$verify = $folder.Self.GetFolder.Items() | Where-Object { $_.Name -eq $name }
if($verify){
  Write-Host "  完成: $($verify.Name)  $($verify.Size) 字节" -ForegroundColor Green
} else {
  Write-Host "  ⚠ 未在目标目录看到文件，列出当前内容：" -ForegroundColor Yellow
  $folder.Self.GetFolder.Items() | ForEach-Object { Write-Host ("    " + $_.Name + "  " + $_.Size) }
}
