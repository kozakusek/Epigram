#!/bin/sh
# Builds Epigram.apk without the Android SDK.
# Debian/Ubuntu: apt install aapt apksigner zipalign dalvik-exchange android-sdk-platform-23 default-jdk
# Signing: KEYSTORE_FILE and KEYSTORE_PASSWORD, key alias "epigram".
set -e
cd "$(dirname "$0")"
: "${KEYSTORE_FILE:?path to the keystore}" "${KEYSTORE_PASSWORD:?keystore password}"
export KEYSTORE_PASSWORD
JAR=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
rm -rf build && mkdir -p build/gen build/cls build/stubs build/assets
cp assets/bridge.js ../userscript/epigram.user.js build/assets/
aapt package -f -m -J build/gen -M AndroidManifest.xml -S res -A build/assets -I "$JAR" -0 arsc -F build/app.apk
javac -Xlint:-options -source 8 -target 8 -encoding UTF-8 -bootclasspath "$JAR" -d build/stubs stubs/android/webkit/*.java
javac -Xlint:-options -source 8 -target 8 -encoding UTF-8 -bootclasspath "$JAR:build/stubs" -d build/cls \
  src/local/epigram/web/*.java build/gen/local/epigram/web/R.java
dalvik-exchange --dex --min-sdk-version=26 --output=build/classes.dex build/cls
(cd build && aapt add app.apk classes.dex >/dev/null)
zipalign -f 4 build/app.apk build/aligned.apk
apksigner sign --ks "$KEYSTORE_FILE" --ks-key-alias epigram --ks-pass env:KEYSTORE_PASSWORD \
  --v4-signing-enabled false --out Epigram.apk build/aligned.apk
apksigner verify Epigram.apk && echo "Built android-web/Epigram.apk"
