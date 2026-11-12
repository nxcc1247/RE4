"""Create only the camera merge material, from the immutable R9 sources."""
from pathlib import Path
from difflib import unified_diff

HERE=Path(__file__).resolve().parent
R9=HERE.parents[1]/'crm-p3-r9'
def replace(s,old,new):
    assert s.count(old)==1,(old,s.count(old))
    return s.replace(old,new)
def main():
    changes=[]
    for name in ('aim-view.S','camera-p3.S'):
        old=(R9/name).read_text(encoding='utf-8')
        if name=='camera-p3.S':
            new=replace(old,'    bl pitch_mainbridge\ncamera_return:',
                        '    bl pitch_mainbridge\n    bl p4r1_held_frame_eye\ncamera_return:')
        else:
            new=replace(old,'    str wzr,[x20,#0x4c]\n','    str wzr,[x20,#0x4c]\n    str wzr,[x20,#0x3c]\n    str wzr,[x20,#0x40]\n')
            new=replace(new,'    fmov s10,s2              // original ray length\n',
                        '''    fmov s10,s2              // original ray length
    bl p4r1_early_view_sync
    cmp w0,#1
    b.eq r8_view_anchor
    cmp w0,#2
    b.eq r8_view_handoff
''')
            new=replace(new,'''    mov w12,#0x3b800000
    cmp w10,w12
    b.hi r8_view_handoff
    cmp w11,w12
    b.hi r8_view_handoff
''','''    // A fresh SDK output is already deadzoned; small real movements count.
    mov w12,#0x503c
    ldrb w12,[x23,x12]
    cbnz w12,p4r1_view_other_character
    ldr x12,[x9,#0x58]
    cbz x12,r9_view_check_fire
    orr w13,w10,w11
    cbz w13,r9_view_check_fire
    mov w12,#0x7f800000
    cmp w10,w12
    b.hs r9_view_check_fire
    cmp w11,w12
    b.lo r8_view_handoff
    b r9_view_check_fire
p4r1_view_other_character:
    mov w12,#0x3b800000          // preserve the previous character's input gate
    cmp w10,w12
    b.hi r8_view_handoff
    cmp w11,w12
    b.hi r8_view_handoff
''')
            new += '\n'+(HERE/'early-view.S').read_text(encoding='utf-8')
        (HERE/name).write_text(new,encoding='utf-8')
        changes.extend(unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
    old=(R9/'build_layout.py').read_text(encoding='utf-8')
    new=replace(old,"'aim-view.S', 'lower-manual.S']","'aim-view.S', 'lower-manual.S','held-framing.S']")
    changes.extend(unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/build_layout.py',tofile='b/build_layout.py'))
    new=(HERE/'held-framing.S').read_text(encoding='utf-8')
    changes.extend(unified_diff([],new.splitlines(keepends=True),fromfile='/dev/null',tofile='b/held-framing.S'))
    (HERE/'camera-merge.patch').write_bytes(''.join(changes).encode())
if __name__=='__main__':main()
