param(
  [switch]$Disable,
  [switch]$InstallGyro
)
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject Shell.Application
$sw = $shell.Namespace(17).Items() | Where-Object { $_.Name -eq 'Switch' } | Select-Object -First 1
if(-not $sw){ throw 'MTP 不在' }
$sd = $sw.GetFolder.Items() | Where-Object { $_.Name -like '*SD Card*' -and $_.Name -notlike '*install*' } | Select-Object -First 1

function GD([string[]]$parts){
  $f = $sd.GetFolder
  foreach($p in $parts){
    if([string]::IsNullOrWhiteSpace($p)){ continue }
    $it = @($f.Items()) | Where-Object { $_.Name -eq $p } | Select-Object -First 1
    if(-not $it){ throw "路径不存在: $p" }
    $f = $it.GetFolder
  }
  return $f
}
function SetNodeName([string[]]$parts, [string]$name, [string]$newName){
  $f = GD $parts
  $it = @($f.Items()) | Where-Object { $_.Name -eq $name } | Select-Object -First 1
  if(-not $it){ return $false }
  $it.Name = $newName
  Start-Sleep -Milliseconds 900
  return $true
}

if($Disable){
  Write-Host '== 停用所有 RE4 模组 =='
  $ep = @('atmosphere','exefs_patches')
  $targets = @('re4motion','RE4-A4','RE4-CRM','RE4-T1','RE4-Graphics','Resident Evil - Graphics')
  foreach($n in $targets){
    try{
      if(SetNodeName $ep $n ("_off_" + $n)){ Write-Host ("  {0} -> _off_{0}" -f $n) }
    }catch{ Write-Host ("  {0} 跳过: {1}" -f $n,$_.Exception.Message) }
  }
  try{
    if(SetNodeName @('atmosphere','contents') '010099A00BC1E000' '_off_010099A00BC1E000'){ Write-Host '  010099A00BC1E000 -> _off_010099A00BC1E000' }
  }catch{ Write-Host ("  contents 跳过: " + $_.Exception.Message) }

  Write-Host ''
  Write-Host '== 自检 =='
  $ep2 = GD @('atmosphere','exefs_patches')
  foreach($i in @($ep2.Items())){
    if($i.Name -match '(?i)re4|motion|Resident'){
      $mark = if($i.Name -like '_off_*'){' (已停用)'} else {' ←仍生效'}
      Write-Host ("  [{0}]{1}" -f $i.Name,$mark)
    }
  }
  $c = GD @('atmosphere','contents')
  foreach($i in @($c.Items())){ if($i.Name -match '010099A0'){ Write-Host ("  contents: {0}" -f $i.Name) } }
}

if($InstallGyro){
  Write-Host '== 重装体感 mod =='
  # exefs
  $ep = GD @('atmosphere','exefs_patches')
  $it = @($ep.Items()) | Where-Object { $_.Name -eq 're4motion' } | Select-Object -First 1
  if(-not $it){ $ep.NewFolder('re4motion'); Start-Sleep 2; Write-Host '  新建 re4motion' }
  $dst = GD @('atmosphere','exefs_patches','re4motion')
  foreach($f in Get-ChildItem 'D:\RE4\ref\gyro_user\实机使用\atmosphere\exefs_patches\re4motion' -File){
    $base = [IO.Path]::GetFileNameWithoutExtension($f.Name)
    $exists = @($dst.Items()) | Where-Object { $_.Name -eq $f.Name -or $_.Name -eq $base } | Select-Object -First 1
    if($exists){ Write-Host ("  ips 已存在: " + $f.Name); continue }
    $src = $shell.Namespace($f.DirectoryName)
    $dst.CopyHere($src.ParseName($f.Name),0x14)
    Start-Sleep -Milliseconds 600
    Write-Host ("  推入 ips: " + $f.Name)
  }
  Write-Host '  完成 exefs 部分'
}
