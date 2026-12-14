"""Compile the actual open App source set and report unresolved symbols, without
substituting stub R files, fake app classes, a processor or private-release inputs.
A compiler failure remains a failure. This diagnostic is not Gradle assemble."""
import argparse
from collections import Counter
import hashlib
import io
import os
from pathlib import Path
import re
import runpy
import subprocess
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FF = runpy.run_path(str(HERE / "build-ffmpeg.py"))
MPV = runpy.run_path(str(HERE / "build-mpv.py"))
require, checked = FF["require"], FF["checked"]
VENDORED = {
    "hook-release.aar": "50cb2376064781c79ec3708fe2c29d1c1efcec56cfb471b25172b433172cb9b7",
    "tvbus-release.aar": "b759805bf99d6b9fd0ed4882d12614fc4431fc613ef7e3dcb963d8a35d2160b4",
}
OPEN = "fingmi593-mpv-session-open.aar"
AUDIO = MPV["AUDIO"]
SUPPORT = "fingmi593-text.jar"
STANDARD = {"common", "datasource", "decoder", "exoplayer", "extractor", "ui", "effect"}
EXTRA = {"session", "database", "datasource-okhttp", "transformer", "muxer",
         "exoplayer-hls", "exoplayer-dash", "exoplayer-rtsp", "exoplayer-smoothstreaming"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def add_classes(data, target, classes):
    with ZipFile(io.BytesIO(data)) as src:
        names = [name for name in src.namelist() if name.endswith(".class") and not name.startswith("META-INF/")]
        require(names and len(set(names)) == len(names) and src.testzip() is None, "Invalid classes: " + target.name)
        for name in names:
            key = name[:-6].replace("/", ".").replace("$", ".")
            require(key not in classes, "Conflicting compiled definition: " + key)
            classes.add(key)
    with target.open("xb") as out:
        out.write(data)
    return target


def add_aar(body, target, classes):
    with ZipFile(io.BytesIO(body)) as container:
        require(container.namelist().count("classes.jar") == 1 and container.testzip() is None,
                "Damaged archive: " + target.name)
        data = container.read("classes.jar")
    return add_classes(data, target, classes)


def google_inputs(base, extras, out, classes):
    libs = []
    seen = set()
    for lock, required, source in ((HERE / "ffmpeg.lock", STANDARD, base),
                                   (HERE / "app-media.lock", EXTRA, extras)):
        for line in lock.read_text().splitlines():
            pin, name, url = line.split()
            if not name.startswith("google/") and lock.name == "ffmpeg.lock":
                continue
            if name == "google/annotation.jar" and lock.name == "ffmpeg.lock":
                data = checked((source / "annotation.jar").read_bytes(), pin, name)
                libs.append(add_classes(data, out / "annotation.jar", classes))
                continue
            key = Path(name).stem
            require(key in required and key not in seen and name == f"google/{key}.aar" and
                    url == f"https://dl.google.com/dl/android/maven2/androidx/media3/media3-{key}/1.11.1/media3-{key}-1.11.1.aar",
                    "Unapproved Media3 coordinate: " + name)
            seen.add(key)
            if source is None:
                with urlopen(url, timeout=90) as response:
                    require(response.status == 200 and response.geturl() == url, "Unapproved Media3 response")
                    data = response.read(16 * 1024 * 1024)
            else:
                data = (source / Path(name).name).read_bytes()
            libs.append(add_aar(checked(data, pin, name), out / (key + ".jar"), classes))
    require(seen == STANDARD | EXTRA and len(libs) == len(seen) + 1, "Incomplete compiler inputs")
    for file, pin in VENDORED.items():
        body = checked((REPO / "app/libs" / file).read_bytes(), pin, file)
        libs.append(add_aar(body, out / (file + ".jar"), classes))
    print("OPEN_TV_APP_PATH locked Google Media3:", len(seen), "vendored:", len(VENDORED), flush=True)
    return libs


def open_inputs(root, out, classes):
    audio = (root / "audio" / AUDIO).read_bytes()
    session = (root / OPEN).read_bytes()
    support = (root / SUPPORT).read_bytes()
    with ZipFile(io.BytesIO(session)) as package:
        require(package.read("META-INF/FFMPEG-PAIR.sha256") == (digest(audio) + "  " + AUDIO + "\n").encode(),
                "Wrong native cohort")
    print("OPEN_TV_SAME_RUN audio/session/support", digest(audio), digest(session), digest(support), flush=True)
    return [add_aar(audio, out / "ffmpeg.jar", classes), add_aar(session, out / "mpv.jar", classes),
            add_classes(support, out / SUPPORT, classes)]


def app_units(main):
    units = []
    for base in (main, REPO / "app/src/leanback/java", REPO / "catvod/src/main/java",
                 REPO / "tv-extension/src/main/java"):
        group = sorted(base.rglob("*.java"))
        require(group and not any(p.is_symlink() for p in group), "No regular production source")
        print("OPEN_TV_JAVA_UNITS", base.relative_to(REPO) if base.is_relative_to(REPO) else "open-main",
              len(group), flush=True)
        units.extend(group)
    require(len(set(units)) == len(units), "Repeated source")
    # JDK 21 Attr can abort in the DLNA transport switch when the upstream
    # TransportState type is absent. Check that unit last; never omit it or
    # ignore the exit status. Report attribution, not just source file count.
    units.sort(key=lambda path: path.name == "DLNAAvTransportImpl.java")
    return units


def diagnostic(units, libs, out, classes):
    unresolved = Counter()
    for path in units:
        for entry in re.findall(r"^import (androidx\.media3\.[\w.]+);", path.read_text(), re.M):
            if entry not in classes:
                unresolved[entry[16:]] += 1
    print("OPEN_TV_MISSING_MEDIA_IMPORT", len(unresolved), sorted(unresolved), flush=True)
    cmd = ["java", "-Duser.language=en", "-Duser.country=US", "-Xmx3072m", "-m",
           "jdk.compiler/com.sun.tools.javac.Main", "-source", "21", "-target", "21",
           "-encoding", "UTF-8", "-verbose", "-XDdev", "-XDrawDiagnostics", "-Xmaxerrs", "100000", "-proc:none",
           "-cp", os.pathsep.join(map(str, libs)), "-d", out / "classes", *units]
    report = out / "compiler.txt"
    with report.open("xb") as log:
        result = subprocess.run(cmd, cwd=out, stderr=subprocess.STDOUT, stdout=log)
    entries = report.read_text(errors="replace").splitlines()
    started = [x.strip() for x in entries if re.fullmatch(r"\[checking [\w.$]+\]", x.strip())]
    print("OPEN_TV_JAVAC_ATTRIBUTION_STARTED", len(started), started[-1:] or "unknown",
          "jdk-internal" if result.returncode == 4 else "normal", flush=True)
    records = [line for line in entries if "compiler.err." in line]
    print("OPEN_TV_APP_JAVAC_RETURN", result.returncode, "units", len(units), "diagnostics", len(records),
          "reportSHA256", digest(report.read_bytes()), flush=True)
    # Emit symbol locations only; never source lines, literals or error arguments.
    kinds, namespaces, missing = Counter(), Counter(), {}
    for line in records:
        code = re.search(r"compiler\.err\.([\w.]+)", line)
        if code:
            kinds[code.group(1)] += 1
        package = re.search(r"compiler\.err\.doesnt\.exist: ([\w.$]+)", line)
        if package:
            namespaces[package.group(1)] += 1
        where = re.match(r"(\w+\.java:\d+:\d+):", line)
        ref = re.search(r"kindname\.(method|var|class|interface|constructor), ([\w$]+)", line)
        if where and ref and "androidx.media3." in line:
            missing.setdefault(ref.group(2), where.group(1))
    print("OPEN_TV_JAVAC_GROUPS", kinds.most_common(20), flush=True)
    print("OPEN_TV_MISSING_PACKAGES", namespaces.most_common(40), flush=True)
    for symbol, where in sorted(missing.items())[:120]:
        print("OPEN_TV_MEDIA_SYMBOL", symbol, where)
    if result.returncode != 0:
        raise SystemExit("BLOCKED_TV_APP: Java type check failed; no APK or signing")
    print("OPEN_TV_JAVA_ONLY no resource link, packaging, device or signing claim")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("producer", type=Path, help="This job's verified external open producer output")
    how = args.add_mutually_exclusive_group(required=True)
    how.add_argument("--fetch", action="store_true")
    how.add_argument("--extras", type=Path)
    opt = args.parse_args()
    root = opt.producer.resolve(strict=True)
    require(not root.is_relative_to(REPO), "Producer must be external")
    sdk = Path(os.environ["ANDROID_HOME"]).resolve() / "platforms/android-37.0/android.jar"
    checked(sdk.read_bytes(), FF["SDK"], "Android SDK")
    out = root / "app-check"
    out.mkdir(mode=0o700)
    classes = set()
    libs = google_inputs(root / "audio/inputs/google", opt.extras, out, classes)
    libs.extend(open_inputs(root, out, classes))
    libs.extend([sdk, MPV["compile_guava"](sdk)])
    diagnostic(app_units(root / "tv-sources"), libs, out, classes)


if __name__ == "__main__":
    main()
