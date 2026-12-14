#!/bin/bash
# build_pkg.sh <version e.g. RE4-CRM-P4R10-Test> <out dir> <build id e.g. CRM-SUBSDK1-V8> "<module note>"
# Unit tests -> module build -> package (P4R3 patches + hook exit + subsdk1) -> module path tests.
# Stops at the first failure; checks that the packaged subsdk1 is the module just built.
set -euo pipefail
cd "$(dirname "$0")"
VER=$1; OUT=$2; BID=$3; NOTE=$4
mkdir -p module/out
( cd module && zig cc -O2 -std=c11 -Wall -Wextra -Werror -o out/test_camera.exe test/test_camera.c src/camera.c -lm \
  && ./out/test_camera.exe > out/test_camera.txt ) || { cat module/out/test_camera.txt 2>/dev/null | grep -E 'FAIL|RESULT'; echo "unit tests failed"; exit 1; }
grep -E 'RESULT' module/out/test_camera.txt
grep -q "BUILD_ID = b'$BID'" module/build_module.py || { echo "build id in build_module.py is not $BID"; exit 1; }
rm -f module/out/subsdk1 module/out/subsdk1.elf
( cd module && PYTHONUTF8=1 py build_module.py out > out/build.txt 2>&1 ) || { cat module/out/build.txt; echo "module build failed"; exit 1; }
tail -1 module/out/build.txt
PYTHONUTF8=1 py p4r5-test/build_p4r5.py p4r3-test/out module/out "$OUT" "$VER" "$NOTE" > /dev/null
cmp -s module/out/subsdk1 "$OUT/subsdk1" || { echo "packaged subsdk1 differs from the build"; exit 1; }
PYTHONUTF8=1 py p4r4-test/test_p4r4.py p4r3-test/out "$OUT" module/out/subsdk1.elf "$BID" > "$OUT/../module-path-tests.txt" 2>&1 || { grep -E 'FAIL|RESULT' "$OUT/../module-path-tests.txt"; exit 1; }
grep RESULT "$OUT/../module-path-tests.txt"
sha256sum "$OUT/subsdk1" | cut -c1-16
