"""Read-only, reproducible P3 aim movement evidence; all offsets are flat."""
from pathlib import Path
import hashlib, json, struct, sys
sys.path.insert(0, r'D:\RE4\work\codex\pydeps')
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

ROOT = Path(__file__).resolve().parent
BINARY = Path(r'D:\RE4\game\main_102_flat.bin')
data = BINARY.read_bytes()
sha = hashlib.sha256(data).hexdigest()
assert sha == 'c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
ranges = {
    'common_player_update': (0x311654, 0x311890),
    'fix_part_compensation': (0x2B5760, 0x2B582C),
    'native_apply_motion_delta': (0x2B86A0, 0x2B86FC),
    'rotate_vector_no_translation': (0x279AB0, 0x279B14),
    'sync_world_parts': (0x2B6DB0, 0x2B6E94),
    'object_collision_entry': (0xB6E0, 0xB83C),
    'scene_collision_entry': (0x7760, 0x781C),
    'scene_collision_floor_adjustment': (0x7AE0, 0x7CA0),
    'native_player_delta_caller': (0x32BAA0, 0x32BAE0),
    'aim_dispatch': (0x30E170, 0x30E1DC),
    'common_weapon_state': (0x31CC60, 0x31CCC0),
    'ready_and_fire_dispatch': (0x31CE30, 0x31D020),
    'ready_substates': (0x31DBB0, 0x31DCB0),
    'fire_init_and_recovery': (0x31DDD0, 0x31E100),
    'legacy_aim_input': (0x33DF80, 0x33E6C4),
    'alternate_aim_input': (0x33E6D0, 0x33EBE4),
    'input_pre_remap': (0x25FDBC, 0x260180),
    'optional_logical_stick_remap': (0x260180, 0x2605D4),
    'raw_pad_copy_normalize': (0x25F7B4, 0x25FA60),
    'npad_acquire_convert': (0x220B40, 0x220C7C),
    'fullkey_converter': (0x221040, 0x2214B0),
    'handheld_converter': (0x2214E0, 0x221980),
    'joydual_converter': (0x221980, 0x221E30),
    'npad_plt': (0x654550, 0x654580),
}
out = [f'Source: {BINARY}', f'SHA256: {sha}', 'Offsets: flat; IPS adds 0x100.']
for name, (start, end) in ranges.items():
    out.append(f'\n### {name}: {start:08X}..{end:08X} exclusive')
    out.extend(f'{i.address:08X} {i.bytes.hex():8s} {i.mnemonic:8s} {i.op_str}'
               for i in cs.disasm(data[start:end], start))
(ROOT / 'aim-movement-evidence.asm.txt').write_text('\n'.join(out)+'\n', encoding='utf-8')

hooks = {}
for addr in (0x311778,0x260164,0x33E0E4,0x33E0F8,0x33E7A4,0x33E7B8,
             0x33E2AC,0x33E384,0x33E810,0x33E8D0):
    i = next(cs.disasm(data[addr:addr+4],addr))
    hooks[hex(addr)] = {'original':i.bytes.hex(), 'instruction':i.mnemonic+' '+i.op_str,
                       'resume':hex(addr+4),'ips':hex(addr+0x100)}
tables = {hex(a):[hex(struct.unpack_from('<Q',data,a+i*8)[0]) for i in range(n)]
          for a,n in ((0xB09758,5),(0xB09780,4),(0xB097A0,5),(0xB097C8,2))}
got = {hex(a):hex(struct.unpack_from('<Q',data,a)[0]) for a in
       (0xB25D78,0xB25D88,0xB25DA0,0xB25DC0,0xB25DD0,0xB27150,
        0xB27160,0xB27190,0xB27D00,0xB27D78,0xB27D90)}
callers = []
for addr in range(0,0x655850,4):
    op = struct.unpack_from('<I',data,addr)[0]
    if op >> 26 != 0b100101: continue
    imm=op&0x3ffffff
    if imm&(1<<25): imm-=1<<26
    if addr+(imm<<2)==0x2B86A0: callers.append(hex(addr))
result = {'binary':str(BINARY),'sha256':sha,'coordinate':'flat',
          'hooks':hooks,'tables':tables,'got':got,'native_delta_callers':callers,
          'ranges':{k:[hex(x) for x in v] for k,v in ranges.items()}}
(ROOT/'aim-movement-evidence.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'sha256':sha,'hooks':len(hooks),'native_delta_callers':len(callers),
                  'asm_lines':len(out)},indent=2))
