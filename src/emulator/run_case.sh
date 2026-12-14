#!/bin/bash
# run_case.sh <name> <record seconds|0> <tas steps...>
# Writes the TAS script, plays it in Eden (Ctrl+F6, Ctrl+F5), records the game area at 60 fps,
# and saves the new "[CRM] cam" log records and a 4 fps contact sheet next to the video.
# Env: CAP (output dir), FFMPEG (ffmpeg.exe path). Eden must be running with TAS enabled.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
NAME=$1; SECS=$2; shift 2
CAP=${CAP:?set CAP}
FFMPEG=${FFMPEG:?set FFMPEG}
LOG=/e/NS1-GAMES/Eden/user/log/eden_log.txt
mkdir -p "$CAP"
PYTHONUTF8=1 py "$HERE/tas.py" E:/NS1-GAMES/tas "$@" >/dev/null
OFF=$(wc -c < "$LOG")
if [ "$SECS" != "0" ]; then
  "$FFMPEG" -hide_banner -loglevel error -y -f gdigrab -framerate 60 -draw_mouse 0 -offset_x 10 -offset_y 290 \
    -video_size 1900x1070 -i desktop -t "$SECS" -vf scale=960:-2 -c:v libx264 -preset ultrafast -crf 16 \
    -pix_fmt yuv420p "$CAP/$NAME.mp4" &
  REC=$!
  sleep 0.6
fi
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$HERE/tas_play.ps1")" || exit 1
if [ "$SECS" != "0" ]; then
  wait $REC
else
  FR=$(tail -1 E:/NS1-GAMES/tas/script0-1.txt 2>/dev/null | cut -d' ' -f1)
  sleep $(( ${FR:-60} / 60 + 1 ))
fi
sleep 1.5
# Eden's log replaces the Windows user name with "user". If that name is a number (set
# EDEN_USERNAME to it), a logged value equal to it comes out as "user": put it back.
if [ -n "${EDEN_USERNAME:-}" ]; then
  tail -c +$((OFF + 1)) "$LOG" | grep -a -o '\[CRM\] cam [^[]*' | sed -E "s/([=,])user/\\1$EDEN_USERNAME/g; s/([=,])user/\\1$EDEN_USERNAME/g" > "$CAP/$NAME.log"
else
  tail -c +$((OFF + 1)) "$LOG" | grep -a -o '\[CRM\] cam [^[]*' > "$CAP/$NAME.log"
fi
echo "$NAME: $(wc -l < "$CAP/$NAME.log") camera records"
if [ "$SECS" != "0" ]; then
  "$FFMPEG" -hide_banner -loglevel error -y -i "$CAP/$NAME.mp4" \
    -vf "fps=4,scale=200:-1,drawtext=text='%{pts\:flt}':x=2:y=2:fontsize=12:fontcolor=yellow,tile=10x6" \
    -frames:v 1 "$CAP/${NAME}_sheet.png" 2>&1 | grep -v Fontconfig
  echo "$CAP/${NAME}_sheet.png"
fi
