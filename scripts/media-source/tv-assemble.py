"""Strictly offline Leanback debug proof using same-job open media, never private release inputs.

Run after successful tv-compile.py. --modules is the flat set from app-media-modules.lock.
--m2 contains an offline AGP + Android App Maven tree and SHA256SUMS (sha256sum format,
paths relative to --m2). Its digest must come from a separately reviewed inventory,
not from the package being checked. There is no online fallback or signing mode.
"""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
O = runpy.run_path(str(HERE / "tv-overlay.py"))
ROOT, TV, ABIS = O["ROOT"], O["TV"], O["ABIS"]
require, read, sha = O["require"], O["read"], O["sha"]
MODS = "228485eb6a781ac20d037656f3d11062ebcff44a69ceae317de39f29b542360e"
BOOT = "955f995f292bc7f198e3c61685e62da8bd0d9581cee2b913e058c02a8043a10d"
GRADLE = "acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a"
AGP = "com/android/tools/build/gradle/9.5.3/gradle-9.5.3"
GIF = "pl/droidsonroids/gif/android-gif-drawable/1.2.32/android-gif-drawable-1.2.32.aar"
SETTINGS = """pluginManagement {
    repositories { maven { url = uri("verified") } }
    resolutionStrategy.eachPlugin {
        if (requested.id.id in ['com.android.application', 'com.android.library']) {
            useModule('com.android.tools.build:gradle:9.5.3')
        }
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        maven {
            url = uri("media")
            metadataSources { gradleMetadata() }
            content { includeGroup("androidx.media3") }
        }
        maven {
            url = uri("verified")
            content { excludeGroup("androidx.media3") }
        }
    }
}
rootProject.name = "FingMi593OpenCheck"
include ':app', ':catvod', ':tv-extension'
"""
PLUGINS = """plugins {
    alias libs.plugins.android.application apply false
    alias libs.plugins.android.library apply false
}
"""


def modules(directory, google, dest):
    # Preserve real variant dependencies and exclusions. Never install the
    # upstream UI under a Maven coordinate alongside the derived local AAR.
    expected = {"media3-" + key for key in TV["STANDARD"] | TV["EXTRA"]}
    require(set(google) == TV["STANDARD"] | TV["EXTRA"], "Missing stock Media3 AAR")
    seen, extra = set(), set()
    for row in read(HERE / "app-media-modules.lock", MODS).decode().splitlines():
        pin, name, url = row.split()
        base = name + "-1.11.1"
        path = f"androidx/media3/{name}/1.11.1/"
        require(name in expected - seen and url == "https://dl.google.com/dl/android/maven2/" +
                path + base + ".module", "Unexpected Media3 module")
        seen.add(name)
        body = read(directory / (base + ".module"), pin)
        model = json.loads(body)
        component = model["component"]
        require((component["group"], component["module"], component["version"]) ==
                ("androidx.media3", name, "1.11.1"), "Wrong Media3 coordinates")
        data = google[name.removeprefix("media3-")]
        uses = []
        for variant in model["variants"]:
            attr = variant["attributes"]
            if attr["org.gradle.category"] != "library":
                continue
            uses.append(attr["org.gradle.usage"])
            item, = variant["files"]
            require(item["name"] == item["url"] == base + ".aar" and
                    item["size"] == len(data) and item["sha256"] == sha(data), "AAR disagrees with module")
            for dep in variant.get("dependencies", []):
                version = dep["version"]["requires"]
                if dep["group"] == "androidx.media3":
                    require(dep["module"] in expected - {"media3-ui"} and version == "1.11.1",
                            "Unresolved or stock UI edge")
                elif name == "media3-ui":
                    require(not dep.get("excludes"), "UI dependency shape changed")
                    extra.add(dep["group"] + ":" + dep["module"] + ":" + version)
        require(sorted(uses) == ["java-api", "java-runtime"], "Missing runtime variant")
        if name != "media3-ui":
            target = dest / path
            target.mkdir(parents=True)
            (target / (base + ".aar")).write_bytes(data)
            (target / (base + ".module")).write_bytes(body)
    require(seen == expected, "Incomplete Media3 graph")
    return sorted({"androidx.media3:" + name + ":1.11.1" for name in seen - {"media3-ui"}} | extra)


def dsl(names, deps):
    require(set(names) == set(O["OUTPUTS"]) | {"bridge.aar"} and len(names) == 5, "Wrong open classpath")
    # The checked-in APK pipeline requires official sidecars and receipts.
    # Build an isolated debug-only variant; no private-gate flags or code edits.
    app = read(ROOT / "app/build.gradle", O["PROJECT"]["DSL"]).decode()
    body = "plugins {\n    alias libs.plugins.android.application\n}\n\n"
    body += app[app.index("android {"):app.index("    signingConfigs {")]
    body += """    buildTypes { debug { signingConfig = null } }
    packaging { jniLibs { keepDebugSymbols.add('**/*.so') } }

"""
    body += app[app.index("    configurations.configureEach {"):app.index("androidComponents.onVariants")]
    body += """androidComponents.beforeVariants(androidComponents.selector().all()) { v ->
    v.enable = (v.name == 'leanbackDebug')
}

dependencies {
    implementation files('libs/hook-release.aar', 'libs/tvbus-release.aar')
"""
    body += "".join(f"    leanbackImplementation files('open/{name}')\n" for name in sorted(names))
    body += "".join(f"    leanbackImplementation '{item}'\n" for item in deps)
    body += app[app.index("    implementation project(':catvod')"):app.index("if (file('test.gradle')")]
    return body + """tasks.register('openRuntime') {
    doLast {
        def coordinates = configurations.getByName('leanbackDebugRuntimeClasspath')
            .incoming.resolutionResult.allComponents*.id.findAll {
                it instanceof org.gradle.api.artifacts.component.ModuleComponentIdentifier
            }.collect { it.group.replace('.', '/') + '/' + it.module + '/' + it.version }.sort()
        file('runtime.txt').text = coordinates.join('\\n') + '\\n'
    }
}
"""


def approved():
    known = {}
    for line in read(HERE.parent / "fingmi593-public-bootstrap.sha256", BOOT).decode().splitlines():
        digest, path = line.split()
        if path.startswith("m2/"):
            known[path[3:]] = digest
    for lock in ("app-project.lock", "app-androidx.lock", "app-dlna.lock"):
        for row in (HERE / lock).read_text().splitlines():
            cols = row.split()
            path = cols[-1].split("/maven2/")[-1].removeprefix("https://jitpack.io/")
            require(known.setdefault(path, cols[0]) == cols[0], "Contradictory lock")
            if lock == "app-project.lock":
                known[path.rsplit(".", 1)[0] + ".pom"] = cols[1]
    return known


def offline_repo(m2, pin, dest):
    entries, known = {}, approved()
    for row in read(m2 / "SHA256SUMS", pin).decode().splitlines():
        digest, path = row.split()
        require(re.fullmatch("[a-f0-9]{64}", digest) and
                re.fullmatch(r"[\w.+/-]+\.(?:jar|pom|module|aar)", path) and
                not set(path.split("/")) & {"", ".", ".."} and not path.startswith("androidx/media3/") and
                path not in entries and known.get(path, digest) == digest, "Unexpected Maven input: " + path)
        entries[path] = digest
    mandatory = {AGP + ".jar", AGP + ".module", AGP + ".pom", GIF}
    mandatory.update(url.removeprefix("https://jitpack.io/") for _, _, url, alias in O["PROJECT"]["pins"]()
                     if alias != "@agp")
    mandatory.update(path.rsplit(".", 1)[0] + ".pom" for path in tuple(mandatory) if path.startswith("com/github/"))
    require(mandatory <= entries.keys(), "Incomplete offline Maven input")
    for path, digest in entries.items():
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(read(m2 / path, digest))
    return entries


def native_extras(entries, dest, selected):
    # Only allow JNI files from the actual runtime selection. The dependency
    # list is emitted by the same offline Gradle invocation, not a user glob.
    allowed = {}
    for path in entries:
        if not path.endswith(".aar") or path.rsplit("/", 1)[0] not in selected:
            continue
        with ZipFile(dest / path) as z:
            for name in z.namelist():
                if name.startswith("jni/") and name.endswith(".so"):
                    _, abi, file = name.split("/")
                    if abi in ABIS:
                        data = z.read(name)
                        O["architecture"](data, abi)
                        require((abi, file) not in allowed, "Conflicting native inputs")
                        allowed[abi, file] = sha(data)
    require(all((abi, "libpl_droidsonroids_gif.so") in allowed for abi in ABIS), "Missing GIF renderer")
    return allowed


def dex_types(data):
    # Read definitions, not string references. Unknown/new container format fails closed.
    def u4(offset):
        require(0 <= offset <= len(data) - 4, "Truncated DEX")
        return int.from_bytes(data[offset:offset + 4], "little")
    require(data[:8] in (b"dex\n035\0", b"dex\n037\0", b"dex\n038\0", b"dex\n039\0", b"dex\n040\0")
            and u4(32) == len(data) and u4(36) == 112, "Unexpected DEX header")
    for i in range(u4(96)):
        t = u4(u4(100) + 32 * i)
        require(t < u4(64), "Bad DEX type")
        string = u4(u4(68) + 4 * t)
        require(string < u4(56), "Bad DEX string")
        p = u4(u4(60) + 4 * string)
        for _ in range(5):
            p += 1
            if data[p - 1] < 128:
                break
        yield data[p:data.index(b"\0", p)]


def expected_types():
    app = "com/fongmi/android/tv/"
    return {("L" + name + ";").encode() for name in (
        app + "App", app + "BuildConfig", app + "db/AppDatabase_Impl", app + "event/EventIndex",
        app + "ui/activity/HomeActivity", "com/fingmi593/bridge/Bridge", "com/fingmi593/tv/MpvOpenSession",
        "androidx/media3/datasource/DiscVolume", "androidx/media3/container/NalUnitUtil",
        "androidx/media3/decoder/ffmpeg/FfmpegAudioRenderer", "androidx/media3/ui/TvCaptionMetrics")}


def split(files, pins):
    native = {path for path in files if path.startswith("lib/") or path.endswith(".so")}
    abi, = {path.split("/")[1] for path in native}
    require(abi in ABIS, "Wrong output ABI")
    wanted = {f"lib/{a}/{lib}": digest for (a, lib), digest in pins.items() if a == abi}
    require(native == wanted.keys() and all(sha(files[k]) == pin for k, pin in wanted.items()),
            "Missing, modified or foreign APK library")
    return abi


def unsigned(blob):
    with ZipFile(BytesIO(blob)) as z:
        require(z.start_dir >= 16 and blob[z.start_dir - 16:z.start_dir] != b"APK Sig Block 42",
                "Unexpected APK signing block")
        require(not any(re.fullmatch(r"META-INF/[^/]+\.(RSA|DSA|EC|SF)", name.upper()) for name in z.namelist()),
                "Unexpected jar signature")


def apks(target, sdk_gate, pins):
    out = target / "app/build/outputs/apk"
    paths = list(out.rglob("*.apk"))
    require(len(paths) == 2, "Expected one unsigned APK per ABI")
    result = {}
    for path in paths:
        data = read(path)
        unsigned(data)
        files = O["archive"](data)
        abi = split(files, pins)
        require(abi not in result and {"AndroidManifest.xml", "classes.dex", "resources.arsc"} <= files.keys(),
                "Bad APK inventory")
        classes = set()
        for name, blob in files.items():
            if name.endswith(".dex"):
                require(re.fullmatch(r"classes(?:[2-9]|[1-9][0-9]+)?\.dex", name), "Unexpected dex file")
                for item in dex_types(blob):
                    require(item not in classes, "Duplicate DEX type")
                    classes.add(item)
        require(expected_types() <= classes and any(x.startswith(b"Lcom/fongmi/android/tv/databinding/")
                                                    for x in classes), "Missing generated or open media class")
        sdk_gate.read_manifest(path, "com.fongmi.android.tv", abi, 593, "5.9.3", True)
        meta = sdk_gate.call("TV version", sdk_gate.tools / "aapt2", "dump", "badging", path)
        require(re.findall(r"^targetSdkVersion:'(\d+)'$", meta, re.M) == ["37"] and
                "com.fongmi.android.tv.ui.activity.HomeActivity" in meta, "Unexpected launcher or target SDK")
        sdk_gate.verify_alignment(path)
        result[abi] = sha(data)
    require(result.keys() == ABIS.keys(), "Incomplete ABI pair")
    return result


def gradle(work, src, java, sdk, project, tasks):
    # Never load the user's home, init scripts, project wrapper, or signing variables.
    home = work / "home"
    home.mkdir()
    with ZipFile(BytesIO(read(src, GRADLE))) as z:
        z.extractall(work / "tool")
    executable = work / "tool/gradle-9.7.1/bin/gradle"
    env = dict(HOME=str(home), JAVA_HOME=str(java), ANDROID_HOME=str(sdk),
               GRADLE_USER_HOME=str(home / "gradle"), ANDROID_USER_HOME=str(home / "android"),
               PATH=str(java / "bin") + ":/usr/bin:/bin", LANG="C.UTF-8")
    subprocess.run(["/bin/bash", executable, "--offline", "--no-daemon", "--no-configuration-cache",
                    "--no-build-cache", "--max-workers=2", "--console=plain",
                    "-Duser.home=" + str(home), "-Pandroid.builder.sdkDownload=false",
                    "-Porg.gradle.java.installations.auto-download=false", *tasks],
                   cwd=project, env=env, check=True)


def check_hash(value):
    require(re.fullmatch("[0-9a-f]{64}", value), "Expected sha256")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("producer", type=Path)
    for name in ("input-sha256", "m2-sha256", "m2", "modules", "gradle"):
        parser.add_argument("--" + name, type=check_hash if name.endswith("sha256") else Path, required=True)
    args = parser.parse_args()
    sdk = Path(os.environ["ANDROID_HOME"]).resolve(strict=True)
    java = Path(os.environ["JAVA_HOME"]).resolve(strict=True)
    require((java / "bin/javac").is_file() and "JetBrains" in read(java / "release").decode() and
            re.search(r'^JAVA_VERSION="21[."]', read(java / "release").decode(), re.M),
            "Need the project JetBrains JDK 21")
    read(sdk / "platforms/android-37.0/android.jar", O["FF"]["SDK"])
    verifier = runpy.run_path(str(HERE.parent / "fingmi593-verify-mpv-pair.py"))
    sdk_gate = verifier["Sdk"](sdk / "build-tools/37.0.0", java / "bin/java")
    with TemporaryDirectory(prefix="open593-") as directory:
        work = Path(directory).resolve()
        require(not work.is_relative_to(ROOT), "Keep output outside checkout")
        project = work / "proof"
        names, pins, stock = O["materialize"](args.producer.absolute(), Path(os.environ["FINGMI_AAR"]).absolute(),
                                               project, sdk / "ndk/30.0.16248370", args.input_sha256)
        deps = modules(args.modules.absolute(), stock, project / "media")
        entries = offline_repo(args.m2.absolute(), args.m2_sha256, project / "verified")
        (project / "settings.gradle").write_text(SETTINGS)
        (project / "build.gradle").write_text(PLUGINS)
        (project / "app/build.gradle").write_text(dsl(names, deps))
        gradle(work, args.gradle.absolute(), java, sdk, project, [":app:openRuntime", ":app:assembleLeanbackDebug"])
        selected = set((project / "app/runtime.txt").read_text().splitlines())
        expect = {"androidx/media3/media3-" + key + "/1.11.1" for key in stock if key != "ui"}
        require({x for x in selected if x.startswith("androidx/media3/")} == expect, "Runtime drift")
        extra = native_extras(entries, project / "verified", selected)
        require(not pins.keys() & extra.keys(), "Native collision")
        pair = apks(project, sdk_gate, pins | extra)
        print("OPEN_UNSIGNED_TV_DEBUG", json.dumps(pair, sort_keys=True),
              "temporary outputs only; not official media, signing, device or playback")


if __name__ == "__main__":
    main()
