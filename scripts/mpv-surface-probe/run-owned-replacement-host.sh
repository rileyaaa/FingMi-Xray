#!/usr/bin/env bash
# Explicitly optional offline contract bench. Does not run Android, enter a product build, or fetch inputs.
set -euo pipefail
die() { printf 'Linux host-only bench unavailable: %s\n' "$*" >&2; exit 2; }
if [[ $# != 5 || ${1:-} != --linux-host-only || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  cat >&2 <<USAGE
usage: $0 --linux-host-only JDK21 OFFLINE_INPUT_DIR VERIFIED_NDK_R30 TRUSTED_TAGGED_MPV_PRODUCER
This verifies stock Media3 on a Linux JVM and owned MPV through an EGL pbuffer, not the Android App, APK or a TV.
OFFLINE_INPUT_DIR: android-37.0.jar, android-all-14.jar, media3-common-1.11.1.aar,
  media3-datasource-1.11.1.aar, media3-datasource-okhttp-1.11.1.aar, guava-33.4.6-jre.jar,
  failureaccess-1.0.3.jar, okhttp-jvm-5.5.1.jar, okio-jvm-3.18.1.jar, kotlin-stdlib-2.1.21.jar.
Use trusted local copies; this command fetches nothing. Requires Linux Mesa EGL/GLES/llvmpipe,
  bash, coreutils, unzip, native compiler, linker tools, and ffmpeg for ephemeral authored AV fixtures.
The tagged 0.41/8.1.4 output is from scripts/fingmi593-mpv-open-spike.sh with host EGL and owned frame tags enabled.
USAGE
  exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
bench="$here/replacement-host-bench"
jdk=$(realpath -e -- "$2") || die 'JDK21 missing'
inputs=$(realpath -e -- "$3") || die 'offline input directory missing'
ndk=$(realpath -e -- "$4") || die 'verified NDK r30 missing'
producer=$(realpath -e -- "$5") || die 'trusted tagged MPV producer missing'
for c in java javac; do [[ -x "$jdk/bin/$c" ]] || die "JDK executable missing: $c"; done
unset LD_PRELOAD JDK_JAVA_OPTIONS JAVA_TOOL_OPTIONS _JAVA_OPTIONS
"$jdk/bin/java" -version 2>&1 | grep -E '^((open)?jdk|java) version "21([."]|$)' >/dev/null ||
  die 'requires a JDK 21 Linux host runtime'

for c in cc c++ ffmpeg timeout unzip sha256sum awk ldd realpath mktemp readelf; do
  command -v "$c" >/dev/null || die "missing host tool: $c"
done
verify() {
  local digest=$1 file=$2 got
  [[ -f "$file" ]] || die "required input missing: $(basename -- "$file")"
  got=$(sha256sum -- "$file")
  [[ ${got:0:64} == "$digest" ]] || die "required input checksum mismatch: $(basename -- "$file")"
}
while read -r sum rel; do verify "$sum" "$inputs/$rel"; done <<'INPUTS'
bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 android-37.0.jar
6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 android-all-14.jar
50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b media3-common-1.11.1.aar
490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b media3-datasource-1.11.1.aar
e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908 media3-datasource-okhttp-1.11.1.aar
958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 guava-33.4.6-jre.jar
cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb failureaccess-1.0.3.jar
4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 okhttp-jvm-5.5.1.jar
b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be okio-jvm-3.18.1.jar
263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 kotlin-stdlib-2.1.21.jar
INPUTS
grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties" || die 'wrong NDK release'
[[ -r "$producer/HOST_EGL_MODE" && $(cat "$producer/HOST_EGL_MODE") == 1 ]] || die 'producer must enable host EGL'
[[ -r "$producer/FRAME_TAG_MODE" && $(cat "$producer/FRAME_TAG_MODE") == 1 ]] || die 'producer must enable owned frame tags'
inc="$producer/src/mpv-0.41.0/include"
libs="$producer/linux-host/prefix/lib"
ff="$producer/ffmpeg/linux-host"
verify ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209 "$producer/source-inputs/mpv-0.41.0.tar.gz"
verify 8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac "$producer/ffmpeg/ffmpeg-8.1.4.tar.xz"
verify 3c073236a09cb456c6e80587d5523c8771c32fb22ca014e0f99cc3d43905b75c "$inc/mpv/client.h"
for file in mpv-v0.41.0-owned-frame.patch fingmi593_owned_frame.h; do
  pin=$(awk -v name="mpv-surface-probe/$file" '$2==name&&NF==2{print $1}' "$producer/MPV_SOURCE_PATCH_SHA256SUMS") ||
    die 'producer has no frame source manifest'
  [[ "$pin" =~ ^[a-f0-9]{64}$ ]] || die "producer frame patch proof missing: $file"
  verify "$pin" "$here/$file"
done
cmp -s "$here/fingmi593_owned_frame.h" "$inc/mpv/fingmi593_owned_frame.h" || die 'producer header does not match the source tree'
[[ -r "$libs/libmpv.so.2" && -r "$ff/libffmpeg.so" ]] || die 'incomplete tagged host closure'
readelf -W --dyn-syms "$libs/libmpv.so.2" | grep -w 'mpv_fingmi593_render_owned_frame' >/dev/null ||
  die 'producer lacks the real owned-frame render symbol'
export LD_LIBRARY_PATH="$libs:$ff"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/fingmi593-replacement-host.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp"/{classes,jni,gl,src/android/os}
gl="$ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/include"
cp -R "$gl/"{EGL,GLES2,KHR} "$tmp/gl/"
# The only Java platform shims model scheduling and a monotonic clock on the host.
cat > "$tmp/src/android/os/Looper.java" <<'JAVA'
package android.os;
public final class Looper {
    private static final ThreadLocal<Looper> ACTIVE=new ThreadLocal<>();
    private final Thread worker=Thread.currentThread();
    public static Looper myLooper(){return ACTIVE.get();}
    public static Looper bindForHost(){Looper l=new Looper();ACTIVE.set(l);return l;}
    public Thread getThread(){return worker;}
    @Override public String toString(){return "host-application-loop";}
}
JAVA
cat > "$tmp/src/android/os/SystemClock.java" <<'JAVA'
package android.os;
public final class SystemClock {
    public static long elapsedRealtime(){return java.lang.System.nanoTime()/1000000;}
    public static long uptimeMillis(){return elapsedRealtime();}
    public static long elapsedRealtimeNanos(){return java.lang.System.nanoTime();}
}
JAVA
cp="$inputs/guava-33.4.6-jre.jar:$inputs/failureaccess-1.0.3.jar:$inputs/okhttp-jvm-5.5.1.jar:$inputs/okio-jvm-3.18.1.jar:$inputs/kotlin-stdlib-2.1.21.jar"
for aar in common datasource datasource-okhttp; do
  unzip -p "$inputs/media3-$aar-1.11.1.aar" classes.jar > "$tmp/$aar.jar"
  cp="$cp:$tmp/$aar.jar"
done
native="$root/app/src/leanback/java/com/fingmi593/tv"
media="$root/app/src/main/java/com/fongmi/android/tv/player/media"
"$jdk/bin/javac" --release 17 --add-modules jdk.httpserver -encoding UTF-8 -cp "$inputs/android-37.0.jar:$cp"     -d "$tmp/classes" -h "$tmp/jni" "$tmp/src/android/os/"*.java "$bench/MpvOwnedReplacementHostBench.java"     "$native/"{MpvOwnedBridge,MpvOwnerHttpInput,MpvProgressiveInput}.java     "$media/"{OpticalPlaybackAdmission,PlaybackNetworkScope}.java     "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java     "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java"
cc -shared -fPIC -I"$jdk/include" -I"$jdk/include/linux" "$here/progressive-host-properties.c" -o "$tmp/properties.so"
symbols=()
for f in newSurfaceOwner closeSurfaceOwner surface beginMedia present; do
  symbols+=("-DJava_com_fingmi593_tv_MpvOwnedRenderHostTest_$f=Java_com_fingmi593_tv_ReplacementRenderHost_$f")
done
c++ -std=c++17 -shared -fPIC -O2 -Wall -Wextra -Werror -DFINGMI593_PROVEN_SCRIPTLESS=1 "${symbols[@]}"     -I"$jdk/include" -I"$jdk/include/linux" -I"$tmp/gl" -I"$inc" -I"$inc/mpv" -I"$here" -Wl,-z,defs     -include "$tmp/jni/com_fingmi593_tv_ReplacePlayer.h" -include "$tmp/jni/com_fingmi593_tv_MpvOwnedBridge.h"     -include "$tmp/jni/com_fingmi593_tv_ReplacementRenderHost.h" "$bench/host-support.cpp"     "$here/"{MpvAndroidOwnedBinding.cpp,MpvOwnedBridgeJni.cpp,MpvOwnedRenderHost.cpp}     -L"$libs" -lmpv -l:libEGL.so.1 -l:libGLESv2.so.2 -ldl -o "$tmp/player.so"
ldd -r "$tmp/player.so" > "$tmp/link"
if grep -E 'not found|undefined symbol' "$tmp/link"; then die 'host closure cannot be resolved'; fi
grep -F "$libs/libmpv.so.2" "$tmp/link" >/dev/null && grep -F "$ff/libffmpeg.so" "$tmp/link" >/dev/null ||
  die 'refusing a system or unrelated fallback library'
for pair in red:48000 lime:32000; do
  color="${pair%:*}"; rate="${pair#*:}"
  # Do not load fixture files from the caller. Every run makes the same synthetic red/lime programs.
  ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i "color=c=$color:s=96x64:r=25:d=10"       -f lavfi -i "sine=frequency=997:duration=10:sample_rate=$rate" -map 0:v:0 -map 1:a:0       -threads 1 -c:v mpeg4 -bf 0 -g 1 -q:v 3 -c:a pcm_s16le -fflags +bitexact "$tmp/$color.mkv"
done
timeout -k 2 30 env EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe    "$jdk/bin/java" --add-modules jdk.httpserver -Xcheck:jni -cp "$tmp/classes:$inputs/android-all-14.jar:$cp"    com.fingmi593.tv.MpvOwnedReplacementHostBench linux-host-only    "$tmp/properties.so" "$tmp/player.so" "$tmp/red.mkv" "$tmp/lime.mkv"
