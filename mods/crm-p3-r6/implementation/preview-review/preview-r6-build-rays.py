"""Regenerate only the bounded weapon data at the end of preview-r6-main.S.

Each row is a weapon-local first-visible ray, derived from the original gun
marker and hand, under the identity weapon-root guard. The second pass is an
independent actual first-visible pose for edge/depth agreement, never a cached
world impact. Literal words need not remain contiguous after island placement.
"""
from pathlib import Path
import json
import re
import struct

HERE = Path(__file__).resolve().parent
source = HERE / 'preview-r6-main.S'
metadata = json.loads((HERE.parent/'weapons-review/preview-support/weapon-beam-results.json').read_text())
first04 = (0x3ac697be,0xbf7f8fd6,0xbd6f7ab1,0xc339c267,0xbc4332be,0xbd6f8997,
           0x3f7f8b2f,0x44b0050a,0xbf7ffb50,0xba55d67f,0xbc4450fb,0x43dc05a1)
guard04 = (0xbb45117f,0xbf7eb950,0xbdcc240c,0xc338a664,0xbc19953f,0xbdcc136a,
           0x3f7eb6f2,0x44b049ec,0xbf7ffcdb,0x3b80a90f,0xbc13e8fd,0x43ddbb70)

def local(words,marker):
    matrix = struct.unpack('<12f',struct.pack('<12I',*words))
    start = [sum(matrix[4*r+i]*marker[i] for i in range(3))+matrix[4*r+3] for r in range(3)]
    bore = [-50000*matrix[4*r] for r in range(3)]
    return struct.unpack('<6I',struct.pack('<6f',*start,*bore))

def build():
    rows = {'04_first':local(first04,(231.,-24.,30.5)), '04_guard':local(guard04,(231.,-24.,30.5))}
    for name in ('01','02'):
        for suffix,dt in [('first',1.),('guard',.625)]:
            row = next(r for r in metadata['runs'] if r['weapon']=='wep'+name and r['model']==0 and r['dt']==dt)
            words = struct.unpack('<12I',struct.pack('<12f',*row['first']['hand']))
            rows[name+'_'+suffix] = local(words,row['first']['marker'])
    for name in ('07','11'):
        for suffix,dt in [('full',1.),('half',.5),('guard',.625)]:
            row = next(r for r in metadata['runs'] if r['weapon']=='wep'+name and r['model']==0 and r['dt']==dt)
            hand = row['first']['hand']
            words = struct.unpack('<12I',struct.pack('<12f',*hand))
            rows[name+'_'+suffix] = local(words,row['first']['marker'])
    blocks=['''// Weapon registration, runtime model, item and actual vtable gates.
preview_r6_check_class:
    mov w8, #0x5035
    ldrb w8, [x20, x8]
    cmp w27, #1
    b.eq preview_r6_class01
    cmp w27, #2
    b.eq preview_r6_class02
    cmp w27, #4
    b.eq preview_r6_class04
    cmp w27, #7
    b.eq preview_r6_class07
    cmp w8, #3
    b.hi preview_r6_decline
    cmp w8, #2
    mov w9, #0x30
    mov w10, #0x32
    csel w9, w9, w10, lo
    adrp x11, 0xb27000
    ldr x11, [x11, #0xbb0]
    mov w12, #6
    b preview_r6_match_class
preview_r6_class07:
    cbnz w8, preview_r6_decline
    mov w9, #0x2c
    adrp x11, 0xb28000
    ldr x11, [x11, #0x30]
    mov w12, #5
    b preview_r6_match_class
preview_r6_class01:
    cmp w8,#1
    b.hi preview_r6_decline
    mov w9,#0x21
    adrp x11,0xb27000
    ldr x11,[x11,#0xb98]
    mov w12,#4
    b preview_r6_match_class
preview_r6_class02:
    cmp w8,#1
    b.hi preview_r6_decline
    add w9,w8,#0x23
    adrp x11,0xb27000
    ldr x11,[x11,#0xbe0]
    mov w12,#4
    b preview_r6_match_class
preview_r6_class04:
    cmp w8, #1
    b.hi preview_r6_decline
    mov w9, #0x27
    adrp x11, 0xb27000
    ldr x11, [x11, #0xff8]
    mov w12, #4
preview_r6_match_class:
    ldrh w8, [x21, #0x400]
    cmp w8, w9
    b.ne preview_r6_decline
    ldrb w8, [x21, #0x11a]
    cmp w8, w12
    b.ne preview_r6_decline
    add x11, x11, #16
    ldr x9, [x21]
    cmp x9, x11
    cset w0, eq
    ret
preview_r6_decline:
    mov w0, wzr
    ret

preview_r6_archive:
    cmp w27, #1
    b.eq preview_r6_arc01
    cmp w27, #2
    b.eq preview_r6_arc02
    cmp w27, #4
    b.eq preview_r6_arc04
    cmp w27, #7
    b.eq preview_r6_arc07
    b preview_r6_arc11''']
    fingerprints = {'01':(0x3ba00,0x3cdc0,0x3e1c0,0x011a0028),
                    '02':(0x33060,0x34420,0x35820,0x011a0028),
                    '04':(0x3b300,0x3c6c0,0x3dac0,0x011a0028),
                    '07':(0x34980,0x35a20,0x36bc0,0x0118001c),
                    '11':(0x4f920,0x50de0,0x51240,0x01180014)}
    for name, words in fingerprints.items():
        lines=[f'preview_r6_arc{name}:']
        lines.extend(f'    ldr w{11+i}, preview_r6_arc{name}_{i}' for i in range(4))
        lines.append('    b preview_r6_check_arc')
        lines.extend(f'preview_r6_arc{name}_{i}: .word {v:#010x}' for i,v in enumerate(words))
        blocks.append('\n'.join(lines))
    blocks.append('''preview_r6_check_arc:
    ldp w9,w10,[x8,#0x98]
    cmp w9,w11
    ccmp w10,w12,#0,eq
    ldr w10,[x8,#0xa0]
    ccmp w10,w13,#0,eq
    b.ne preview_r6_decline
    ldr w9,[x8,w9,uxtw]
    cmp w9,w14
    cset w0,eq
    ret

preview_r6_local_ray:
    cmp w27,#1
    b.eq preview_r6_local01
    cmp w27,#2
    b.eq preview_r6_local02
    cmp w27,#4
    b.ne preview_r6_local_extra
    cbz w26, preview_r6_04_first
    b preview_r6_04_guard
preview_r6_local01:
    cbz w26, preview_r6_01_first
    b preview_r6_01_guard
preview_r6_local02:
    cbz w26, preview_r6_02_first
    b preview_r6_02_guard
preview_r6_local_extra:
    ldr w8,[x20,#0xa4]
    mov w9,#0x3f000000
    cmp w27,#7
    b.eq preview_r6_local07
    cbnz w26,preview_r6_11_guard
    cmp w8,w9
    b.eq preview_r6_11_half
    b preview_r6_11_full
preview_r6_local07:
    cbnz w26,preview_r6_07_guard
    cmp w8,w9
    b.eq preview_r6_07_half
    b preview_r6_07_full''')
    for name,words in rows.items():
        lines=[f'preview_r6_{name}:']
        lines.extend(f'    ldr w{8+i}, preview_r6_{name}_{i}' for i in range(6))
        lines.append('    b preview_r6_write_ray')
        lines.extend(f'preview_r6_{name}_{i}: .word {v:#010x}' for i,v in enumerate(words))
        blocks.append('\n'.join(lines))
    blocks.append('''preview_r6_write_ray:
    stp w8,w9,[sp,#0xd0]
    str w10,[sp,#0xd8]
    stp w11,w12,[sp,#0xe0]
    str w13,[sp,#0xe8]
    ret''')
    prefix = re.split(r'^preview_r6_(?:arc26|check_class):', source.read_text(encoding='utf-8'), maxsplit=1, flags=re.M)[0]
    prefix = prefix.split('// Weapon registration, runtime model, item and actual vtable gates.',1)[0]
    if 'preview_r6_min_hit2: .word' not in prefix:
        prefix += 'preview_r6_min_hit2: .word 0x48afc800 // 600 squared\npreview_r6_depth_fraction: .word 0x3cf5c28f\n\n'
    suffix='\n\n'.join(blocks)
    if 'preview_r6_walk_path:' in prefix:
        suffix=suffix.replace('preview_r6_local_ray:\n',
            'preview_r6_local_ray:\n'
            '    // Third walking ray repeats the first pose at the current feet.\n'
            '    cmp w26,#2\n'
            '    b.eq preview_r6_04_first\n',1)
    source.write_text(prefix+suffix+'\n',encoding='utf-8',newline='\n')

if __name__ == '__main__':
    build()
