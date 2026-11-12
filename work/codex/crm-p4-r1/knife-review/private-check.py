from pathlib import Path
import json,math,runpy,struct,sys
HERE=Path(__file__).resolve().parent;R9=HERE.parents[1]/'crm-p3-r9'
helper=runpy.run_path(str(HERE/'knife-sequence.py'));metrics=runpy.run_path(str(HERE/'calibrate.py'))['metrics']
prep=runpy.run_path(str(HERE/'prepare-knife.py'))
def assemble_engine():
    ns={'__file__':str(HERE/'private-assembly.py')}
    exec(compile((R9/'asm_util.py').read_text(encoding='utf-8'),ns['__file__'],'exec'),ns)
    return ns['assemble']
asm=assemble_engine(); pack=helper['pack'];branch=helper['pose']['branch']
island=json.loads((R9/'r4-islands.json').read_bytes());S=island['symbols'];O=0x2c40000
aliases={n:S[n] for n in ('r8_view_angles','crm_wrap','camera_r5_classify','right_camera_vector')}
far=('r7_press_other','r7_press_soft','camera_r5_class_held')
aliases.update({'actual_'+n:S[n] for n in far})
aliases.update(crm_sinf=0x654060,crm_cosf=0x654050)
rows=island['listing']
def at(first,last,text):
    return next(r['pc'] for r in rows if S[first]<=r['pc']<S[last] and r['source']==text)
press=next(r['pc'] for r in rows if r.get('file')=='aim-release.S' and r.get('line')==18 and r['source']=='b r7_press_other')
visual=at('r8_make_aim_view','r8_view_start','b 0x19f60')
ck=S['camera_r6_knife']
aliases.update(class_continue=ck+4)
wrap='''p4r1_class_wrapper:
    stp x16,x30,[sp,#-16]!
    bl p4r1_knife_bound
    ldp x16,x30,[sp],#16
    cbnz w0,camera_r5_class_held
    ldr x8,[x1,#0x938]
    b class_continue
'''
wrap+=''.join(f'{n}:\n    b actual_{n}\n' for n in far)
code,sy=asm([(HERE/'knife-camera.S').read_text(encoding='utf-8'),wrap],O,aliases)
# Working P4R1 input is allowed to add unrelated aliases. The R9 private
# staging here uses R9 SUB implementation except the single knife edge.
subtext=(R9/'aim-subsdk.S').read_text(encoding='utf-8')
new=(HERE.parent/'aim-subsdk.S').read_text(encoding='utf-8')
if 'p4r1_seed_gun:' not in new:new=prep['source']('aim-subsdk.S')
addon=new[new.index('aim_r6_seed_view:'):new.index('    mov x0, x20\n',new.index('p4r1_seed_gun:'))]
subtext=subtext.replace('aim_r6_seed_view:\n',addon)+'\np4r1_knife_capture_offset: .word main_p4r1_knife_capture\n'
symbols={n:json.loads((R9/f'integrated-{n}-symbols.json').read_bytes()) for n in ('main','sdk','rtld','subsdk0')}
sub,subsym=asm([subtext,(R9/'follow-subsdk.S').read_text(encoding='utf-8')],0x3418c8,
   dict(layer_rtld_delta=symbols['rtld']['anim_r3_layer']-(0x19a0+4),moving_sdk_delta=symbols['sdk']['moving_aim_sdk']-0x4e7960,
        r6_reload_ref_delta=S['r6_reload_ref'],r6_weapon_intent_delta=S['r6_weapon_intent'],r7_reentry_offset=S['r7_reentry_heading'],
        main_r8_aim_capture=S['r8_aim_capture'],main_r8_aim_tick=S['r8_aim_tick'],main_p4r1_knife_capture=sy['p4r1_knife_capture']))
def install_at(u,base,subbase):
    u.mem_map(base+O,0x4000);u.mem_write(base+O,code)
    for pc,label,link in ((0x31ff5c,'p4r1_knife_init',True),(visual,'p4r1_knife_view',False),
                          (ck,'p4r1_class_wrapper',False),(press,'p4r1_knife_press_class',False)):
        u.mem_write(base+pc,branch(pc,sy[label],link))
    u.mem_write(subbase+0x3418c8,sub);u.ctl_flush_tb()
def actor_install(f):install_at(f.u,0,0x6000000)

def install_over_p4r1(u,base):
    # Only redirect external knife entries in the actual integrated package.
    # SUB offsets, SDK imports and all other main/island entries stay linked.
    current=json.loads((HERE.parent/'r4-islands.json').read_bytes())['symbols']
    extern={n:current[n] for n in ('r8_view_angles','crm_wrap','camera_r5_classify','right_camera_vector')}
    extern.update(crm_sinf=0x654060,crm_cosf=0x654050)
    jump=''
    for n in ('r7_press_other','r7_press_soft'):
        extern['stock_'+n]=current[n]
        jump+=f'{n}:\n    b stock_{n}\n'
    new,symbols=asm([(HERE/'knife-camera.S').read_text(encoding='utf-8'),jump],O,extern)
    u.mem_map(base+O,0x4000);u.mem_write(base+O,new)
    for name in ('p4r1_knife_capture','p4r1_knife_init','p4r1_knife_view','p4r1_knife_press_class','p4r1_knife_bound'):
        u.mem_write(base+current[name],branch(current[name],symbols[name],False))
    u.ctl_flush_tb()
if __name__=='__main__':
    for phi in (tuple(map(float,sys.argv[1:])) if len(sys.argv)>1 else (-.3,0.,.3)):
        rows=helper['action'](None,.65,phi,force=False,install=actor_install)
        m=metrics(rows)
        (HERE/f'candidate-knife-{phi}.json').write_text(json.dumps(dict(metrics=m,rows=rows),separators=(',',':'))+'\n')
        print(phi,{n:m[n] for n in ('count','centroid_yaw','centroid_pitch','windows','min_len','max_len','ready_axis')},flush=True)
