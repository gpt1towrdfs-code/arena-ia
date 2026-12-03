#!/usr/bin/env bash
# Build completo: APK + EXE + pacote .xz
set -euo pipefail
cd "$(dirname "$0")"

VER="${1:-1.1.1}"
ROOT="$(pwd)"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-21-openjdk-amd64}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/.android-sdk}"

echo "▶ 1/3  Windows (EXE)"
( cd windows
  if command -v rsrc >/dev/null; then rsrc -arch amd64 -ico icon.ico -manifest app.manifest -o rsrc.syso; fi
  GOOS=windows GOARCH=amd64 CGO_ENABLED=0 \
    go build -trimpath -ldflags "-s -w -H=windowsgui" -o "$ROOT/dist/VRMobileBridge_v${VER}.exe" . )

echo "▶ 2/3  Android (APK)"
( cd android && ${GRADLE:-$(command -v gradle || echo /opt/gradle-8.7/bin/gradle)} assembleRelease -q --no-daemon )
cp android/app/build/outputs/apk/release/app-release.apk "$ROOT/dist/VRMobileBridge_v${VER}.apk"

echo "▶ 3/3  Pacote .xz"
mkdir -p dist/pkg/src
cp "dist/VRMobileBridge_v${VER}.apk" "dist/pkg/"
cp "dist/VRMobileBridge_v${VER}.exe" "dist/pkg/"
rm -rf dist/pkg/src/*
cp -r android windows docs README.md build.sh dist/pkg/src/ 2>/dev/null || true
rm -rf dist/pkg/src/android/.gradle dist/pkg/src/android/build dist/pkg/src/android/app/build \
       dist/pkg/src/android/local.properties
tar -C dist/pkg -cf - . | xz -9 -T0 > "dist/VRMobileBridge_v${VER}.xz"

rm -rf dist/pkg
echo "✅ pronto em dist/"
ls -lh "dist/VRMobileBridge_v${VER}.apk" "dist/VRMobileBridge_v${VER}.exe" "dist/VRMobileBridge_v${VER}.xz"
