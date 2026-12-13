#!/usr/bin/env bash
# Sourced by the isolated JVM and DEX checks only. This stock Media3 classpath
# is a compile fixture, never a substitute for the app's approved media inputs.
sdk="$ANDROID_HOME/platforms/android-37.0/android.jar"
tv=app/src/leanback/java/com/fingmi593/tv
media=app/src/main/java/com/fongmi/android/tv/player/media
sources=(tv-extension/src/main/java/com/fingmi593/policy/*.java "$tv"/*.java
         "$media"/{OpticalPlaybackAdmission,PlaybackNetworkScope,ConcatenatingUrl}.java
         app/src/main/java/com/fongmi/android/tv/playback/live/LiveSourceAdmission.java)
for unit in "${sources[@]}"; do test -f "$unit"; done

# Resolve one fresh debug output from the actual Gradle component build.
# Do not compile against invented CatVod stubs or a previous packaged APK.
mapfile -t cats < <(find catvod/build/intermediates/javac/debug -type f \
    -path '*/classes/com/github/catvod/net/OkHttp.class')
if [[ ${#cats[@]} != 1 ]]; then
    echo 'Run :catvod:compileDebugJavaWithJavac in a clean checkout first' >&2
    exit 2
fi
catvod=${cats[0]%/com/github/catvod/net/OkHttp.class}
test -f "$catvod/com/github/catvod/utils/Auth.class"
test -f "$catvod/com/github/catvod/utils/Auth\$Context.class"

printf '%s  %s\n' \
    bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$sdk" \
    5fb718ac5965513d7c275f4d1cb8be03f7ad2483fda8b6ad46d9ac1d88d116f6 "$FINGMI_AAR" | sha256sum -c --status
(cd "$FINGMI_TEST_DEPS" && sha256sum -c --status - <<'PINS'
50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b  common.aar
490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b  datasource.aar
e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908  media3-datasource-okhttp-1.11.1.aar
958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716  guava-33.4.6-jre.jar
cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb  failureaccess-1.0.3.jar
4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047  okhttp-jvm-5.5.1.jar
b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be  okio-jvm-3.18.1.jar
263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8  kotlin-stdlib-2.1.21.jar
PINS
)
unzip -p "$FINGMI_AAR" classes.jar > "$temp/native-classes.jar"
libs=("$temp/native-classes.jar" "$catvod")
for name in common datasource media3-datasource-okhttp-1.11.1; do
    unzip -p "$FINGMI_TEST_DEPS/$name.aar" classes.jar > "$temp/$name.jar"
    libs+=("$temp/$name.jar")
done
libs+=("$FINGMI_TEST_DEPS"/{guava-33.4.6-jre,failureaccess-1.0.3,okhttp-jvm-5.5.1,okio-jvm-3.18.1,kotlin-stdlib-2.1.21}.jar)
deps=$(IFS=:; echo "${libs[*]}")
echo "TV_COMBINED_INPUTS ${#sources[@]} production units; built CatVod, pinned bridge and stock Media3 fixture; not app inputs"
