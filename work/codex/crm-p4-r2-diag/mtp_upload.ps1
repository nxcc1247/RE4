param([Parameter(Mandatory)][string]$LocalFile,[Parameter(Mandatory)][string]$Target)
$ErrorActionPreference='Stop'
$parts=$Target -split '/'
if($parts.Count -lt 2 -or @($parts | Where-Object {$_ -in @('','.','..') -or $_ -match '[\\:]'}).Count){throw 'Invalid SD path'}
$item=Get-Item -LiteralPath $LocalFile
$name=$parts[-1]
if ($item.PSIsContainer -or $item.Name -cne $name -or $name -notlike 'p4diag-*-staged.*'){throw 'The upload must use a transaction staging name'}
$shell=New-Object -ComObject Shell.Application
$devices=@($shell.Namespace(17).Items()|Where-Object {$_.Name -eq 'Switch'})
if ($devices.Count -ne 1){throw 'Connect one DBI Switch'}
$cards=@($devices[0].GetFolder.Items()|Where-Object {$_.Name -like '*SD Card*' -and $_.Name -notlike '*install*'})
if ($cards.Count -ne 1){throw 'No unique SD card'}
$folder=$cards[0].GetFolder
foreach($dir in $parts[0..($parts.Count-2)]){
    $found=@($folder.Items()|Where-Object {$_.IsFolder -and $_.Name -ieq $dir})
    if($found.Count -ne 1){throw ('Invalid destination folder '+$dir)}
    $folder=$found[0].GetFolder
}
$matches=@($folder.Items()|Where-Object {!$_.IsFolder -and ($_.ExtendedProperty('System.FileName') -ieq $name -or $_.Name -ieq $name)})
if($matches.Count){throw 'Destination unexpectedly exists'}
$source=$shell.Namespace($item.DirectoryName).ParseName($item.Name)
if($null -eq $source){throw 'Staging file missing'}
$folder.CopyHere($source,0x414)
for($i=0;$i -lt 40;$i++){
    $created=@($folder.Items()|Where-Object {!$_.IsFolder -and ($_.ExtendedProperty('System.FileName') -ieq $name -or $_.Name -ieq $name)})
    if($created.Count -eq 1){return}
    Start-Sleep -Milliseconds 200
}
throw 'DBI did not acknowledge the staged upload'
