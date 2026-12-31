#!/usr/bin/env bash
# Shared exact TV build; current/ and reference/ checked out. No signing secrets here.
set -euo pipefail
case "${1:?test or release}" in
  test) variant=Debug; materialize_mode=();;
  release) variant=Release; materialize_mode=(--release);;
  *) exit 2;;
esac
(cd current
set -euo pipefail
test "$RUNNER_ENVIRONMENT" = github-hosted
python3 -I -B scripts/tv598/materialize.py "$RUNNER_TEMP/tv598-project" "${materialize_mode[@]}"
)
set -euo pipefail
python3 -I -B current/scripts/tv598/restore-build-inputs.py "$RUNNER_TEMP/tv598-durable-inputs"
cp "$RUNNER_TEMP/tv598-durable-inputs/tv598-component-materials.zip" "$RUNNER_TEMP/tv598-inputs.zip"

set -euo pipefail
export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
test -f reference/REFERENCE.json
python3 -I -B current/scripts/tv598/prepare-inputs.py \
  "$RUNNER_TEMP/tv598-inputs.zip" "$GITHUB_WORKSPACE/reference" \
  "$RUNNER_TEMP/tv598-project" "$ANDROID_HOME/platforms/android-37.0/android.jar"

set -euo pipefail
python3 -I -B current/scripts/tv598/install-current-bridge.py "$RUNNER_TEMP/tv598-durable-inputs/tv598-current-bridge.zip" "$RUNNER_TEMP/tv598-project"

set -euo pipefail
python3 -I -B - <<'PY'
from pathlib import Path
from urllib.request import urlopen
from hashlib import sha256
import io, os, zipfile
url = "https://services.gradle.org/distributions/gradle-9.7.1-bin.zip"
with urlopen(url, timeout=120) as response:
    data = response.read(256 * 1024 * 1024)
assert sha256(data).hexdigest() == "acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a"
target = Path(os.environ["RUNNER_TEMP"]) / "gradle-dist"
with zipfile.ZipFile(io.BytesIO(data)) as archive:
    assert archive.testzip() is None
    for name in archive.namelist():
        path = Path(name)
        assert not path.is_absolute() and ".." not in path.parts
    archive.extractall(target)
(target / "gradle-9.7.1/bin/gradle").chmod(0o755)
print("TV598_GRADLE_VERIFIED 9.7.1")
PY

set -euo pipefail
export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
export GRADLE_USER_HOME="$RUNNER_TEMP/tv598-gradle-home"
printf 'sdk.dir=%s\n' "$ANDROID_HOME" > "$RUNNER_TEMP/tv598-project/local.properties"
"$RUNNER_TEMP/gradle-dist/gradle-9.7.1/bin/gradle" \
  -p "$RUNNER_TEMP/tv598-project" --no-daemon --no-configuration-cache --console=plain \
  -Dorg.gradle.jvmargs="-Xmx4g -Dfile.encoding=UTF-8" --max-workers=2 \
  :app:assembleLeanback"$variant" \
  2>&1 | tee "$RUNNER_TEMP/tv598-build.log"

export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
python3 -I -B current/scripts/tv598/typecheck-owned.py "$RUNNER_TEMP/tv598-project"
if [ "$variant" = Debug ]; then
  python3 -I -B current/scripts/tv598/package-test-apks.py "$RUNNER_TEMP/tv598-project" "$ANDROID_HOME" "$RUNNER_TEMP/tv598-pair"
else
  python3 -I -B current/scripts/tv598/package-release-apks.py stage "$RUNNER_TEMP/tv598-project" "$ANDROID_HOME" "$RUNNER_TEMP/tv598-unsigned"
fi
