"""Offline positive/negative checks for the actual 593 compile-only inputs.

Usage: test-tv-project.py LOCKED_FILES [EXACT_SAME_JOB_BRIDGE_AAR]
LOCKED_FILES includes the two previously locked app-binding.lock support jars.
"""
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

gate = runpy.run_path(str(Path(__file__).with_name("tv-project.py")))
require, resolve = gate["require"], gate["resolve"]
repo = gate["REPO"]


def reject(text, fn):
    try:
        fn()
    except ValueError as e:
        require(text in str(e), str(e))
        return
    raise AssertionError("Expected rejection: " + text)


def test(root, temp, aar):
    def area(name):
        base = temp / name
        (base / "tv-bindings").mkdir(parents=True)
        for jar in gate["REUSED"]:
            shutil.copyfile(root / jar, base / "tv-bindings" / jar)
        return base

    with patch.dict(os.environ, FINGMI_CENTRAL_LIMIT="1"):
        reject("backoff", lambda: resolve(None, temp, set()))
    bad = temp / "bad"
    bad.mkdir()
    reject("Missing", lambda: resolve(bad, area("missing"), set()))
    bad_input = bad / gate["pins"]()[0][1]
    bad_input.write_bytes(b"wrong")
    reject("Wrong SHA-256", lambda: resolve(bad, area("damaged"), set()))
    reject("Wrong SHA-256", lambda: gate["bridge"](bad_input, temp, set()))
    reject("Missing", lambda: gate["bridge"](bad / "bridge.aar", temp, set()))
    reject("Unknown build", lambda: gate["config"]([], bad, "mobile"))
    initial = {"com.github.bassaer.library.MDColor"}
    existing = initial.copy()
    reject("Conflicting", lambda: resolve(root, area("conflict"), existing))
    require(initial == existing, "Partial classpath change")
    prefixes = ("org.schabi.newpipe.", "com.github.bassaer.", "jahirfiquitiva.", "me.jessyan.")
    imports = {name for layer in ("main", "leanback")
               for path in (repo / "app/src" / layer / "java").rglob("*.java")
               for name in re.findall(r"^import ([\w.]+);", path.read_text(), re.M) if name.startswith(prefixes)}
    require(imports and all(any(i.startswith(p) for i in imports) for p in prefixes), "Missing consumer")
    for kind in ("debug", "release"):
        work, names = area(kind), set()
        config, libs = resolve(root, work, names, kind)
        require(len(libs) == 4 and imports <= names and "kotlin.Unit" not in names,
                "Missing imports or generator jars leaked")
        fields = dict(re.findall(r"public static final \w+ (\w+) = ([^;]+);", config.read_text()))
        require(fields == {
            "DEBUG": 'Boolean.parseBoolean("true")' if kind == "debug" else "false",
            "BUILD_TYPE": f'"{kind}"', "APPLICATION_ID": '"com.fongmi.android.tv"',
            "FLAVOR": '"leanback"', "FLAVOR_device": '"leanback"',
            "VERSION_CODE": "593", "VERSION_NAME": '"5.9.3"'
        }, "Unexpected variant fields")
        app = repo / "app/src/main/java/com/fongmi/android/tv/utils/ColorGenerator.java"
        # Compile a real consumer with every declared color and a typed NewPipe call,
        # never execute a network, view, APK, or imported library.
        probe = work / "ApiCheck.java"
        probe.write_text("""
            import org.schabi.newpipe.extractor.downloader.Request;
            import com.fongmi.android.tv.BuildConfig;
            class ApiCheck {
                String request(Request input) { return input.url() + BuildConfig.FLAVOR; }
            }
        """)
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                        "-cp", os.pathsep.join(map(str, libs)), "-d", work, app, config, probe], check=True)
    if aar is not None:
        verified = gate["bridge"](aar, temp, set())
        require(verified.is_file(), "Missing generated bridge classpath")
    print("TV_PROJECT_TEST leanback debug/release, real ColorGenerator, NewPipe API,",
          len(imports), "imports, 7 refusals; bridge positive", "PASS" if aar else "NOT_RUN")


if __name__ == "__main__":
    with TemporaryDirectory() as scratch:
        test(Path(sys.argv[1]).resolve(strict=True), Path(scratch),
             Path(sys.argv[2]) if len(sys.argv) == 3 else None)
