#!/usr/bin/env bash
# Compila o APK sem Gradle usando as ferramentas oficiais do Android SDK.
# Requisitos: ANDROID_HOME (platform android-37.2, build-tools 37.0.0) e JDK 11+.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:?defina ANDROID_HOME}"
PLATFORM="$SDK/platforms/android-37.2/android.jar"
BT="$SDK/build-tools/37.0.0"
OUT="${OUT:-$HERE/build}"
KS="${KEYSTORE:-$HOME/private-keys/nexomirror-debug.jks}"
rm -rf "$OUT" && mkdir -p "$OUT/classes" "$OUT/dex"

# 1) recursos + manifesto (minSdk 29 = Android 10; targetSdk 36)
"$BT/aapt2" compile --dir "$HERE/res" -o "$OUT/res.zip"
"$BT/aapt2" link -I "$PLATFORM" --manifest "$HERE/AndroidManifest.xml" -R "$OUT/res.zip" \
  --min-sdk-version 29 --target-sdk-version 36 --version-code 2 --version-name 2.0 \
  -o "$OUT/base.apk"

# 2) Java -> classes
javac -source 8 -target 8 -Xlint:-options -cp "$PLATFORM" -d "$OUT/classes" \
  $(find "$HERE/src" -name '*.java')

# 3) classes -> classes.dex
"$BT/d8" --lib "$PLATFORM" --min-api 29 --output "$OUT/dex" $(find "$OUT/classes" -name '*.class')

# 4) junta o dex no APK
cp "$OUT/base.apk" "$OUT/unsigned.apk"
(cd "$OUT/dex" && zip -q -j "$OUT/unsigned.apk" classes.dex)

# 5) alinhamento e assinatura (chave dedicada gerada na primeira execucao)
if [ ! -f "$KS" ]; then
  mkdir -p "$(dirname "$KS")"
  keytool -genkeypair -v -keystore "$KS" -storepass nexomirror -keypass nexomirror \
    -alias nexomirror -keyalg RSA -keysize 2048 -validity 20000 \
    -dname "CN=NexoMirror, OU=Dev, O=NexoMirror, C=BR" >/dev/null
fi
"$BT/zipalign" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:nexomirror --key-pass pass:nexomirror \
  --ks-key-alias nexomirror --out "$OUT/nexomirror-android.apk" "$OUT/aligned.apk"
"$BT/apksigner" verify --min-sdk-version 29 --verbose "$OUT/nexomirror-android.apk"
echo "APK pronto: $OUT/nexomirror-android.apk"
