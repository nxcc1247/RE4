#!/bin/bash
# boot_cabin.sh [<package dir> <mod name>]
# (Re)start Eden with the game, optionally (re)installing one package as the only active RE4 mod
# (others parked in E:\NS1-GAMES\load-off), then load save slot 01 (cabin typewriter) via TAS.
# Env: PLACE (place.ps1 path). Kills Eden without letting it write its config.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
LOAD=/e/NS1-GAMES/load/010099A00BC1E000
OFF=/e/NS1-GAMES/load-off/010099A00BC1E000
LOG=/e/NS1-GAMES/Eden/user/log/eden_log.txt
powershell.exe -NoProfile -Command "Get-Process eden -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep -Milliseconds 1500"
if [ $# -ge 2 ]; then
  mkdir -p "$OFF"
  for d in "$LOAD"/*; do
    [ -e "$d" ] || continue
    n=$(basename "$d")
    if [ "$n" != "$2" ]; then rm -rf "$OFF/$n"; mv "$d" "$OFF/"; fi
  done
  PYTHONUTF8=1 py "$HERE/eden_mod.py" install "$(cygpath -w "$1")" --user E:/NS1-GAMES/Eden/user --name "$2" | tail -1 || exit 1
fi
echo "active: $(ls "$LOAD")"
PYTHONUTF8=1 py "$HERE/tas.py" E:/NS1-GAMES/tas "A@1x6" "A@150x6" "A@330x6" "LS:-32767,0@450x3" "A@470x6" "LS:0,0@+60x1" >/dev/null
powershell.exe -NoProfile -Command "Start-Process -FilePath 'E:\NS1-GAMES\Eden\eden.exe' -WorkingDirectory 'E:\NS1-GAMES\Eden' -ArgumentList @('-g', '\"E:\NS1-GAMES\Resident Evil 4 [010099A00BC1E000][v0].nsp\"')"
sleep 5
timeout 90 bash -c "until grep -a -q -E 'CRM\] subsdk1 init|Applying IPS' $LOG 2>/dev/null; do sleep 2; done"
grep -a -o '\[CRM\] subsdk1 init[^[]*' "$LOG" | tail -1
sleep 24
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "${PLACE:?set PLACE}")" -X 0 -Y 0 -W 1280 -H 800 -Top >/dev/null
for try in 1 2 3; do
  OFF=$(wc -c < "$LOG")
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$HERE/tas_play.ps1")" >/dev/null || exit 1
  sleep 20
  if tail -c +$((OFF + 1)) "$LOG" | grep -a -q 'CRM\] cam'; then echo "loaded"; exit 0; fi
  echo "not in game yet (try $try), replaying the load"
  sleep 4
done
echo "load failed"; exit 1
