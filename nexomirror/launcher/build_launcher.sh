#!/usr/bin/env bash
# Gera NexoMirror.exe (um unico arquivo). Requer o cliente, o ADB e o servidor em payload/.
# Toolchain: llvm-mingw (MinGW-w64, clang) - https://github.com/mstorsjo/llvm-mingw
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
MINGW="${MINGW:?defina MINGW=/caminho/llvm-mingw/bin}"
cd "$HERE"
CC="$MINGW/x86_64-w64-mingw32-clang"
RC="$MINGW/x86_64-w64-mingw32-windres"
for f in payload/adb.exe payload/AdbWinApi.dll payload/AdbWinUsbApi.dll payload/scrcpy-server payload/nexomirror-core.exe payload/scrcpy.png; do
  [ -f "$f" ] || { echo "falta $f"; exit 1; }
done
"$RC" resources.rc -O coff -o build-res.o
"$CC" -O2 -municode -Wall -Wno-unused-function src/main.c build-res.o -o NexoMirror.exe \
  -mwindows -static -luser32 -lgdi32 -lkernel32
rm -f build-res.o
echo "OK: $HERE/NexoMirror.exe ($(stat -c %s NexoMirror.exe) bytes)"
