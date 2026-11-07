"""Original module initialization/GOT installation and ASLR-independent RTLD anchor.
Only the symbol-relocation walk is excluded by zeroing its count fields AFTER
the real980 initializer; F70 and its GOT-install tail run unmodified.
"""
from pathlib import Path
import hashlib,json,struct,sys,itertools
sys.path[:0]=[r'D:\RE4\work\codex\pydeps',str(Path(__file__).parent)]
from asm_util import assemble
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn import arm64_const as R
O=Path(__file__).parent;rtld=(O/'rtld-r3-flat.bin').read_bytes();main=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
audit=json.loads((O/'rtld-r3-audit.json').read_text());cases=[]
resolver,_=assemble(['''
    add x8, x0, #0xb24, lsl #12
    ldr x8, [x8, #0xce0]
    cbz x8, rtld_missing
    add x8, x8, #0x3cc
    ldr w9, [x8]
    mov w10, #0x5243
    movk w10, #0x3354, lsl #16
    cmp w9, w10
    b.ne rtld_missing
    add x0, x8, #4
    ret
rtld_missing:
    mov x0, xzr
    ret
'''],0)
for mb,rb in ((0x10000000,0x60000000),(0x7100000000,0x7000000000),(0x100000000,0x180000000)):
 u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(mb,0x1d00000);u.mem_write(mb,main)
 u.mem_map(rb,0x10000);u.mem_write(rb,rtld)
 sp=mb+0x1c00000;stop=mb+0x1c10000;entry=mb+0x1800000;obj=mb+0xb2d000
 u.mem_write(entry,resolver)
 def put(a,f,v):u.mem_write(a,struct.pack('<'+f,v))
 def get(a,f):return struct.unpack('<'+f,u.mem_read(a,struct.calcsize('<'+f)))[0]
 # Apply only actual RTLD relative relocations to establish its private GOT.
 for rel in audit['rtld']['relocations']:
  if rel['type']==1027:put(rb+rel['dest'],'Q',rb+rel['addend'])
 def call(pc,args=(),count=100000):
  for i,a in enumerate(args):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),a)
  u.reg_write(R.UC_ARM64_REG_SP,sp);u.reg_write(R.UC_ARM64_REG_LR,stop)
  u.emu_start(pc,stop,count=count)
  assert u.reg_read(R.UC_ARM64_REG_PC)==stop,hex(u.reg_read(R.UC_ARM64_REG_PC))
  assert u.reg_read(R.UC_ARM64_REG_SP)==sp
  return u.reg_read(R.UC_ARM64_REG_X0)
 # Full original module initializer reads actual main MOD0 dynamic table.
 call(rb+0x980,(obj,mb,0,mb+audit['main']['mod0']['dynamic']))
 assert get(obj+0x20,'Q')==mb
 assert get(obj+0x78,'Q')==mb+0xb24cd0
 # Defer symbol relocation loops, not the GOT installer or module constructor.
 for offset in (0x38,0x80,0x88,0x90,0x98):put(obj+offset,'Q',0)
 put(rb+0x19a0,'I',0x33545243)
 before=bytes(u.mem_read(rb+0x19a0,0x660))
 call(rb+0xf70,(obj,1))
 assert get(mb+0xb24cd8,'Q')==obj
 assert get(mb+0xb24ce0,'Q')==rb+0x15d4
 assert bytes(u.mem_read(rb+0x19a0,0x660))==before
 # Actual main PLT0 branches through the installed permanent resolver slot.
 u.reg_write(R.UC_ARM64_REG_SP,sp);u.reg_write(R.UC_ARM64_REG_LR,stop)
 u.emu_start(mb+0x653c40,rb+0x15d4,count=100)
 assert u.reg_read(R.UC_ARM64_REG_PC)==rb+0x15d4
 assert u.reg_read(R.UC_ARM64_REG_X16)==mb+0xb24ce0
 assert call(entry,(mb,))==rb+0x19a4
 # Resolving/replacing every individual import does not change GOT[2].
 got=mb+0xb24cd0
 for i in range(3,450):put(got+i*8,'Q',mb+0x1230+i*4)
 assert call(entry,(mb,))==rb+0x19a4
 # Original RTLD startup's own BSS-clear extent also leaves RX tail intact.
 call(rb+0x17cc,(rb+0x32a0,0,0x100))
 assert bytes(u.mem_read(rb+0x19a0,0x660))==before
 assert call(entry,(mb,))==rb+0x19a4
 put(rb+0x19a0,'I',0);assert call(entry,(mb,))==0
 put(rb+0x19a0,'I',0x33545243);put(mb+0xb24ce0,'Q',0);assert call(entry,(mb,))==0
 cases.append({'main':hex(mb),'rtld':hex(rb),'real_module_init':True,'real_got_install':True,
               'actual_plt0':True,'after_all_import_slots_replaced':True,'own_bss_clear_preserves_tail':True,
               'missing_patch_and_null_resolver_rejected':True})
out={'passed':True,'cases':cases,'resolver_demo_bytes':len(resolver),'anchor_slot':'main+B24CE0',
 'anchor_runtime_value':'rtld+15D4','helper_header_delta':'3CC','helper_start':'rtld+19A0',
 'original_module_initializer':'rtld+980 full','original_got_installer':'rtld+F70 full with relocation-counts zeroed to exclude unrelated symbol binding',
 'limits':['No OS page-permission syscall is emulated; RX mapping follows loader evidence','Runtime symbol-relocation loop skipped; GOT installer and constructor instructions are native','No device runtime map captured']}
(O/'rtld-r3-native-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
