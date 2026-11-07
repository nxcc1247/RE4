"""Record observed installation, without changing the frozen release bundle."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,hashlib,shutil
O=Path(__file__).parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
write=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
now=datetime.now(timezone(timedelta(hours=8))).isoformat()
session=Path((O/'current-upgrade.txt').read_text(encoding='utf-8-sig').strip())
meta=read(session/'session.json')
assert meta['State']=='r2-installed-and-independently-readback-verified'
receipt_path=Path(meta['NextReceipt']);receipt=read(receipt_path)
assert receipt['State']=='installed-and-readback-verified' and receipt['Bundle']=='RE4-CRM-P3R2'
manifest_path=Path(r'D:\RE4\mods\crm-p3-r2\manifest.json');manifest=read(manifest_path)
assert hashlib.sha256(manifest_path.read_bytes()).hexdigest()==receipt['ManifestSHA256']
assert receipt['ManifestSHA256']=='773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6'
active=[x for x in read(session/'r2-post-install-status.json') if x['Active']]
assert len(active)==3
for m in manifest['modules']:
    assert len([x for x in active if x['Module']==m['name'] and x['Folder']=='RE4-CRM-P3R2'
       and x['SHA256']==m['patch_sha256'] and x['ActualName']==m['patch_file'] and x['Bytes']==m['patch_size']])==1
key=lambda x:tuple(x[k] for k in ('Module','Folder','ActualName','SHA256','Bytes'))
assert sorted(map(key,receipt['Baseline']))==sorted(map(key,read(session/'r1-receipt-before.json')['Baseline']))
progress=read(O/'hardware-test-progress.json')
progress.update(status='installed and independently readback verified; hardware functional testing pending',
 updated_at=now,transaction=receipt['Id'],receipt=str(receipt_path),installed_at=receipt['InstalledAt'],
 upgrade_session=str(session),hardware_verified=False)
write(O/'hardware-test-progress.json',progress)
write(receipt_path.parent/'hardware-test-progress.json',progress)
plan=read(O/'deployment-plan.json');plan.update(status='completed with independent device readback',
 completed_at=now,session=str(session),receipt=str(receipt_path),transaction=receipt['Id'])
write(O/'deployment-plan.json',plan)
revision=read(O/'revision-plan.json');revision.update(status='R2 installed; game testing pending',updated_at=now,
 hardware='Only R2 three modules active; R1 rolled back; no R2 gameplay acceptance yet',
 transaction=receipt['Id'],receipt=str(receipt_path))
write(O/'revision-plan.json',revision)
delivery=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
(delivery/'RE4-CRM-P3R2-STATUS.txt').write_text(
 'CRM-P3R2 已安装，三模块独立回读通过；游戏内功能仍待用户验证。冻结ZIP及manifest不改写。\n'+
 json.dumps(progress,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
entry=f'''### {now[:16].replace('T',' ')} · Codex · P3R2安装和独立回读完成，开始集中实机验证

- 冻结R1 Rollback成功，原事务573b200f42954232bafaad7cc2ce0053现为baseline-restored；独立Status逐路径、文件名、大小、SHA256确认五份P2/旧辅助模块基线准确恢复。随后同次DBI连接安装冻结R2，事务`{receipt['Id']}`，InstalledAt `{receipt['InstalledAt']}`。
- R2独立Status确认仅`RE4-CRM-P3R2`的main/sdk/subsdk0三文件活动，三份大小/hash均匹配manifest `773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6`；R1/P3/P2及旧体感没有与R2同时活动。R2 receipt中的五份Baseline与原R1基线完全一致。
- receipt `{receipt_path}`；升级证据 `{session}`。事务目录已保存冻结manifest/安装器、独立Status及hardware-test-progress。发布ZIP/manifest保持冻结，hardware_verified仍false。
- 现在让用户退出DBI并完全重启RE4，集中核对：①空地相机取景、俯仰位置联动/松手保持、普通走跑；②常规枪械右杆与体感瞄准、八向移动瞄准/试射；③移动换弹及方向切换、松开举枪后的换弹衔接、完成后弹药和射击。未测项明确未测，再按反馈优化或继续地形/恢复组。Little Code Sauce保持当前R2，不并发替换。

'''
collab=Path(r'D:\RE4\COLLAB.md');body=collab.read_text(encoding='utf-8');marker='## 日志（新的写在最上面）\n'
assert body.count(marker)==1
collab.write_text(body.replace(marker,marker+'\n'+entry,1),encoding='utf-8')
print(json.dumps(dict(status=progress['status'],transaction=receipt['Id'],receipt=str(receipt_path),
 installed_at=receipt['InstalledAt'],active_modules=3,hardware_verified=False),ensure_ascii=False,indent=2))
