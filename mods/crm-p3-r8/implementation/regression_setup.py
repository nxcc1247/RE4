"""Retain R7 regression coverage and update the former sprint-orbit expectations."""
from prepare_workspace import WORK, text_file, frozen, once, replace_section

def prepare_regressions(index):
    suites=('input-r6-actual-test.py','loader-r6-actual-test.py','islands-r6-actual-test.py',
            'transition-r6-actual-test.py','camera-actions-test.py','clutter-r6-test.py',
            'radial-review/right-r6-camera-actual-test.py','radial-review/right-r6-radial-test.py',
            'radial-review/right-r6-radial.S','y-review/y-camera-proof.py','y-review/camera-y-classifier.S',
            'y-review/r-route-proof.py','y-review/route-r-buttons.S','y-review/camera-actions-audit.py',
            'y-review/vault-room-race-proof.py','weapons-review/test_weapon_candidate.py','weapons-review/inspect_weapons.py',
            'weapons-review/test_weapon_ammo.py','weapons-review/test_weapon_layer.py')
    for name in suites:
        target=WORK/name
        target.parent.mkdir(exist_ok=True,parents=True)
        if target.suffix=='.S':
            target.write_bytes(frozen(name,index))
            continue
        source=text_file(name,index).replace('crm-p3-r7','crm-p3-r8').replace('P3R7','P3R8')
        if name=='transition-r6-actual-test.py':
            source=once(source,'address+size<=self.b+0xB2CF10','address+size<=self.b+0xB2CF60')
        if name=='loader-r6-actual-test.py':
            source=source.replace('0x374d5243','0x384d5243').replace('0x37525443','0x38525443')
            source=source.replace('0x384d5243,0x364d5243','0x384d5243,0x374d5243,0x364d5243')
            source=source.replace('0x38525443,0x36525443','0x38525443,0x37525443,0x36525443')
            source=source.replace('R6_R5_R4_R3_revision_headers_rejected','R7_R6_R5_R4_R3_revision_headers_rejected')
        if name=='input-r6-actual-test.py':
            source=replace_section(source,' # Hard gameplay changes',' # B retains', ''' # The removed sprint reference is never read or written, even on busy,
 # suspended, hard or centered input. No action may unlock another owner.
 for move,held,lock,pin,axes in itertools.product((1,6),(False,True),(0,1),(0,1),((0,0),(0,32767))):
  m.state(move=move,phase=1 if move==1 else 2,sub=0,held=held)
  sentinel=bytes(range(48))
  m.u.mem_write(m.auto,sentinel)
  m.input_raw(axes,current=16 if held else 1,prev=64,lock=lock,pin=pin,body=0.)
  assert bytes(m.u.mem_read(m.auto,48))==sentinel and m.get(m.ps,'I')==lock
  counts['gates_and_resets']+=1
''')
            source=replace_section(source,' # Actual input honors frozen world reference','out=dict(',''' # Sprint uses the displayed camera direction, including during a change
 # of heading. Poison the retired state to catch a leftover consumer.
 for yaw in (-2.,-1.,0.,1.,2.):
  m.state(move=3,phase=3,sub=0,held=False);m.put(b+0xb2c768,'Q',m.p)
  m.put(m.auto,'I',2);m.put(m.auto+8,'Q',m.p);m.put(m.auto+0x18,'I',1)
  desired=wrap(yaw-math.pi)
  out=m.input_raw((0,-32767),current=1,prev=64,cam_yaw=yaw,body=desired)
  assert abs(wrap(m.get(m.p+0xb4,'f')-desired))<.001 and out[0]&64
  counts['live_sprint_reference']+=1
''').replace("'auto_reference':0","'live_sprint_reference':0")
        if name=='radial-review/right-r6-camera-actual-test.py':
            # This suite's baseline comparison is R5; retain its native 1s
            # assertion, while R8's no-orbit policy has a separate long sweep.
            source=replace_section(source,'        assert active_frame in (30,31)','        frames+=41','''        if baseline:
            assert active_frame in (30,31)
        else:
            assert active_frame is None
            assert abs(step(latest['yaw']-before['yaw']))<2e-5
        current=s.render(left=(0,-32767),raw=(21000,1000))
        assert abs(step(current['base_yaw']-latest['base_yaw']))>1e-4
        automatic.append(dict(base=hex(main),activation_frame=active_frame,manual_control=True))
''')
        if name=='y-review/camera-actions-audit.py':
            source=once(source,'assert scene.get(scene.b+0xb2cc80,"I")==2','assert scene.get(scene.b+0xb2cc80,"I")==0')
            # The separate R8 policy test covers hold duration; manual R, its
            # repeated use, B reload, aim return, hard states and gaps stay here.
            source=replace_section(source,'        for dt in (.5,1.,2.):','        result["reload"]','')
        target.write_text(source,encoding='utf-8')
