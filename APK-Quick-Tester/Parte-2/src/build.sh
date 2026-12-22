#!/bin/sh
# =====================================================================
# APK Quick Tester — Parte 2/5 — build
# Compila o .EXE nativo para Windows (x64) usando llvm-mingw.
#
# Uso (Linux, com o toolchain em ~/.cache/toolchain):
#   ./build.sh
#
# No Windows com mingw-w64 instalado, basta:
#   x86_64-w64-mingw32-gcc -O2 -municode -mwindows -o "APK Quick Tester.exe" \
#       main.c apk_core.c miniz.c app_res.o -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -luser32
# =====================================================================
set -e
cd "$(dirname "$0")"

TC="${TOOLCHAIN:-$HOME/.cache/toolchain/llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64/bin}"
CC="$TC/x86_64-w64-mingw32-gcc"
WINDRES="$TC/x86_64-w64-mingw32-windres"
RC="$TC/x86_64-w64-mingw32-llvm-rc"

echo "==> compilando recursos"
if [ -x "$WINDRES" ]; then
    "$WINDRES" app.rc -O coff -o app_res.o
elif [ -x "$RC" ]; then
    "$RC" /FO app_res.o /nologo app.rc
else
    echo "   (sem compilador de recursos; seguindo sem manifest)"
    rm -f app_res.o
fi

echo "==> compilando C"
CFLAGS="-O2 -Wall -Wextra -municode -mwindows -I."
"$CC" $CFLAGS -c main.c     -o main.o
"$CC" $CFLAGS -c apk_core.c -o apk_core.o
"$CC" $CFLAGS -c miniz.c    -o miniz.o

echo "==> linkando"
RES=""
[ -f app_res.o ] && RES="app_res.o"
"$CC" $CFLAGS -o "../APK Quick Tester.exe" \
    main.o apk_core.o miniz.o $RES \
    -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -luser32 -lcomdlg32 -lwindowscodecs -ldxgi -lwininet

echo "==> limpando objetos"
rm -f main.o apk_core.o miniz.o app_res.o

echo "OK: ../APK Quick Tester.exe gerado"
