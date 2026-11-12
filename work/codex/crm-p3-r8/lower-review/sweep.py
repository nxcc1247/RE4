from pathlib import Path
import argparse
import json
import runpy

HERE=Path(__file__).resolve().parent
d=runpy.run_path(str(HERE/"lower-motion-probe.py"))
P=d["R7"]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--case",required=True)
    parser.add_argument("--variant",default="r7")
    args=parser.parse_args()
    cases={
      "open-center":(99,(0,0),False,(),False),
      "open-right":(14,(63,0),False,(),False), "open-back":(14,(0,-63),False,(),False),
      "open-forward":(16,(0,63),False,(),False), "open-run":(15,(0,-63),True,(),False),
      "reset-right":(15,(63,0),False,(),True), "reset-center":(15,(0,0),False,(),True),
      "wall-back":(14,(0,-63),False,(((0.,0.,1.),-300.),),False),
      "wall-forward":(14,(0,63),False,(((0.,0.,1.),-300.),),False),
      "wall-right":(15,(63,0),False,(((0.,0.,1.),-600.),),False),
      "wall-center":(99,(0,0),False,(((0.,0.,1.),-300.),),False),
      "corner":(14,(-60,-47),True,(((0.,0.,1.),-600.),((1.,0.,0.),-480.)),False),
      "slope":(14,(63,0),True,(((0.,.22,.976),-350.),),False)}
    on,left,run,planes,reset=cases[args.case]
    code=P if args.variant=="r7" else P.parent/"crm-p3-r8"
    pkg=Path(r"D:\RE4\mods")/("crm-p3-r7" if args.variant=="r7" else "crm-p3-r8")
    t=d["cam"]["load"](code,pkg)
    rows=d["series"](t,on,left,run,planes=planes,manager=True,reset=reset)
    result={"manifest":t.SHA(t.MB),"case":args.case,"onset":on,"rows":rows}
    (HERE/f"{args.variant}-{args.case}.json").write_text(json.dumps(result,indent=2)+"\n")
    late=rows[12:24]
    print(args.case,"y",max(abs(r["yaw_step"]) for r in late),"rel",[(r["frame"],round(r["relative_eye_step"],1),r["hits"],r["native_reset"])for r in late])


if __name__=="__main__":main()
