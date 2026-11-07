# 把本地目录树通过 MTP 装到 Switch SD，并逐个回读校验
param(
  [Parameter(Mandatory=$true)][string]$LocalRoot,
  [Parameter(Mandatory=$true)][string]$RemoteParts   # 用 / 分隔，如 "atmosphere/contents/010099A00BC1E000/romfs"
)
$ErrorActionPreference = 'Stop'

$shell = New-Object -ComObject Shell.Application
$sw = $shell.Namespace(17).Items() | Where-Object { $_.Name -eq 'Switch' } | Select-Object -First 1
if(-not $sw){ throw "MTP 设备 Switch 不在，请先在 DBI 里打开 MTP" }
$sd = $sw.GetFolder.Items() | Where-Object { $_.Name -like '*SD Card*' -and $_.Name -notlike '*install*' } | Select-Object -First 1
if(-not $sd){ throw "找不到 SD Card 分区" }

function GD([string[]]$parts){
  $f = $sd.GetFolder
  foreach($p in $parts){
    if([string]::IsNullOrWhiteSpace($p)){ continue }
    $it = @($f.Items()) | Where-Object { $_.Name -eq $p } | Select-Object -First 1
    if(-not $it){ throw "路径不存在: $p (在 $($parts -join '/'))" }
    $f = $it.GetFolder
  }
  return $f
}

function EnsureDirs([string[]]$baseParts, [string[]]$extra){
  $cur = $baseParts
  foreach($e in $extra){
    $parent = GD $cur
    $it = @($parent.Items()) | Where-Object { $_.Name -eq $e -and $_.IsFolder } | Select-Object -First 1
    if(-not $it){
      $parent.NewFolder($e)
      Start-Sleep -Milliseconds 900
      Write-Host "  建目录: $($cur -join '/')/$e"
    }
    $cur = $cur + $e
  }
}

$rootParts = $RemoteParts -split '/'
$files = Get-ChildItem $LocalRoot -Recurse -File
Write-Host ("本地待传: {0} 个文件, {1:N2} MB" -f $files.Count, (($files | Measure-Object Length -Sum).Sum/1MB))

# 1) 建目录
Write-Host "== 建目录 =="
foreach($f in $files){
  $rel = $f.FullName.Substring($LocalRoot.Length).TrimStart('\')
  $segs = $rel -split '\\'
  if($segs.Count -gt 1){
    EnsureDirs $rootParts $segs[0..($segs.Count-2)]
  }
}

# 2) 传文件
Write-Host "== 传文件 =="
$sent = @()
foreach($f in $files){
  $rel = $f.FullName.Substring($LocalRoot.Length).TrimStart('\')
  $segs = $rel -split '\\'
  $destParts = $rootParts + @($segs[0..($segs.Count-2)] | Where-Object { $_ })
  $dest = GD ($destParts | Where-Object { $_ })
  $existing = @($dest.Items()) | Where-Object { $_.Name -eq $f.Name } | Select-Object -First 1
  $src = $shell.Namespace($f.DirectoryName)
  $item = $src.ParseName($f.Name)
  if($existing){
    # MTP 不能覆盖：先改名旧文件
    $existing.Name = "old-$($f.Name).bak"
    Start-Sleep -Milliseconds 600
  }
  $dest.CopyHere($item, 0x14)
  $sent += $rel
  Write-Host ("  {0}  ({1:N0} 字节)" -f $rel, $f.Length)
  Start-Sleep -Milliseconds 300
}
Start-Sleep 5

# 3) 自检：逐个回读比对 SHA256
Write-Host "== 自检：回读比对 =="
$tmp = Join-Path $env:TEMP ("mtpverify_" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$okCount = 0; $bad = @()
foreach($f in $files){
  $rel = $f.FullName.Substring($LocalRoot.Length).TrimStart('\')
  $segs = $rel -split '\\'
  $destParts = $rootParts + @($segs[0..($segs.Count-2)] | Where-Object { $_ })
  $dest = GD ($destParts | Where-Object { $_ })
  $it = @($dest.Items()) | Where-Object { $_.Name -eq $f.Name } | Select-Object -First 1
  if(-not $it){ $bad += "$rel  (远端不存在)"; continue }
  $sub = Join-Path $tmp ([guid]::NewGuid().ToString('N'))
  New-Item -ItemType Directory -Force -Path $sub | Out-Null
  $shell.Namespace($sub).CopyHere($it, 0x14)
  Start-Sleep -Milliseconds 700
  $got = Get-ChildItem $sub -File -ErrorAction SilentlyContinue | Select-Object -First 1
  if(-not $got){ $bad += "$rel  (回读失败)"; continue }
  $h1 = (Get-FileHash $f.FullName -Algorithm SHA256).Hash
  $h2 = (Get-FileHash $got.FullName -Algorithm SHA256).Hash
  if($h1 -eq $h2){ $okCount++; Write-Host ("  OK   {0}  {1:N0} 字节" -f $rel, $f.Length) }
  else { $bad += ("$rel  (哈希不符 本地 {0:N0} / 远端 {1:N0} 字节)" -f $f.Length, $got.Length) }
}
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host ("=== 结果: 校验通过 {0} / 共 {1} ===" -f $okCount, $files.Count)
if($bad.Count -gt 0){
  Write-Host "以下文件有问题:" -ForegroundColor Yellow
  $bad | ForEach-Object { Write-Host ("  " + $_) }
} else {
  Write-Host "全部一致 ✅" -ForegroundColor Green
}
