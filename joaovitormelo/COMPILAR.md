# Como compilar

## Versoes usadas
- JDK 11 (javac) para o servidor e o APK; JDK 21 para execucao.
- Android SDK: platform `android-37.2`, build-tools `37.0.0`, platform-tools 37.0.3.
- Android command-line tools (`commandlinetools-linux-11076708`).
- MinGW-w64 via llvm-mingw `20261215` (LLVM 23.1.8), host Linux x86_64.
- SDL 3.4.22, FFmpeg 9.1, libusb 1.0.30, Meson e Ninja (via pip), CMake 3.31.

## 1) Servidor (`scrcpy-server`)
```
cd windows/server
ANDROID_HOME=$SDK ANDROID_PLATFORM=37.2 ANDROID_BUILD_TOOLS=37.0.0 \
  JAVA_HOME=/caminho/jdk-11 BUILD_DIR=../../build/server ./build_without_gradle.sh
```

## 2) Aplicativo Android (APK)
```
cd android
ANDROID_HOME=$SDK ./build_apk.sh
```
Saida: `android/build/joaovitormelo-android.apk`. Na primeira execucao o script cria uma chave de assinatura em `~/private-keys/` (guarde esse arquivo; sem ele nao e possivel atualizar o app).

## 3) Cliente Windows (`.exe`)
1. Compile as dependencias estaticas (SDL3, libusb, FFmpeg) para x86_64-w64-mingw32, com o mesmo toolchain.
2. Crie um arquivo de cross-compilacao do Meson apontando para o toolchain e para o `pkgconfig` das dependencias.
3. Rode:
```
meson setup build-win64 windows --cross-file win64-cross.txt --buildtype release \
  -Dstatic=true -Dcompile_server=false -Dprebuilt_server=../build/server/scrcpy-server \
  -Dportable=true -Dd3d11va=false -Dv4l2=false -Dvaapi=false -Dvideotoolbox=false
meson compile -C build-win64
```
4. Copie `build-win64/app/scrcpy.exe` para uma pasta com `scrcpy-server`, `adb.exe`, `AdbWinApi.dll` e `AdbWinUsbApi.dll` (platform-tools oficiais do Google para Windows). Renomeie para `joaovitormelo-windows.exe`.

## Testes realizados nesta compilacao
- O servidor e o APK foram compilados e o APK foi verificado com apksigner (esquema v3).
- O `.exe` foi compilado (PE32+ x64, depende apenas de DLLs do Windows).
- Nao houve teste em aparelho ou em Windows real neste ambiente.
