from pathlib import Path
import argparse
import json
import runpy
HERE=Path(__file__).resolve().parent
d=runpy.run_path(str(HERE/"lower-motion-probe.py"))
arg=argparse.ArgumentParser()
arg.add_argument("--at",type=int,default=12)
arg.add_argument("--xy",type=int,nargs=2,default=(36,0))
arg.add_argument("--version",default="r7")
args=arg.parse_args()
code=HERE/"candidate" if args.version=="candidate" else d["R7"] if args.version=="r7" else HERE.parent
package=code/"private-package" if args.version=="candidate" else Path(r"D:\RE4\mods")/f"crm-p3-{args.version}"
t=d["cam"]["load"](code,package)
rows=d["series"](t,args.at,(0,0),manager=True,look=tuple(args.xy))
(HERE/f"{args.version}-manual-{args.at}-{args.xy[0]}-{args.xy[1]}.json").write_text(json.dumps(rows,indent=2)+"\n")
for row in rows[max(0,args.at-1):args.at+5]:
    print(row["frame"],row["flags"],row["kind"],round(row["relative_eye_step"],2),round(row["yaw_step"],3),round(row["pitch"],2),row["right"])
