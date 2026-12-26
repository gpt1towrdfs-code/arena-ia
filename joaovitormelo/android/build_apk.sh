#!/usr/bin/env bash
# Compila o APK sem Gradle usando as ferramentas oficiais do Android SDK.
# Requisitos: ANDROID_HOME (platform android-37.2, build-tools 37.0.0) e JDK 11+.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:?defina ANDROID_HOME}"
PLATFORM="$SDK/platforms/android-37.2/android.jar"
BT="$SDK/build-tools/37.0.0"
OUT="${OUT:-$HERE/build}"
KS="${KEYSTORE:-$HOME/private-keys/joaovitormelo-debug.jks}"
rm -rf "$OUT" && mkdir -p "$OUT/classes" "$OUT/dex"

# 1) recursos + manifesto (minSdk 29 = Android 10; targetSdk 36)
"$BT/aapt2" link -I "$PLATFORM" --manifest "$HERE/AndroidManifest.xml" \
  --min-sdk-version 29 --target-sdk-version 36 --version-code 1 --version-name 1.0 \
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
  keytool -genkeypair -v -keystore "$KS" -storepass joaovitormelo -keypass joaovitormelo \
    -alias joaovitormelo -keyalg RSA -keysize 2048 -validity 20000 \
    -dname "CN=joaovitormelo, OU=Dev, O=joaovitormelo, C=BR" >/dev/null
fi
"$BT/zipalign" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:joaovitormelo --key-pass pass:joaovitormelo \
  --ks-key-alias joaovitormelo --out "$OUT/joaovitormelo-android.apk" "$OUT/aligned.apk"
"$BT/apksigner" verify --min-sdk-version 29 --verbose "$OUT/joaovitormelo-android.apk"
echo "APK pronto: $OUT/joaovitormelo-android.apk"
