"""Prepare independent equivalent-compaction candidates from frozen R1 sources."""
from pathlib import Path
import hashlib,json,re,shutil,sys
O=Path(__file__).parent
F=Path(r'D:\RE4\mods\crm-p3-r1\implementation')
def read(n):return (F/n).read_text()
def replace_once(s,a,b):
    assert s.count(a)==1,(a[:80],s.count(a))
    return s.replace(a,b)
def masks(s,prefix,ptr,flags,mask,fail):
    old=f'''    ldr w{flags}, [{ptr}]
    mov w{mask}, #0x9060
    movk w{mask}, #0x1414, lsl #16
    tst w{flags}, w{mask}
    b.ne {fail}
    ldr w{flags}, [{ptr}, #4]
    mov w{mask}, #0xa002
    movk w{mask}, #0x1064, lsl #16
    tst w{flags}, w{mask}
    b.ne {fail}
    ldr w{flags}, [{ptr}, #8]
    mov w{mask}, #0x8000
    movk w{mask}, #0x4000, lsl #16
    tst w{flags}, w{mask}
    b.ne {fail}
    ldr w{flags}, [{ptr}, #0xc]
    tst w{flags}, #0x800
    b.ne {fail}'''
    new=f'''    // Same sixteen flag bytes/masks, paired as two 64-bit reads.
    ldr x{flags}, [{ptr}]
    ldr x{mask}, {prefix}_mask01
    tst x{flags}, x{mask}
    b.ne {fail}
    ldr x{flags}, [{ptr}, #8]
    ldr x{mask}, {prefix}_mask23
    tst x{flags}, x{mask}
    b.ne {fail}'''
    out=replace_once(s,old,new)
    out+=f'''\n{prefix}_mask01: .word 0x14149060, 0x1064a002
{prefix}_mask23: .word 0x40008000, 0x00000800
'''
    return out
shared=masks(read('shared-main.S'),'crm_flags','x2',3,8,'crm_gate_fail')
old='''    fcmp s0, s1
    b.le crm_wrap_low
    fadd s1, s1, s1
    fsub s0, s0, s1
    ret
crm_wrap_low:
    fneg s2, s1
    fcmp s0, s2
    b.ge crm_wrap_done
    fadd s1, s1, s1
    fadd s0, s0, s1
crm_wrap_done:
    ret'''
new='''    fabs s2, s0
    fcmp s2, s1
    b.le crm_wrap_done
    fadd s1, s1, s1
    fneg s2, s1
    fcmp s0, #0.0
    fcsel s1, s1, s2, gt
    fsub s0, s0, s1
crm_wrap_done:
    ret'''
shared=replace_once(shared,old,new)
# Keep the two u64 literal pairs naturally aligned without padding: insert
# after the single pi word, before the existing two_pi word. Main starts fixed.
lit='crm_flags_mask01: .word 0x14149060, 0x1064a002\ncrm_flags_mask23: .word 0x40008000, 0x00000800\n'
shared=replace_once(shared,lit,'')
shared=replace_once(shared,'crm_two_pi:          .word 0x40c90fdb',lit+'crm_two_pi:          .word 0x40c90fdb')
gyro=read('gyro-main.S')
for name,delta in [('gyro_pitch','0x784'),('gyro_yaw','0x780'),('gyro_overflow','0x780'),('gyro_alt_pitch','0x784'),('gyro_alt_yaw','0x780')]:
    old=f'''{name}:
    adrp x16, 0xb2c000
    ldr w17, [x16, #0x794]
    cbz w17, {name}_replay
    ldr s31, [x16, #{delta}]
    fabs s30, s31
    fmov s29, #16.0
    fcmp s30, s29
    b.hi {name}_replay'''
    kind='pitch' if delta=='0x784' else 'yaw'
    new=f'''{name}:
    adr x17, {name}_resume
    b gyro_load_{kind}
{name}_resume:
    cbz w16, {name}_replay'''
    gyro=replace_once(gyro,old,new)
load='''// Shared branch-only gyro fetch. x17 holds a local resume PC, never LR.
// Uses the same audited x16/x17 and s29..s31 scratch bank; x30/SP untouched.
// Preserve the original active-then-delta load order, including inactive paths.
gyro_load_pitch:
    adrp x16, 0xb2c000
    ldr w16, [x16, #0x794]
    cbz w16, gyro_load_return
    adrp x16, 0xb2c000
    ldr s31, [x16, #0x784]
    b gyro_load_check
gyro_load_yaw:
    adrp x16, 0xb2c000
    ldr w16, [x16, #0x794]
    cbz w16, gyro_load_return
    adrp x16, 0xb2c000
    ldr s31, [x16, #0x780]
gyro_load_check:
    fabs s30, s31
    fmov s29, #16.0
    fcmp s30, s29
    cset w16, ls
gyro_load_return:
    br x17

'''
gyro=replace_once(gyro,'gyro_sdk_signature: .word',load+'gyro_sdk_signature: .word')
aim=masks(read('aim-subsdk.S'),'aim_flags','x8',9,10,'aim_fail')
lit='aim_flags_mask01: .word 0x14149060, 0x1064a002\naim_flags_mask23: .word 0x40008000, 0x00000800\n'
aim=replace_once(aim,lit,'')
aim=replace_once(aim,'// Pure bounded consumer gate.',lit+'\n// Pure bounded consumer gate.')
util=read('asm_util.py')
old="def absolute(reg,offset,base='x25'):\n    return f'movz {reg}, #{offset&65535}\\nmovk {reg}, #{offset>>16}, lsl #16\\nadd {reg}, {base}, {reg}'"
new="""def absolute(reg,offset,base='x25'):
    # Equivalent modulo-2^64 address formation, no NZCV changes. Each ADD's
    # immediate is independently encodable. Preserve the legacy fallback for
    # aliased source/destination registers; all seven current uses are distinct.
    if 0 <= offset <= 0xffffff and reg != base:
        return f'add {reg}, {base}, #{offset>>12}, lsl #12\\nadd {reg}, {reg}, #{offset&4095}'
    return f'movz {reg}, #{offset&65535}\\nmovk {reg}, #{offset>>16}, lsl #16\\nadd {reg}, {base}, {reg}'"""
util=replace_once(util,old,new)
candidates={'shared-main.S':shared,'gyro-main.S':gyro,'aim-subsdk.S':aim,'asm_util.py':util}
for name,source in candidates.items():(O/('space-'+name)).write_text(source,encoding='utf-8')
V=O/'space-validation'
for variant in ('original','candidate'):
    d=V/variant;d.mkdir(parents=True,exist_ok=True)
    for p in F.iterdir():
        if p.suffix in ('.S','.py'):shutil.copyfile(p,d/p.name)
    if variant=='candidate':
        for name,source in candidates.items():(d/name).write_text(source,encoding='utf-8')
manifest={'frozen_source_directory':str(F),'variant_directory':str(V),'changes':{}}
for name,source in candidates.items():
    manifest['changes'][name]={'frozen_sha256':hashlib.sha256((F/name).read_bytes()).hexdigest(),'candidate_sha256':hashlib.sha256((O/('space-'+name)).read_bytes()).hexdigest()}
manifest['macro_replacements']=[{'source':'aim-subsdk.S','line':i,'instruction':line.strip()} for i,line in enumerate(aim.splitlines(),1) if line.strip().startswith('MAIN ') and int(line.strip()[5:].split(',')[1],0)<=0xffffff]
(O/'space-candidates.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps(manifest,indent=2))
