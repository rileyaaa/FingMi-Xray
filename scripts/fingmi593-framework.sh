#!/usr/bin/env bash
# SDK compile + controlled host replays only, never the product player or a signed APK.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
tests=(live-catalog-ownership settings-trust-save settings-clear-restart
       wake-network-retry subtitle-reset-ownership vod-source-ownership optical-admission)
for name in "${tests[@]}"; do bash -n "scripts/$name-check/replay.sh"; done
case "$*" in
    --source-only) ;;
    --runner)
        if [[ ${FINGMI_CENTRAL_LIMIT:-} == 1 ]]; then
            echo 'HOST_BLOCKED prior Gradle step hit Maven Central HTTP 429; no follow-up downloads or checks' >&2
            exit 75
        fi
        : "${RUNNER_TEMP:?Require isolated scratch}"
        : "${JAVA_HOME:?Require JDK21}"
        : "${ANDROID_HOME:?Require preinstalled SDK37.0}"
        "$JAVA_HOME/bin/java" -version
        "$JAVA_HOME/bin/javac" -version | grep -E '^javac 21([.]|$)'
        work=$(mktemp -d "$RUNNER_TEMP/fingmi593-framework.XXXXXXXX")
        trap 'rm -rf -- "$work"' EXIT
        ;;
    *) echo "usage: $0 --source-only|--runner" >&2; exit 2 ;;
esac

# Use only public, content-pinned stock fixture dependencies. Neither custom
# player AAR is obtained here. Each replay also checks its own inputs.
python3 -I - "$1" "${work:-}" "${tests[@]}" <<'PY'
from hashlib import sha256
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.request import urlopen
import sys

central = "https://repo.maven.apache.org/maven2/"
google = "https://dl.google.com/dl/android/maven2/"
pins = {
    "android-all.jar": (central, "org.robolectric", "android-all", "14-robolectric-10818077",
                        "6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977"),
    "exoplayer.aar": (google, "androidx.media3", "media3-exoplayer", "1.11.1",
                      "588592baec110837c33ce0c82bb76464203e6b0621177bbe5d88779001a6f1ed"),
    "common.aar": (google, "androidx.media3", "media3-common", "1.11.1",
                   "50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b"),
    "datasource.aar": (google, "androidx.media3", "media3-datasource", "1.11.1",
                       "490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b"),
    "media3-datasource-okhttp-1.11.1.aar": (google, "androidx.media3", "media3-datasource-okhttp", "1.11.1",
                                           "e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908"),
    "guava-33.4.6-jre.jar": (central, "com.google.guava", "guava", "33.4.6-jre",
                            "958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716"),
    "failureaccess-1.0.3.jar": (central, "com.google.guava", "failureaccess", "1.0.3",
                               "cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb"),
    "okhttp-jvm-5.5.1.jar": (central, "com.squareup.okhttp3", "okhttp-jvm", "5.5.1",
                            "4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047"),
    "okio-jvm-3.18.1.jar": (central, "com.squareup.okio", "okio-jvm", "3.18.1",
                           "b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be"),
    "kotlin-stdlib-2.1.21.jar": (central, "org.jetbrains.kotlin", "kotlin-stdlib", "2.1.21",
                                "263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8"),
}

def open_fixture(url, name):
    for attempt in range(2):
        try:
            return urlopen(url, timeout=75)
        except HTTPError as error:
            wait = (error.headers or {}).get("Retry-After")
            if error.code == 429 or wait is not None:
                delay = f"{wait}s" if wait and wait.isascii() and wait.isdigit() and len(wait) <= 9 else "unspecified"
                print(f"FIXTURE_BACKOFF {name} HTTP {error.code}; wait={delay}; no retry", flush=True)
                raise
            if attempt or not url.startswith(central) or error.geturl() != url or error.code not in (404, 502, 503, 504):
                raise
            error.close()
            print(f"FIXTURE_RETRY {name} HTTP {error.code}; same Central URL once", flush=True)
        sleep(5)


replays = [Path(f"scripts/{test}-check/replay.sh").read_text() for test in sys.argv[3:]]
replays.extend(Path(path).read_text() for path in (
    "scripts/exo-preload-check/run-admission.sh",
    "scripts/mpv-surface-probe/compile-owned-java-android.sh",
))
for name, (origin, group, artifact, version, expected) in pins.items():
    if not any(expected in script for script in replays):
        raise SystemExit(f"Unpinned fixture {name}")
    if sys.argv[1] != "--runner":
        continue
    file = f"{artifact}-{version}{Path(name).suffix}"
    url = origin + "/".join((group.replace(".", "/"), artifact, version, file))
    digest = sha256()
    limit = 200 << 20
    print(f"FIXTURE_CHECK {name}", flush=True)
    with open_fixture(url, name) as resp, (Path(sys.argv[2]) / name).open("xb") as out:
        if resp.status != 200 or resp.geturl() != url:
            raise SystemExit(f"Wrong archive origin for {name}")
        while chunk := resp.read(1 << 20):
            limit -= len(chunk)
            if limit < 0:
                raise SystemExit(f"Unexpected size of {name}")
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != expected:
        raise SystemExit(f"Wrong content for {name}")
    print("FIXTURE_OK", name, expected)
print("HOST_SOURCE_LOCK", len(replays), "replays;", len(pins), "pinned public dependencies")
PY
[[ $1 == --runner ]] || exit 0
echo 'Host-JDK fixture checks only; not a project JBR21 daemon or a TV runtime'
guava="$work/guava-33.4.6-jre.jar"
failure="$work/failureaccess-1.0.3.jar"
failed=()
for name in "${tests[@]}"; do
    case "$name" in
        wake-network-retry|subtitle-reset-ownership) extra=("$guava" "$failure") ;;
        vod-source-ownership) extra=("$work" "$work") ;;
        optical-admission) extra=("$guava" "$work") ;;
        *) extra=() ;;
    esac
    if bash "scripts/$name-check/replay.sh" "$JAVA_HOME" "$ANDROID_HOME" "$work" "${extra[@]}" "$work/$name"; then
        echo "HOST_OK $name"
    else
        failed+=("$name")
    fi
done
if FINGMI_TEST_DEPS="$work" bash scripts/fingmi593-tv-check.sh http; then
    echo 'HOST_OK http'
else
    failed+=(http)
fi
if bash scripts/exo-preload-check/run-admission.sh "$JAVA_HOME" "$ANDROID_HOME/platforms/android-37.0/android.jar" \
    "$work/common.aar" "$work/exoplayer.aar" "$work/android-all.jar" "$guava" "$work"; then
    echo 'HOST_OK stock-exo-preload'
else
    failed+=(stock-exo-preload)
fi
if bash scripts/mpv-surface-probe/compile-owned-java-android.sh "$JAVA_HOME" "$ANDROID_HOME" \
    "$work/common.aar" "$work/datasource.aar" "$work" "$guava" "$work/mpv-api24"; then
    echo 'HOST_OK owned-mpv-jni-dex'
else
    failed+=(owned-mpv-jni-dex)
fi
if (( ${#failed[@]} )); then
    echo "HOST_FAILURE ${failed[*]}" >&2
    exit 1
fi
echo '10/10 controlled host checks; no product playback, hardware Keystore or UI validation'

# These use the same verified bytes, not a second media download. The real
# app still requires a different, independently approved media receipt.
python3 -I -B scripts/test-fingmi593-media-snapshot.py "$work/common.aar"
if [[ ${FINGMI_CHECK_OWNED:-} == 1 ]]; then
    export FINGMI_AAR="$RUNNER_TEMP/fingmi593-owned/bridge.aar" FINGMI_TEST_DEPS="$work"
    bash scripts/fingmi593-jvm.sh
    bash scripts/fingmi593-owned-dex.sh
fi
