"""Drive the real 1.0.2 two-ID poll, HID, MID/PAD, input, ordinary camera, collision and render release."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"crm-p4-r2-fix/tests"))
sys.path.insert(0,"D:/RE4/work/codex/pydeps")
from actual_npad_poll import RealPoll, W, driver, release

FIX=Path("D:/RE4/mods/crm-p4-r2-fix")
FIX_SHA="1498626e84eb3f76ae01479b74156747d73bf99a50dee127bc19e15d85e14a5d"
class Trial(RealPoll):
    alias=None
    race=None
    def bounded(self,start,stop):
        out=super().bounded(start,stop)
        if start==0x260164 and self.alias is not None:
            # A deliberately stale logical mapping. Real Npad and pre-mapping raw
            # samples are untouched. This is injected, not a real-console trace.
            self.u.mem_write(self.mid+8,struct.pack("<2b",*self.alias))
        return out
    def input(self,*a,**kw):
        result=super().input(*a,**kw)
        if self.race=="foreign-generation":
            self.put(self.b+0xb2ccc0,"I",(self.get(self.b+0xb2ccc0,"I")+1)&0xffffffff)
        if self.race=="old-publication":
            self.put(self.b+0xb2cce8,"I",(self.get(self.b+0xb2ccc0,"I")-1)&0xffffffff)
        if self.race=="lost-descriptor":
            self.put(self.b+0xb2cc10,"Q",0)
        if self.race=="lost-output":
            self.put(self.b+0xb2cc00,"Q",0)
        if self.race=="input-type":
            self.put(self.get(self.b+0xb27160,"Q"),"I",1)
        if self.race=="invalid-raw":
            self.u.mem_write(self.b+0xb2ccd8,struct.pack("<2i",40000,0))
        return result

def sample(s,right=(0,0),left=(0,0),selector=1,alt=(-63,0),alias=None,route="right",
           invert=False,action="free",reports=None,race=None,foreign_slot=False):
    s.alias=alias;s.race=race;s.foreign_slot=foreign_slot
    s.scripted=reports if reports is not None else [(1,left,right,1,1)]
    before=s.get(s.state+0x14,"f"); bp=s.get(s.pitch_state,"f")
    r=s.render(raw=right,left=left,style=1,selector=selector,alt=alt,route=route,invert=invert,action=action)
    ctl=s.b+0xb2ccc0
    return dict(dyaw=driver.step(r["base_yaw"]-before),dpitch=r["held_pitch"]-bp,screen_yaw=r["yaw"],screen_pitch=r["pitch"],
        player=s.get(s.p+0xb4,"f"),mid=list(r["mid"]),
        alt=list(struct.unpack("<2b",s.u.mem_read(s.pad+0xc0,2))),native_l=list(s.native_axes[:2]),native_r=list(s.native_axes[2:]),
        left_result=list(struct.unpack("<2i",s.u.mem_read(s.b+0xb2c7b0,8))),
        raw_r=list(struct.unpack("<2i",s.u.mem_read(ctl+0x18,8))),pub=list(struct.unpack("<2i",s.u.mem_read(ctl+0x20,8))),
        gen=s.get(ctl,"I"),published_gen=s.get(ctl+0x28,"I"),raw_valid=s.get(ctl+0x2c,"I"),
        route=s.get(ctl+4,"I"),snapshot=s.get(s.b+0xb2cc28,"I"),disp_pin=s.get(s.state+4,"I"))

def sig(directory):
    man=json.loads((directory/"manifest.json").read_bytes())
    for m in man["modules"]:
        assert hashlib.sha256((directory/m["patch_file"]).read_bytes()).hexdigest()==m["patch_sha256"]
    return next(m['patch_sha256'] for m in man['modules'] if m['name']=='main')

def physical_delta(x,y,invert=False):
    _,dx,dy=driver.reference.expected(x,y,32767)
    return -.06*dx,(-.035 if invert else .035)*dy

def make(folder, base=0x7100000000):
    s=Trial(release,W,address=base,rtld=0x7000000000 if base==0x7100000000 else 0x180000000)
    s.setup(True,folder)
    return s

def run(folder):
    records={}
    checks=[]
    s=make(folder)
    def take(label,xy,kw,expected=None):
        r=sample(s,right=xy,**kw); records.setdefault(label,[]).append(r)
        ex,ey=expected if expected is not None else physical_delta(*xy,kw.get('invert',False))
        if sum(1 for packet in kw.get("reports",[]) if packet[3])>=2:
            # In the two-ID case the native normalizers shape and saturate both
            # reports before handing their total to the game, so use the actual
            # native output at +10/+12 as the independent physical-ray oracle.
            assert r["raw_r"]==r["native_r"],(label,r["raw_r"],r["native_r"])
            ex,ey=physical_delta(*r["native_r"],kw.get("invert",False))
        checks.append((label,abs(r['dyaw']-ex)<3e-6 and abs(r['dpitch']-ey)<3e-6,
                       [r['dyaw'],r['dpitch']],[ex,ey]))
    for label,xy,kwargs,n,expected in [
        ("stale_alternate_idle",(0,0),{},5,None),
        ("stale_alternate_full_left",(-32767,0),{},4,None),
        ("stale_alternate_full_right",(32767,0),{},4,None),
        ("alternate_release",(0,0),{},4,None),
        ("lost_negative_primary",(-32767,0),dict(selector=0,alias=(0,0)),4,None),
        ("normal_primary_positive",(32767,0),dict(selector=0),4,None),
        ("opposed_primary",(-30000,4000),dict(selector=0,alias=(62,0)),3,None),
        ("native_false_negative", (0,0),dict(selector=0,alias=(-63,0)),4,None),
        ("explicit_suppression", (32767,0),dict(route="suppressed_input"),3,(0,0)),
        ("explicit_swap_suppression", (-32767,0),dict(route="suppressed_swap"),3,(0,0)),
        ("configured_left_mapping", (31000,4000),dict(left=(-26000,6000),route="left"),3,physical_delta(-26000,6000)),
        ("stale_generation",(-32767,0),dict(race="foreign-generation"),2,(0,0)),
        ("stale_publication",(-32767,0),dict(race="old-publication"),2,(0,0)),
        ("lost_descriptor",(-32767,0),dict(race="lost-descriptor"),2,(0,0)),
        ("lost_output",(-32767,0),dict(race="lost-output"),2,(0,0)),
        ("coherent_non2_input_type",(-32767,0),dict(race="input-type"),1,None),
        ("invalid_signed_sample",(-32767,0),dict(race="invalid-raw"),1,(0,0)),
    ]:
        for _ in range(n): take(label,xy,kwargs,expected)
    s.put(s.get(s.b+0xb27160,"Q"),"I",2)
    for n,kw,expected in [("empty_reports",dict(reports=[]),(0,0)),
                           ("foreign_descriptor_before_publish",dict(foreign_slot=True),(0,0)),
                           ("first_good_after_absence",{},None)]:
        take(n,(-25000,6000),kw,expected)
    for inv in (True,False):
        s=make(folder)
        for raw in ((0,25000),(0,-25000),(2000,12000),(-7000,24000)):take("invert_"+str(inv),raw,dict(invert=inv))
    s=make(folder,0x100000000)
    for rad in (7000,14000,28500,32767):
        for deg in range(0,360,15):
            angle=math.radians(deg);xy=(round(rad*math.cos(angle)),round(rad*math.sin(angle)))
            take("full_circle",xy,{})
    for left,right in [((0,32767),(32767,0)),((26000,9000),(-27000,10000)),((0,0),(0,0))]:
        for mode in ("first_live_second_idle","first_idle_second_live","opposed","reconnected"):
            p=(0,left,right,1,0);q=(1,(0,0),(0,0),1,1)
            if mode=="first_idle_second_live":p=(0,(0,0),(0,0),1,0);q=(1,left,right,1,1)
            if mode=="opposed":q=(1,(0,0),(-right[0],-right[1]),1,1)
            if mode=="reconnected":p=(0,(0,0),(0,0),0,0);q=(1,left,right,1,1)
            merged=(0,0) if mode=="opposed" else right
            take("two_ids_"+mode,merged,dict(reports=[p,q]))
    s=make(folder)
    ordinary=[]
    for l in ((0,0),(0,32767),(32767,0),(-24500,-12000),(0,0)):
        for _ in range(3):ordinary.append(sample(s,left=l,selector=0,alt=(0,0)))
    records["ordinary_left"]=ordinary
    # Exercise the original non-gameplay branch and handoff again before
    # attributing any camera motion to the returning free controller.
    menu=[]
    for action in ("menu",)*3+("free",)*12:
        menu.append(sample(s,action=action))
    records["menu_return"]=menu
    for z in menu[-6:]:
        checks.append(("resumed_still",abs(z["dyaw"])<3e-6,[z["dyaw"]],[0]))
    for z1,z2 in zip(menu[-6:],menu[-5:]):
        checks.append(("resumed_screen_still",abs(driver.step(z2["screen_yaw"]-z1["screen_yaw"]))<1e-4,
                       [driver.step(z2["screen_yaw"]-z1["screen_yaw"])],[0]))
    return records,checks

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("--candidate",type=Path)
    a.add_argument("--out",type=Path,required=True);args=a.parse_args()
    assert sig(FIX)==FIX_SHA
    baseline,old_checks=run(FIX)
    # Both error modes are necessary evidence in the previously installed release.
    assert all(abs(z['dyaw']-.06)<2e-6 and z['raw_r']==[0,0] for z in baseline["stale_alternate_idle"])
    assert all(abs(z['dyaw'])<2e-6 and z['raw_r']==[-32767,0] for z in baseline["lost_negative_primary"])
    if args.candidate is None:
        args.out.write_text(json.dumps(dict(main_sha256=FIX_SHA,evidence=baseline,probed_old_failures=sorted({x[0] for x in old_checks if not x[1]})),indent=2)+"\n")
        print("Confirmed original Fix stale-alternate drift and negative-primary drop");return
    candidate,checks=run(args.candidate);failure=[dict(test=s,actual=x,expected=y) for s,ok,x,y in checks if not ok]
    left_diff=max(max(abs(driver.step(x["player"]-y["player"])),max(abs(a-b) for a,b in zip(x["left_result"],y["left_result"]))) for x,y in zip(baseline["ordinary_left"],candidate["ordinary_left"]))
    if left_diff>2e-6:failure.append(dict(test="unchanged_ordinary_left",difference=left_diff))
    sha=sig(args.candidate);res=dict(passed=not failure,main_sha256=sha,reference_main_sha256=FIX_SHA,
        tested=len(checks),failures=failure,ordinary_left_max_difference=left_diff,
        physical_normalizer="retail 0x220b40, including handheld ID 0x20 and ID 0, controller service reports provided by fixture",
        baseline_stale_alternate_yaw=baseline["stale_alternate_idle"][0]["dyaw"],baseline_negative_missing_yaw=baseline["lost_negative_primary"][0]["dyaw"],
        candidate_stale_alternate_yaw=candidate["stale_alternate_idle"][0]["dyaw"],candidate_negative_missing_yaw=candidate["lost_negative_primary"][0]["dyaw"],
        candidate=candidate,limits="The stale alternate and damaged native MID values are induced cases. They are not captures of the user's device.")
    args.out.write_text(json.dumps(res,indent=2)+"\n");print(json.dumps({k:v for k,v in res.items() if k not in ('candidate','failures')}),flush=True)
    if failure:print(json.dumps(failure[:8]));raise SystemExit(1)

if __name__=="__main__":main()

