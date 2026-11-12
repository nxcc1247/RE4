from pathlib import Path
import hashlib,json,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).parent;raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
sha=hashlib.sha256(raw).hexdigest();assert sha=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
ranges=[('standard gun phase dispatch + reload/lower',0x31cc60,0x31d440),
 ('raise forced-position sub3: DO NOT enable displacement',0x31da10,0x31dbb0),
 ('native lower transition',0x31dcb0,0x31ddd0),
 ('reload request held/pressed predicate',0x316b00,0x316b64),
 ('native weapon-camera selection predicate',0x317630,0x317708),
 ('actual aim-button predicate',0x338230,0x338328),
 ('default gun held virtual',0x2d5f40,0x2d5f54),
 ('weapon state5 reload dispatch',0x2e8590,0x2e8620),
 ('default gun reload event and ammo call',0x2d5ad0,0x2d5bf4),
 ('weapon vertical camera output',0x33cb00,0x33cb98),
 ('chase camera entry',0x1220c,0x12244),
 ('attached-model camera mode11 assignment',0x12320,0x12408),
 ('QFPS routes aim phases to weapon pitch',0x19bc4,0x19bf4),
 ('common collision insertion',0x311768,0x311840)]
c=Cs(CS_ARCH_ARM64,CS_MODE_ARM);lines=[f'SHA256={sha}','All offsets flat; IPS=flat+100.']
for name,a,z in ranges:
 lines.append(f'\n## {name}: {a:08X}..{z:08X}')
 for i in c.disasm(raw[a:z],a):lines.append(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic:8} {i.op_str}')
(O/'reload-native-evidence.asm.txt').write_text('\n'.join(lines)+'\n')
tables={}
for name,a,n,relative in [('phase',0xb09758,5,False),('raise',0xb09780,4,False),
 ('ready',0xb097a0,5,False),('fire',0xb097c8,2,False),
 ('reload_mode0',0xa0af18,4,True),('reload_mode1',0xa0af28,4,True)]:
 tables[name]={'address':hex(a),'targets':[hex(a+struct.unpack_from('<i',raw,a+4*i)[0] if relative else struct.unpack_from('<Q',raw,a+8*i)[0]) for i in range(n)]}
out={'source_sha256':sha,'tables':tables,
 'default_weapon_vtable':{'base':'0xB04FB0','reload_slot_68':hex(struct.unpack_from('<Q',raw,0xb05018)[0]),'held_slot_A8':hex(struct.unpack_from('<Q',raw,0xb05058)[0])},
 'reload_threshold_table_A0A7CC':[list(struct.unpack_from('<3f',raw,0xa0a7cc+i*12)) for i in range(6)],
 'reload_camera_flag':'main+1265A51, usually cleared by316B00; nonzero excludes phase4 from317630 weapon-pitch path',
 'direct_root_position_stores_in_31D020':[hex(i.address) for i in c.disasm(raw[0x31d020:0x31d440],0x31d020) if i.mnemonic.startswith('st') and any(x in i.op_str for x in ('[x19, #0xa4]','[x19, #0xa8]','[x19, #0xac]'))],
 'limits':['Native asset animation effects require runtime clips; no full asset decoder execution claimed','Mode11 is not the unique ordinary aim camera; modeA must be admitted']}
(O/'reload-native-evidence.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
