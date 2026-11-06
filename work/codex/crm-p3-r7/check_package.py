"""Verify the final artifacts against the original game and the requested R6 scope."""
import hashlib
import importlib.util
import json
import struct
from pathlib import Path

from prepare_workspace import WORK, BASE_ID, BUNDLE as OLD_BUNDLE, OUT, read, sha

spec=importlib.util.spec_from_file_location('release',WORK/'release-loader.py')
release=importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def verify_callback(base, symbols):
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
    from unicorn import arm64_const as reg
    uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    uc.mem_map(base,0x656000)
    uc.mem_write(base,release.patched['main'][:0x656000])
    packet=base+0x700000
    uc.reg_write(reg.UC_ARM64_REG_X22,packet)
    uc.emu_start(base+symbols['reticle_queue'],base+0x4f4790,count=1000)
    assert uc.reg_read(reg.UC_ARM64_REG_PC)==base+0x4f4790
    assert uc.reg_read(reg.UC_ARM64_REG_X2)==base+symbols['reticle_packet_draw']
    assert uc.reg_read(reg.UC_ARM64_REG_X1)==packet and uc.reg_read(reg.UC_ARM64_REG_X0)==13


def verify_changes(row):
    name=row['name']
    original=release.paths[name].read_bytes()
    final=release.patched[name]
    nso=(WORK.parents[2]/'game/upd_exefs'/name).read_bytes()
    assert sha(nso)==row['source_nso_sha256'] and nso[0x40:0x60].hex().upper()==row['module_id']
    cursor=0
    for change in sorted(row['changes'],key=lambda c:int(c['flat'],16)):
        start=int(change['flat'],16)
        end=start+change['bytes']
        assert cursor<=start<end<=len(original)
        assert original[cursor:start]==final[cursor:start]
        assert sha(original[start:end])==change['original_sha256'] and sha(final[start:end])==change['new_sha256']
        cursor=end
    assert original[cursor:]==final[cursor:]


def run():
    m=release.manifest
    assert m['id']=='RE4-CRM-P3R7' and m['previous_manifest_sha256']==BASE_ID and len(m['modules'])==4
    for row in m['modules']:
        verify_changes(row)
    old=read(OLD_BUNDLE/'manifest.json')
    kept=[]
    for name,identity in m['assembly_sha256'].items():
        assert sha((WORK/name).read_bytes())==identity
        if old['assembly_sha256'].get(name)==identity:
            kept.append(name)
    for name in ('ground-main-islands.S','layer-rtld.S','moving-aim.S','right-radial.S','route-r-buttons.S','weapon-main.S','camera-r4-auto.S'):
        assert name in kept,name
    assert (WORK/'ground-islands.json').read_bytes()==(OLD_BUNDLE/'evidence/ground-islands.json').read_bytes()
    assert release.bins['rtld'][4:]==(WORK.parent/'crm-p3-r6/integrated-rtld.bin').read_bytes()[4:]
    assert release.bins['sdk'][:516]==(WORK.parent/'crm-p3-r6/integrated-sdk.bin').read_bytes()[:516]
    assert struct.unpack_from('<I',release.bins['sdk'],516)[0]==0x374d5243
    assert struct.unpack_from('<I',release.bins['subsdk0'])[0]==0x374d5243
    assert struct.unpack_from('<I',release.bins['rtld'])[0]==0x37525443
    symbols=read(WORK/'r4-islands.json')['symbols']
    for address,label in ((0x21d278,'reticle_camera_tail'),(0x292a68,'ground_heel')):
        dst=symbols.get(label,read(WORK/'ground-islands.json')['symbols'].get(label))
        assert struct.unpack_from('<I',release.patched['main'],address)[0]==(0x94000000|(((dst-address)//4)&0x03ffffff))
    assert struct.unpack_from('<I',release.patched['main'],symbols['reticle_callback_offset'])[0]==symbols['reticle_packet_draw']
    for base in (0x7100000000,0x100000000,0x7163490000):
        verify_callback(base,symbols)
    assert release.patched['main'][0x2e89f0:0x2e89f4]==bytes.fromhex('00430091')
    state=read(WORK/'r7-state-scan.json')
    assert state['passed'] and state['main']['ranges']['r7_combined_state']['end_exclusive']==m['state']['end_exclusive']
    assert sha((WORK/'r4-islands.json').read_bytes())==m['r4_islands']['map_sha256']
    release.assert_unchanged()
    report=dict(passed=True,actual_package=release.meta,script_sha256=sha(Path(__file__).read_bytes()),
                retained_assembly=sorted(kept),unchanged_ground_slots=True,callback_aslr_bases=3,
                original_bytes_outside_declared_changes_unchanged=True,
                limits=['Actual GPU output and real-room camera motion require a console.'])
    (WORK/'package-check.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Verified all four actual IPS, original game, ground support and relocated HUD callback.')


if __name__=='__main__':
    run()
