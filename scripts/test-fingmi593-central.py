# SPDX-License-Identifier: GPL-3.0-only
"""Controlled CI-step replay. No Gradle, sleeps, requests or GitHub environment file."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
import subprocess

scripts = Path(__file__).resolve().parent
prebuild = (scripts / "fingmi593-prebuild.sh").read_text()
framework = (scripts / "fingmi593-framework.sh").read_text()
gradle = prebuild[prebuild.index('log="$work/gradle.log"'):prebuild.rindex('if [[ $1 == --runner ]]; then')]
guard = framework[framework.index("    --runner)\n") + len("    --runner)\n"):framework.index('        : "$' + '{RUNNER_TEMP')]
fixture = framework[framework.index("def open_fixture("):framework.index("replays = ")]
checks = 0


def check(value, label):
    global checks
    checks += 1
    if not value:
        print("FAIL", label)
        failures.append(label)


failures = []
central = "https://repo.maven.apache.org/maven2/"
throttle = "Could not GET '" + central + "org/apache/commons/commons-compress/1.28.0/commons-compress-1.28.0.pom'. Received status code 429 from server: Too Many Requests"
missing = """Execution failed for task ':buildSrc:compileGroovy'
Could not find org.apache.commons:commons-compress:1.28.0.
       - https://repo.maven.apache.org/maven2/org/apache/commons/commons-compress/1.28.0/commons-compress-1.28.0.pom"""
stub = """
set -euo pipefail
work="$PWD"
sleep() { :; }
run_gradle() {
    echo called >> calls
    if [[ $# == 0 ]]; then
        if [[ $FIRST == ok ]]; then return 0; fi
        echo "$FIRST"; return 23
    fi
    if [[ $SECOND == ok ]]; then return 0; fi
    echo "$SECOND"; return 24
}
"""
for first, second, blocked in [
    ("ok", "", False),
    (missing, "ok", False),
    (throttle, "", True),
    (throttle.replace("GET", "HEAD"), "", True),
    (missing, throttle, True),
    (missing, "unavailable", False),
    (throttle.replace("429", "403"), "", False),
    (throttle.replace(central, "https://fixture.invalid/"), "", False),
    ("unrelated failure on line 429", "", False),
]:
    with TemporaryDirectory() as td:
        output = Path(td) / "env"
        output.touch()
        env = dict(GITHUB_ACTIONS="true", GITHUB_ENV=str(output), FIRST=first, SECOND=second)
        result = subprocess.run(["bash", "-c", stub + gradle, "check", "--components"], cwd=td, env=env, capture_output=True)
        expected = 0 if "ok" in (first, second) else (24 if second else 23)
        check(result.returncode == expected, "gradle exit preserved")
        check((Path(td) / "calls").read_text().count("called") == (2 if second else 1), "retry count")
        check(output.read_text() == ("FINGMI_CENTRAL_LIMIT=1\n" if blocked else ""), "same-origin failure propagation")

for limited in ("", "1"):
    result = subprocess.run(["bash", "-c", "set -euo pipefail\n" + guard + "exit 0\n"],
                            env=dict(FINGMI_CENTRAL_LIMIT=limited), capture_output=True)
    check(result.returncode == (75 if limited else 0), "runner gate before downloads")


def exercise(status, retry_after, attempts, retry_status=None):
    url = central + "pinned"
    calls = []
    delays = []

    def request(target, timeout):
        calls.append(target)
        code = status if len(calls) == 1 else retry_status
        if code:
            header = {"Retry-After": retry_after} if retry_after is not None else {}
            raise HTTPError(target, code, "", header, None)
        return "success"

    ns = dict(HTTPError=HTTPError, central=central, urlopen=request, sleep=delays.append)
    exec(fixture, ns)
    with redirect_stdout(StringIO()) as log:
        try:
            answer = ns["open_fixture"](url, "pinned")
        except HTTPError as error:
            answer = error.code
            error.close()
    check(calls == [url] * attempts, "same URL and expected count")
    check(delays == ([5] if attempts == 2 else []), "no immediate retry with server backoff")
    check(answer == ((retry_status or "success") if attempts == 2 else status), "propagate failure")
    if status == 429 or retry_status == 429 or retry_after:
        check("FIXTURE_BACKOFF" in log.getvalue(), "backoff logged")
        check("untrusted" not in log.getvalue(), "no raw response header in workflow output")


for code in (404, 502, 503, 504):
    exercise(code, None, 2)
exercise(503, "120", 1)
exercise(503, "Fri, 01 Jan 2027 01:00:00 GMT", 1)
exercise(429, "untrusted", 1)
exercise(429, None, 1)
exercise(404, None, 2, 429)
exercise(403, None, 1)
print(f"CENTRAL_BACKOFF {checks - len(failures)}/{checks} synthetic HTTP and shell, no network")
if failures:
    raise SystemExit(1)
