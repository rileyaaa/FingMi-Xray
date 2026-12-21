"""Compile the actual open App source set and report unresolved symbols, without
substituting stub R files, fake app classes or private-release inputs.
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
import tomllib
from urllib.request import HTTPRedirectHandler, build_opener, urlopen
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
STANDARD = {"common", "datasource", "decoder", "exoplayer", "extractor", "ui", "effect", "exoplayer-hls", "transformer", "muxer"}
EXTRA = {"container", "session", "database", "datasource-okhttp",
         "exoplayer-dash", "exoplayer-rtsp", "exoplayer-smoothstreaming"}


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


RTMP_JAVA_ARCHIVE = "rtmp-client-3.2.0.m2-f0f713a.aar"
RTMP_JAVA_SHA = "0caf170d6a04e2cc7849f4ce679e8035350a9854d300f982fb6fe2a7b695b946"
RTMP_SOURCE = (b"mcxinyu/LibRtmp-Client-for-Android@f0f713a1c88f72f62f177d035c38cc88a27be8c5\n"
               b"4c87640f6e9ea92080f0457ced1edbf1ac482b54991fc0fb85b129750547c497\n")


def rtmp_compiler_api(extras, out, classes, package=None):
    """Use only the exact Java API emitted by the existing prepare step."""
    if package is None:
        require(extras is not None and extras.is_dir(), "A verified RTMP package is required (--rtmp-package)")
        package = extras.resolve(strict=True).parent / "test-inputs" / "rtmp" / RTMP_JAVA_ARCHIVE
    require(package.name == RTMP_JAVA_ARCHIVE, "Unexpected RTMP package name")
    require(package.is_file() and package.resolve(strict=True) == package
            and 0 < package.stat().st_size <= 4 * 1024 * 1024, "Missing same-job RTMP package")
    with ZipFile(package) as a:
        members = a.namelist()
        require(members.count("classes.jar") == members.count("META-INF/rtmp/SOURCE") == 1 and
                a.getinfo("classes.jar").file_size == 3004 and
                a.getinfo("META-INF/rtmp/SOURCE").file_size == len(RTMP_SOURCE), "Invalid RTMP compiler input")
        require(a.read("META-INF/rtmp/SOURCE") == RTMP_SOURCE, "Different RTMP source")
        data = checked(a.read("classes.jar"), RTMP_JAVA_SHA, "RTMP compiler Java API")
    return add_classes(data, out / "tv-rtmp-api.jar", classes)


def google_inputs(base, extras, out, classes, sdk):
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
            data = checked(data, pin, name)
            if key in EXTRA:
                # Keep the original resources/manifests as well as the diagnostic bytecode.
                (out / (key + ".aar")).write_bytes(data)
            if key == "ui":
                captions = runpy.run_path(str(HERE / "tv-captions.py"))
                data = captions["build"](base, extras, out, sdk, data)
            libs.append(add_aar(data, out / (key + ".jar"), classes))
    require(seen == STANDARD | EXTRA and len(libs) == len(seen) + 1, "Incomplete compiler inputs")
    for file, pin in VENDORED.items():
        body = checked((REPO / "app/libs" / file).read_bytes(), pin, file)
        libs.append(add_aar(body, out / (file + ".jar"), classes))
    print("OPEN_TV_APP_PATH locked Google Media3:", len(seen), "vendored:", len(VENDORED), flush=True)
    return libs


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Redirected compiler input")


def dlna_pins(lock):
    # This is the App's DLNA *compiler* closure, not a second runtime graph.
    # Native Android classes come from the checked API 37 SDK, not android-4.x.
    versions = tomllib.loads((REPO / "gradle/libs.versions.toml").read_text())["versions"]
    coordinates = [
        ("org.jupnp", name, versions["jupnp"])
        for name in ("org.jupnp", "org.jupnp.android", "org.jupnp.support")
    ] + [
        ("org.slf4j", "slf4j-api", "2.0.18"),  # org.jupnp:jupnp:3.0.6 parent POM
        ("com.google.code.gson", "gson", versions["gson"]),
        ("com.squareup.okhttp3", "okhttp-jvm", versions["okhttp"]),
        ("com.squareup.okhttp3", "okhttp-dnsoverhttps", versions["okhttp"]),
        ("com.squareup.okhttp3", "logging-interceptor", versions["okhttp"]),
        ("com.squareup.okio", "okio-jvm", "3.18.1"),  # okhttp-jvm 5.5.1 POM
        ("org.jetbrains.kotlin", "kotlin-stdlib", "2.1.21"),
    ]
    pins = []
    for line, (group, artifact, version) in zip(lock.splitlines(), coordinates, strict=True):
        pin, name, url = line.split()
        root = "https://repo.maven.apache.org/maven2/" + group.replace(".", "/")
        require(re.fullmatch("[0-9a-f]{64}", pin) and re.fullmatch(r"\d+\.\d+\.\d+", version)
                and name == f"{artifact}-{version}.jar"
                and url == f"{root}/{artifact}/{version}/{name}", "Unexpected DLNA classpath pin")
        pins.append((pin, name, url))
    return pins


def app_inputs(source, out, classes):
    lock = (HERE / "app-dlna.lock").read_bytes()
    pins = dlna_pins(lock.decode("ascii"))
    if source is None:
        require(os.environ.get("FINGMI_CENTRAL_LIMIT") != "1", "Maven Central backoff active")
        fetch = build_opener(NoRedirect()).open
    libs = []
    for pin, name, url in pins:
        if source is None:
            # One request. Any 429, Retry-After or redirect stops this run.
            with fetch(url, timeout=90) as response:
                require(response.geturl() == url and response.status == 200 and
                        response.headers.get("Retry-After") is None, "Unexpected Maven response: " + name)
                data = response.read(4 * 1024 * 1024)
        else:
            jar = source / name
            require(not jar.is_symlink() and jar.is_file(), "Missing offline compiler input: " + name)
            data = jar.read_bytes()
        libs.append(add_classes(checked(data, pin, name), out / name, classes))
    require("org.jupnp.support.model.TransportState" in classes, "Missing DLNA transport enum")
    print("OPEN_TV_APP_DLNA_PATH", len(libs), "locked jars", digest(lock), flush=True)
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
    return units


def diagnostic(units, libs, out, classes, *, event_flags):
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
    # Annotation processing can terminate before type attribution if other sources
    # still fail. Run the pinned indexer separately, then diagnose all real units.
    require(event_flags[0] == "-proc:full", "Unexpected indexer invocation")
    proc = cmd[:cmd.index("-proc:none")] + ["-proc:only", *event_flags[1:]] + cmd[cmd.index("-proc:none") + 1:]
    with (out / "processor.txt").open("xb") as log:
        generated = subprocess.run(proc, cwd=out, stderr=subprocess.STDOUT, stdout=log)
    index = out / "eventbus-sources/com/fongmi/android/tv/event/EventIndex.java"
    indexed = index.is_file() and index.stat().st_size > 0
    if indexed:
        cmd.append(index)
    print("OPEN_TV_EVENT_INDEX generated", indexed, "processorReturn", generated.returncode, flush=True)
    report = out / "compiler.txt"
    with report.open("xb") as log:
        result = subprocess.run(cmd, cwd=out, stderr=subprocess.STDOUT, stdout=log)
    entries = report.read_text(errors="replace").splitlines()
    started = [x.strip() for x in entries if re.fullmatch(r"\[checking [\w.$]+\]", x.strip())]
    print("OPEN_TV_JAVAC_ATTRIBUTION_STARTED", len(started), started[-1:] or "unknown",
          "jdk-internal" if result.returncode == 4 else "normal", flush=True)
    records = [line for line in entries if "compiler.err." in line]
    print("OPEN_TV_APP_JAVAC_RETURN", result.returncode, "units", len(units) + int(indexed), "diagnostics", len(records),
          "reportSHA256", digest(report.read_bytes()), flush=True)
    # Emit symbol locations only; never source lines, literals or error arguments.
    kinds, namespaces, missing = Counter(), Counter(), {}
    unresolved_sites, first_location = Counter(), {}
    for line in records:
        code = re.search(r"compiler\.err\.([\w.]+)", line)
        if code:
            kinds[code.group(1)] += 1
        package = re.search(r"compiler\.err\.doesnt\.exist: ([\w.$]+)", line)
        if package:
            namespaces[package.group(1)] += 1
        where = re.match(r"(\w+\.java:\d+:\d+):", line)
        if where and code and len(records) <= 250:
            print("OPEN_TV_SITE", where.group(1), code.group(1))
        # Match the requested symbol only, not compiler.misc.location's owner.
        ref = re.search(r"kindname\.(method|variable|var|class|interface|constructor), ([\w$]+)(?=,|$)",
                        line.partition("(compiler.misc.location:")[0])
        if where and ref and "androidx.media3." in line:
            missing.setdefault(ref.group(2), where.group(1))
        if where and ref:
            key = ref.group(1), ref.group(2)
            unresolved_sites[key] += 1
            first_location.setdefault(key, where.group(1))
    print("OPEN_TV_JAVAC_GROUPS", kinds.most_common(20), flush=True)
    print("OPEN_TV_MISSING_PACKAGES", namespaces.most_common(40), flush=True)
    for symbol, where in sorted(missing.items())[:120]:
        print("OPEN_TV_MEDIA_SYMBOL", symbol, where)
    for (kind, name), count in unresolved_sites.most_common(120):
        print("OPEN_TV_APP_SYMBOL", kind, name, count, first_location[(kind, name)])
    if result.returncode != 0:
        raise SystemExit("BLOCKED_TV_APP: Java type check failed; no APK or signing")
    require(indexed and generated.returncode == 0, "EventBus index generation failed")
    print("OPEN_TV_JAVA_ONLY no resource link, packaging, device or signing claim")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("producer", type=Path, help="This job's verified external open producer output")
    how = args.add_mutually_exclusive_group(required=True)
    how.add_argument("--fetch", action="store_true")
    how.add_argument("--extras", type=Path, help="Offline app-media.lock, app-dlna.lock, app-binding.lock, app-androidx.lock, app-project.lock, EventBus processor and ui-sources.jar inputs; FINGMI_AAR must point to exact same-job bridge")
    args.add_argument("--rtmp-package", type=Path, help="Optional exact prepared RTMP AAR for standalone type-checking")
    opt = args.parse_args()
    root = opt.producer.resolve(strict=True)
    require(not root.is_relative_to(REPO), "Producer must be external")
    sdk = Path(os.environ["ANDROID_HOME"]).resolve() / "platforms/android-37.0/android.jar"
    checked(sdk.read_bytes(), FF["SDK"], "Android SDK")
    out = root / "app-check"
    out.mkdir(mode=0o700)
    classes = set()
    libs = google_inputs(root / "audio/inputs/google", opt.extras, out, classes, sdk)
    libs.extend(app_inputs(opt.extras, out, classes))
    libs.extend(open_inputs(root, out, classes))
    libs.append(rtmp_compiler_api(opt.extras, out, classes, opt.rtmp_package))
    libs.append(sdk)
    # Official generator outputs are only for this separate attribution gate.
    bindings = runpy.run_path(str(HERE / "tv-bindings.py"))
    generated, runtime = bindings["generate"](root / "audio/inputs/google/ui.aar", opt.extras, out, classes)
    libs.extend(runtime)
    # Resolve Android/Room/Glide as one App graph. SDK tools' Guava must not shadow it.
    libs = runpy.run_path(str(HERE / "tv-androidx.py"))["resolve"](libs, opt.extras, out, classes)
    project = runpy.run_path(str(HERE / "tv-project.py"))
    config, views = project["resolve"](opt.extras, out, classes)
    generated.append(config)
    libs.extend(views)
    libs.append(project["bridge"](Path(os.environ["FINGMI_AAR"]), out, classes))
    flags = runpy.run_path(str(HERE / "tv-event-index.py"))["processor_args"](opt.extras, out, libs)
    handoff = runpy.run_path(str(HERE / "tv-overlay.py"))
    before = handoff["receipt"](root, Path(os.environ["FINGMI_AAR"]))
    diagnostic(app_units(root / "tv-sources") + generated, libs, out, classes, event_flags=flags)
    handoff["seal"](root, Path(os.environ["FINGMI_AAR"]), before)


if __name__ == "__main__":
    main()
