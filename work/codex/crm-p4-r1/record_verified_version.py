"""Prepare the explicitly scoped local Git file list after package verification."""
from pathlib import Path
import json
from prepare_workspace import WORK,PROJECT,OUT,sha,read

def append_section(path,marker,body):
    old=path.read_bytes()
    heading=marker.encode('utf-8')
    if heading in old:return
    eol=b'\r\n' if b'\r\n' in old else b'\n'
    path.write_bytes(old+eol+heading+eol+body.encode('utf-8').replace(b'\n',eol)+eol)

def main():
    release=read(WORK/'release.json')
    frozen=read(OUT/'FROZEN.json')
    assert sha((OUT/'manifest.json').read_bytes())==frozen['manifest_sha256']==release['manifest_sha256']
    archive=Path(release['archive'])
    assert archive.is_file() and sha(archive.read_bytes())==release['zip_sha256']
    checks=read(WORK/'release-checks.json')
    formal=read(WORK/'operator-review/operator-final-verification.json')
    assert formal['passed'] and formal['manifest_sha256']==release['manifest_sha256']
    count=len(checks['actual_reports'])
    # Track inputs, proofs and operator records. Large reproducible maps and
    # native-derived material belong in the local exported bundle.
    exclude={'ground-islands.json','r4-islands.json','r4-islands-audit.json','layout.json',
             'integrated-main-symbols.json','integrated-sdk-symbols.json','integrated-subsdk0-symbols.json','integrated-rtld-symbols.json'}
    generated={'asm_util.py','build_ground_islands.py','build_layout.py','build_patch.py','build_r4_islands.py','release-loader.py'}
    keep=set(checks['sources'])|set(checks['support'])|set(checks['actual_reports'])
    keep.update({'release.json','deployment-plan.json','release-manifest.json','tested-build-manifest.json','release-checks.json',
                 'RELEASE-NOTES.txt','TEST-CHECKLIST.txt','RELEASE-SOURCES.txt',
                 'operator-review/operator-final-verification.json','operator-review/installer-p4r1-operator-results.json'})
    keep-=exclude|generated
    for name in keep:
        p=WORK/name
        assert p.is_file() and p.suffix.lower() in {'.s','.ps1','.py','.txt','.md','.json'},name
        assert len(p.read_bytes())<15_000_000 and not any(s in name.lower() for s in ('private-','credential','passkey')),name
    root='/work/codex/crm-p4-r1'
    explicit='\n'.join('!'+root+'/'+name for name in sorted(keep))
    append_section(PROJECT/'.gitignore','# P4R1 verified source and report allow-list.',explicit)
    paths=['.gitignore','COLLAB.md','VERSIONING.md']+[root[1:]+'/'+n for n in sorted(keep)]
    (WORK/'git-scope.txt').write_bytes(('\n'.join(paths)+'\n').encode('utf-8'))
    append_section(PROJECT/'VERSIONING.md','P4R1 已完成离线发布。',
                   f'本地正式清单为 `{release["manifest_sha256"]}`，{count} 份实际补丁报告和 {formal["formal_cases"]} 项正式安装／回滚模拟通过。修订覆盖 Leon 的手枪起手、体感早期输入、肩部取景、右杆动作交接和拔刀方向。安装包和哈希见 `work/codex/crm-p4-r1/release.json`。主机安装状态以协作日志的最新实机收据为准。')
    import datetime
    stamp=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
    journal=PROJECT/'COLLAB.md';raw=journal.read_bytes()
    title=f'### {stamp} · Codex · P4R1 离线冻结，交给 Little Code Sauce 执行实机升级'
    modules=read(OUT/'manifest.json')['modules']
    instructions=[
        title,'',
        f'- 正式包目录 `{OUT}`，正式清单 `{release["manifest_sha256"]}`。{count} 份执行真实补丁的报告均绑定同一份测试清单 `{frozen["tested_build_manifest_sha256"]}`，同一组四模块通过 {formal["formal_cases"]} 项正式安装／回滚模拟。',
        f'- 交付 `{archive}`，ZIP SHA-256 `{release["zip_sha256"]}`。待升级来源是 Switch 上的 R9，沿用其实际事务和核对过的回滚备份。主机尚未安装 P4R1。',
        '- 已在电脑完成部署计划与 Prepare。执行人请在用户完全退出 RE4、已打开 DBI → Run MTP responder 后运行本版 `deploy_p4r1_session.ps1 -Action Install`。按本版计划切换四件，只处理此次 R9/P4R1 文件；独立回读以正式清单为准，及时通知可退出 DBI。',
        '- 如需撤回，运行本版 `deploy_p4r1_session.ps1 -Action Rollback`，恢复 R9 的四个原件。把实际设备收据和游戏内结果另写新日志。',
        '- 游戏内优先在空地向左上／右下看，拔刀、挥刀、收刀，分别松开和持续拨右杆；再测手枪轻体感起手、持稳和取景，接着做一次体术、受击和同房间开门。翻越护栏为已正常的对照，Ada 按用户安排延期。',
        '- 四个应启用的 IPS 的 SHA-256 如下。',
        *[f'  - {m["name"]}  `{m["patch_sha256"]}`' for m in modules],'','']
    eol=b'\r\n' if b'\r\n' in raw else b'\n'
    anchor='## 日志（新的写在最上面）'.encode()+eol+eol
    assert raw.count(anchor)==1
    if release['manifest_sha256'].encode() not in raw:
        journal.write_bytes(raw.replace(anchor,anchor+eol.join(x.encode() for x in instructions)))
    print(len(keep),'engineering files selected;',count,'runtime reports')

if __name__=='__main__':main()
