# Como compilar

## Versoes usadas
- Android SDK: platform android-37.2, build-tools 37.0.0, platform-tools 37.0.3.
- JDK 11 (javac) para servidor e APK.
- llvm-mingw 20261215 (LLVM 23.1.8), host Linux x86_64.
- SDL 3.4.22, FFmpeg 9.1, libusb 1.0.30 (estaticos), Meson e Ninja (pip), CMake 3.31.

## 1) Servidor Android (`scrcpy-server`)
```
cd windows-client/server
ANDROID_HOME=$SDK ANDROID_PLATFORM=37.2 ANDROID_BUILD_TOOLS=37.0.0 \
  JAVA_HOME=/caminho/jdk-11 BUILD_DIR=../../build/server ./build_without_gradle.sh
```

## 2) Aplicativo Android (APK)
```
cd android
ANDROID_HOME=$SDK ./build_apk.sh
```
Saida: `android/build/nexomirror-android.apk`. A chave de assinatura e criada em `~/private-keys/` na primeira execucao; guarde-a.

## 3) Cliente de espelhamento para Windows
Compile SDL3, libusb e FFmpeg estaticos para x86_64-w64-mingw32 (com `--enable-decoder=h264,hevc,av1,vp8,vp9,opus,aac,flac` no FFmpeg) e rode:
```
meson setup build-win64 windows-client --cross-file win64-cross.txt --buildtype release \
  -Dstatic=true -Dcompile_server=false -Dprebuilt_server=../build/server/scrcpy-server \
  -Dportable=true -Dd3d11va=false -Dv4l2=false -Dvaapi=false -Dvideotoolbox=false
meson compile -C build-win64
```
Resultado: `build-win64/app/scrcpy.exe`.

## 4) Launcher (`NexoMirror.exe`)
1. Copie para `launcher/payload/`: `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll` (platform-tools oficiais do Google para Windows), `scrcpy-server`, `scrcpy.exe` renomeado para `nexomirror-core.exe`, e `scrcpy.png`.
2. Rode:
```
cd launcher
MINGW=/caminho/llvm-mingw/bin ./build_launcher.sh
```
Saida: `launcher/NexoMirror.exe`.
