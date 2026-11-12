"""Generate only the knife-specific merge delta against the working P4R1."""
from pathlib import Path
from difflib import unified_diff
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
def once(source,old,new):
    assert source.count(old)==1,(old,source.count(old))
    return source.replace(old,new)
def source(name):
    base=(ROOT/name).read_text(encoding='utf-8')
    if name=='aim-subsdk.S':
        return once(base,'aim_r6_seed_view:\n    mov x0, x20\n','''aim_r6_seed_view:
    cmp w11,#2
    b.ne p4r1_seed_gun
    mov x0,x20
    mov x1,x21
    ldr w16,p4r1_knife_capture_offset
    add x16,x19,x16
    blr x16
    cbnz w0,aim_r7_seed_ready
p4r1_seed_gun:
    mov x0, x20
''')+'\np4r1_knife_capture_offset: .word main_p4r1_knife_capture\n'
    if name=='aim-view.S':
        return once(base,'    str xzr,[x8]\n    b 0x19f60\n','    str xzr,[x8]\n    b p4r1_knife_view\n')
    if name=='aim-release.S':
        return once(base,'    tbz x8, #4, r7_press_other\n','    tbz x8, #4, p4r1_knife_press_class\n')
    if name=='camera-transition-wrappers.S':
        return once(base,'camera_r6_knife:\n','''camera_r6_knife:
    stp x16,x30,[sp,#-16]!
    bl p4r1_knife_bound
    ldp x16,x30,[sp],#16
    cbnz w0,camera_r5_class_held
''')
    if name=='build_layout.py':
        base=once(base,'SOURCE_FILES=MAIN_FILES',"ISLAND_FILES.append('knife-camera.S')\nSOURCE_FILES=MAIN_FILES")
        return once(base,"'r7_reentry_offset':isym['r7_reentry_heading'],","'r7_reentry_offset':isym['r7_reentry_heading'],'main_p4r1_knife_capture':isym['p4r1_knife_capture'],")
    raise ValueError(name)
def main():
    diff=[]
    for name in ('aim-subsdk.S','aim-view.S','aim-release.S','camera-transition-wrappers.S','build_layout.py'):
        old=(ROOT/name).read_text(encoding='utf-8');new=source(name)
        diff.extend(unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
    new=(HERE/'knife-camera.S').read_text(encoding='utf-8')
    diff.extend(unified_diff([],new.splitlines(keepends=True),fromfile='/dev/null',tofile='b/knife-camera.S'))
    (HERE/'knife-merge.patch').write_bytes(''.join(diff).encode())
if __name__=='__main__':main()
