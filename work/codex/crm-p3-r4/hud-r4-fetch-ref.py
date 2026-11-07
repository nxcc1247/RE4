from pathlib import Path
import urllib.request,hashlib,json,concurrent.futures
O=Path(__file__).parent
COMMIT='9b76ff003081d6ece8b838453fb8310743a972c7'
PATHS=['src/game/t_prim.cpp','include/t_prim.h','src/game/objWep.cpp','include/objWep.h','src/game/camera.cpp','include/camera.h','src/wep/pl_handgun.cpp','src/game/pl_class.cpp']
def get(path):
 url=f'https://raw.githubusercontent.com/adonis-singh/re4/{COMMIT}/{path}'
 try:
  b=urllib.request.urlopen(url,timeout=30).read();p=O/('hud-r4-ref-'+path.replace('/','__'));p.write_bytes(b)
  return dict(path=path,url=url,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),output=p.name)
 except Exception as e:return dict(path=path,error=str(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:r=list(pool.map(get,PATHS))
(O/'hud-r4-ref-sources.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
