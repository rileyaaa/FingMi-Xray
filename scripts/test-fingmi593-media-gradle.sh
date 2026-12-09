#!/usr/bin/env bash
# Exact Gradle provider/task proof only. No Android plugin, fake AAR, network resolution or packaging.
set -euo pipefail
umask 077
[[ $# == 2 && -n ${JAVA_HOME:-} ]] || {
  echo 'Usage: JAVA_HOME=<JDK21> bash scripts/test-fingmi593-media-gradle.sh <verified Gradle 9.7.1 ZIP> <fresh external output>' >&2
  exit 2
}
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
archive=$(realpath -e -- "$1")
digest=acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a
grep -Fxq "distributionSha256Sum=$digest" "$root/gradle/wrapper/gradle-wrapper.properties"
printf '%s  %s\n' "$digest" "$archive" | sha256sum -c -
mkdir -- "$2"
out=$(realpath -e -- "$2")
if [[ "$out" == "$root" || "$out" == "$root/"* ]]; then
  echo 'Test outputs must be outside the source checkout' >&2
  exit 2
fi
unzip -q -- "$archive" -d "$out/tool"
export GRADLE_USER_HOME="$out/gradle-home"
export LC_ALL=C
g="$out/tool/gradle-9.7.1/bin/gradle"
(cd "$out"; "$g" --version) | tee "$out/gradle-version.log"
mkdir "$out/"{leanback,mpv,approved,other}
python3 - "$out" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

base = Path(sys.argv[1])
for name in ("approved", "other"):
    receipt = json.dumps({
        "schema": 1,
        "tv_source": "cdc311120b03c310f8b475ae89108b6e178a052d",
        "source_receipt": "intentionally incomplete fixture, no real archives: " + name,
        "archives": [{"file": file, "sha256": "0" * 64} for file in
                     ("lib-mpvplayer-release.aar", "lib-decoder-ffmpeg-release.aar")],
    }, sort_keys=True).encode()
    (base / name / "fingmi593-media-inputs.json").write_bytes(receipt)
    (base / name / "fixture.sha256").write_text(hashlib.sha256(receipt).hexdigest())
PY
for project in leanback mpv; do
  fixture="$out/$project"
  printf 'rootProject.name = "%s"\n' "$project" > "$fixture/settings.gradle"
  src="$fixture/buildSrc/src/main"
  mkdir -p "$src"
  cp -R -- "$root/buildSrc/src/main/groovy" "$src/"
  grep -Fxq 'commonsCompress = "1.28.0"' "$root/gradle/libs.versions.toml"
  cat > "$fixture/buildSrc/build.gradle" <<'BUILD'
plugins { id 'groovy' }
// The verified Gradle distribution itself includes the same pinned Commons
// Compress dependency. This fixture needs no Artifact repositories or AGP.
dependencies {
    implementation gradleApi()
    implementation localGroovy()
    implementation fileTree(dir: new File(gradle.gradleHomeDir, 'lib'),
            include: ['commons-compress-1.28.0.jar', 'commons-io-*.jar', 'commons-codec-*.jar', 'commons-lang3-*.jar'])
}
BUILD
  cat > "$fixture/build.gradle" <<'BUILD'
import com.fongmi.gradle.Fingmi593MediaInputs
import com.fongmi.gradle.PrepareRuntimeTask
import com.fongmi.gradle.VerifyMpvNativeTask
import org.gradle.api.DefaultTask
import org.gradle.api.provider.Property
import org.gradle.api.tasks.Input
import org.gradle.api.tasks.TaskAction

abstract class MediaRoute extends DefaultTask {
    @Input abstract Property<String> getSummary()
    @TaskAction void display() { println(summary.get()) }
}

def source = layout.dir(providers.gradleProperty('sourceRepo').map { new File(it) }).get()
def media = new Fingmi593MediaInputs(project, source)
def digest = providers.gradleProperty('fingmiMediaReceiptSha256').orElse('')
def isHost = rootProject.name == 'leanback'

// Deliberately query early without any task dependency, like an eager artifact client.
if (providers.gradleProperty('resolveOnConfigure').isPresent()) {
    if (isHost) files(media.archiveFiles).files else media.mpvArchive.get()
    println('ERROR: UNVERIFIED_MEDIA_RETURNED')
}

tasks.register('printRouteWithoutInputs', MediaRoute) {
    summary.set(media.directory.zip(digest) { dir, locked -> "ROUTE ${dir.asFile.canonicalPath} ${locked}".toString() })
}
if (isHost) {
    tasks.register('consumer', VerifyMpvNativeTask) {
        mpvArchive.set(media.mpvArchive)
        ffmpegArchive.set(media.ffmpegArchive)
        abis.set(['arm64-v8a', 'armeabi-v7a'])
        dependsOn(media.verification)
        doFirst { println('ERROR: DOWNSTREAM_CONSUMER_RAN') }
    }
} else {
    tasks.register('consumer', PrepareRuntimeTask) {
        module.set('mpv')
        abi.set('arm64-v8a')
        versionCode.set(1)
        versionName.set('test-only')
        inputArchive.set(media.mpvArchive)
        ffmpegAar.set(media.ffmpegArchive)
        outputDirectory.set(layout.buildDirectory.dir('test-only'))
        dependsOn(media.verification)
        doFirst { println('ERROR: DOWNSTREAM_CONSUMER_RAN') }
    }
}
tasks.register('unrelated', MediaRoute) { summary.set('UNRELATED_CONFIGURATION_OK') }
BUILD
done

approved=$(cat "$out/approved/fixture.sha256")
invoke() {
  local project=$1 target=$2 media=$3 sha=$4
  shift 4
  "$g" --offline --console=plain --no-daemon --project-dir "$out/$project" \
    -PsourceRepo="$root" -PfingmiMediaDir="$media" -PfingmiMediaReceiptSha256="$sha" "$target" "$@"
}
reject() {
  local project=$1 target=$2 label=$3 media=$4 sha=$5 reason=$6
  shift 6
  local log="$out/$project-$label.log"
  if invoke "$project" "$target" "$media" "$sha" "$@" > "$log" 2>&1; then
    echo "Unexpected pass: $project $label" >&2; return 1
  fi
  grep -F -- "$reason" "$log"
  if grep -Eq '^ERROR: (DOWNSTREAM_CONSUMER_RAN|UNVERIFIED_MEDIA_RETURNED)' "$log"; then
    echo "Verification bypass: $project $label" >&2; return 1
  fi
}

for project in leanback mpv; do
  invoke "$project" printRouteWithoutInputs "$out/approved" "$approved" >"$out/$project-route.log"
  grep '^ROUTE ' "$out/$project-route.log" >"$out/$project-path.txt"
  invoke "$project" unrelated "$out/approved" '' >"$out/$project-unrelated.log"
  grep -Fx 'UNRELATED_CONFIGURATION_OK' "$out/$project-unrelated.log"
  reject "$project" consumer mismatched "$out/other" "$approved" 'approved media receipt SHA-256 mismatch'
  reject "$project" consumer missing-archives "$out/approved" "$approved" 'actual and receipted archive sets differ'
  reject "$project" unrelated eager "$out/approved" "$approved" 'actual and receipted archive sets differ' -PresolveOnConfigure=true
done
cmp "$out/leanback-path.txt" "$out/mpv-path.txt"
reject mpv unrelated eager-missing-sha "$out/approved" '' 'approved media receipt SHA-256 missing or invalid' -PresolveOnConfigure=true
reject leanback unrelated eager-repo-directory "$root/app/libs" "$approved" 'must be outside the source checkout' -PresolveOnConfigure=true
[[ -z $(find "$out/approved" "$out/other" -name '*.aar' -print) ]]
echo 'PASS: verified Gradle 9.7.1, same host/runtime lock, early and pre-task refusal; no AAR or APK'
