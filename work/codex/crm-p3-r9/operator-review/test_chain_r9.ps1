function Clone-EarlierReceipt($path,$root) {
    $folder=Join-Path $root 'a';$null=New-Item -ItemType Directory -Force -Path $folder;$copy=Join-Path $folder 'receipt.json';Copy-Item -LiteralPath $path -Destination $copy
    [IO.File]::WriteAllText((Join-Path $root 'latest-receipt.txt'),$copy);return $copy
}
function Earlier-Plan($current,$bundle,$operator,$prev,$receipt,$records) {
    return [ordered]@{version=$current.id;bundle=$bundle;manifest_sha256=File-Hash (Join-Path $bundle 'manifest.json');frozen_sha256=File-Hash (Join-Path $bundle 'FROZEN.json');installer_sha256=File-Hash (Join-Path $bundle 'manage-crm-p3.ps1');operator_sha256=File-Hash $operator;previous_bundle=$prev;previous_records=$records;previous_receipt=$receipt;previous_transaction=(Read-Local $receipt).Id;previous_receipt_sha256=File-Hash $receipt;previous_manifest_sha256=File-Hash (Join-Path $prev 'manifest.json');previous_frozen_sha256=File-Hash (Join-Path $prev 'FROZEN.json');previous_installer_sha256=File-Hash (Join-Path $prev 'manage-crm-p3.ps1')}
}
function Earlier-Chain {
    # Seed older receipt layers in this fake device, then use the unchanged
    # R8 and R7 operators to demonstrate that R9 has preserved their paths.
    $r7=Read-Local $source7;$r6=Read-Local $source6;$m7=Read-Local (Join-Path $olderBundle 'manifest.json');$m6=Read-Local (Join-Path $base6Bundle 'manifest.json')
    $work7=Join-Path $area 'p7';$records7=Join-Path $work7 'deployments';$file7=Clone-EarlierReceipt $source7 $records7
    $records6=Join-Path $area 'r6';$file6=Clone-EarlierReceipt $source6 $records6
    foreach ($e in $r7.Baseline) {
        $back=Join-Path $base6Bundle $e.ActualName;Assert ((File-Hash $back) -ceq $e.SHA256) 'Wrong older R6 backup'
        $dir=Join-Path $patches $e.Folder;$null=New-Item -ItemType Directory -Force -Path $dir;Copy-Item -LiteralPath $back -Destination (Join-Path $dir $e.DisabledName)
    }
    foreach ($e in $r6.Baseline) {
        $back=$e.Backup
        if (-not (Test-Path -LiteralPath $back)) {
            if ($e.Module -ceq 'main') {$back=Join-Path 'D:\RE4\mods\crm-p2' $e.ActualName}
            else {$back=(Get-ChildItem -LiteralPath 'D:\RE4\ref\gyro_user' -Recurse -File -Filter $e.ActualName|Where-Object {(File-Hash $_.FullName) -ceq $e.SHA256}|Select-Object -First 1).FullName}
        }
        Assert ($back -and (File-Hash $back) -ceq $e.SHA256) 'Wrong original five-file backup'
        $dir=Join-Path $patches $e.Folder;$null=New-Item -ItemType Directory -Force -Path $dir;Copy-Item -LiteralPath $back -Destination (Join-Path $dir $e.DisabledName)
    }
    $op8=Join-Path $oldBundle 'implementation\deploy_r8_session.ps1';$p8=Join-Path $oldWork 'deployment-plan.json';Save-Local $p8 (Earlier-Plan $old $oldBundle $op8 $olderBundle $file7 $records7)
    & $op8 -Action Rollback -PlanPath $p8|Out-Null;Physical $m7
    $op7=Join-Path $olderBundle 'implementation\deploy_r7_session.ps1';$p7=Join-Path $work7 'deployment-plan.json';$j=Earlier-Plan $m7 $olderBundle $op7 $base6Bundle $file6 $records6;$j.five_baseline_receipt=$source5;$j.five_baseline_receipt_sha256=File-Hash $source5;Save-Local $p7 $j
    & $op7 -Action Rollback -PlanPath $p7|Out-Null;Physical $m6
    & $op7 -Action Original -PlanPath $p7|Out-Null
    $active=@(Get-ChildItem -LiteralPath $patches -File -Recurse|Where-Object {$_.Name -cmatch '^[0-9a-fA-F]{2,64}\.ips$'});Assert ($active.Count -eq 5) 'Underlying original active count differs'
    foreach($e in $r6.Baseline){Assert ((File-Hash (Join-Path (Join-Path $patches $e.Folder) $e.ActualName)) -ceq $e.SHA256) 'Underlying original bytes differ'}
    $before=[MtpP3Fixture]::ComCalls;No-Mutation {$null=Rejected {Execute Install} 'retired R8 transaction'};Assert ([MtpP3Fixture]::ComCalls -eq $before) 'Retired upstream receipt reached device'
}
