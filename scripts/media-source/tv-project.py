"""Leanback-only inputs to the Java type check. No APK or runtime substitutes.

app-project.lock columns: SHA256 of artifact and adjacent POM, SPDX license,
catalog alias (@agp = generator only), JitPack build.log commit and artifact URL.
For each JitPack row, source and LICENSE are at github.com/<owner>/<artifact> at
that exact commit. AndroidAutoSize 1.2.1 builds the v1.2.1 tag. No third-party
build scripts, annotation processors or bytecode from those four inputs run here.
"""
import os
from pathlib import Path
import re
import runpy
import subprocess
import tomllib
from urllib.request import build_opener

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GATE = runpy.run_path(str(HERE / "tv-compile.py"))
require, checked = GATE["require"], GATE["checked"]
LOCK = "836592e8fe5c13b08c835f98969bf352d2aac1570bd968beae01b40e78e5b668"
DSL = "9c90d858305774f628718ff18a73575eb90b42d2d9ee87c04635eece6f35a989"
BRIDGE = "5fb718ac5965513d7c275f4d1cb8be03f7ad2483fda8b6ad46d9ac1d88d116f6"
SNAPSHOT = "050538f5d14c10d71210ffa91db48fd8d53d94f66da0da18037c11879d6859b9"
VIEWS = {
    "androidautosize": "me.jessyan.autosize.AutoSizeCompat",
    "materialdesigncolors": "com.github.bassaer.library.MDColor",
    "textdrawable": "jahirfiquitiva.libs.textdrawable.TextDrawable.Builder",
    "newpipeextractor": "org.schabi.newpipe.extractor.services.youtube.extractors.YoutubePlaylistExtractor",
}
# Already staged and checked by tv-bindings.py. Never add these to the App.
REUSED = {
    "kotlin-stdlib-2.2.10.jar": "9c67cc79efd6b9215b49d2a4308f5f3433537376c7c88e89bdd6729bd096e61a",
    "guava-33.4.0-jre.jar": "b918c98a7e44dbe94ebd9fe3e40cddaadb5a93e6a78eb6008b42df237241e538",
}


def local(path, pin):
    require(path.is_file() and not path.is_symlink(), "Missing project input: " + path.name)
    return checked(path.read_bytes(), pin, path.name)


def pins():
    catalog = tomllib.loads((REPO / "gradle/libs.versions.toml").read_text())
    require(catalog["versions"]["agp"] == "9.5.3", "Review changed AGP generator")
    lock = local(HERE / "app-project.lock", LOCK)
    records = []
    for line in lock.decode("ascii").splitlines():
        pin, pom, license_id, alias, rev, url = line.split()
        name = url.rsplit("/", 1)[1]
        if alias != "@agp":
            dep = catalog["libraries"][alias]
            version = catalog["versions"][dep["version"]["ref"]]
            group, artifact = dep["group"].replace(".", "/"), dep["name"]
            ext = "jar" if alias == "newpipeextractor" else "aar"
            require(re.fullmatch("[0-9a-f]{40}", rev) and
                    url == f"https://jitpack.io/{group}/{artifact}/{version}/{artifact}-{version}.{ext}",
                    "Review changed catalog dependency: " + alias)
        records.append((pin, name, url, alias))
    return records


def config(toolpath, output, build_type):
    # This projection is intentionally invalidated on a DSL change, even if
    # it still parses; don't guess through variants, overrides or local scripts.
    require(build_type in ("debug", "release"), "Unknown build type")
    project = local(REPO / "app/build.gradle", DSL).decode()
    require(not (REPO / "app/test.gradle").exists(), "Unexpected app DSL overlay")
    def value(pattern):
        match, = re.findall(pattern, project, re.M)
        return match
    namespace = value(r"^\s*namespace = '([\w.]+)'$")
    app_id = value(r'^\s*applicationId "([\w.]+)"$')
    code = value(r"^\s*versionCode (\d+)$")
    version = value(r'^\s*versionName "([\d.]+)"$')
    flavor, dimension = value(r'^\s*(leanback) \{\s+dimension "(\w+)"')
    cp = os.pathsep.join(map(str, toolpath))
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-cp", cp, "-d", output, HERE / "TvBuildConfig.java"], cwd=output, check=True)
    source = output / "src"
    subprocess.run(["java", "-cp", str(output) + os.pathsep + cp, "TvBuildConfig", source, namespace,
                    app_id, code, version, build_type, flavor, dimension], cwd=output, check=True)
    result = source / namespace.replace(".", "/") / "BuildConfig.java"
    require(result.is_file() and [result] == list(source.rglob("*.java")), "Unexpected AGP output")
    print("OPEN_TV_BUILD_CONFIG AGP 9.5.3", flavor, build_type, code, version, GATE["digest"](result.read_bytes()),
          flush=True)
    return result


def resolve(source, work, classes, build_type="debug"):
    require(not work.resolve().is_relative_to(REPO), "Use external project diagnostics")
    if source is None:
        require(os.environ.get("FINGMI_CENTRAL_LIMIT") != "1", "Maven Central backoff active")
        fetch = build_opener(GATE["NoRedirect"]()).open
    output = work / "tv-project"
    output.mkdir(mode=0o700)
    tools, libs, seen = [], [], set(classes)
    for pin, name, url, alias in pins():
        if source is None:
            with fetch(url, timeout=90) as response:
                require(response.status == 200 and response.geturl() == url and
                        response.headers.get("Retry-After") is None, "Unexpected response: " + name)
                data = checked(response.read(24 * 1024 * 1024), pin, name)
        else:
            data = local(source / name, pin)
        if alias == "@agp":
            target = output / name
            target.write_bytes(data)
            tools.append(target)
        else:
            read = GATE["add_aar"] if name.endswith(".aar") else GATE["add_classes"]
            libs.append(read(data, output / (name + ".classes.jar"), seen))
    for name, pin in REUSED.items():
        target = work / "tv-bindings" / name
        local(target, pin)
        tools.append(target)
    require(set(VIEWS.values()) <= seen - classes, "Incomplete project classpath")
    result = config(tools, output, build_type)
    print("OPEN_TV_PROJECT_PATH", len(libs), "inputs", len(seen - classes), "classes", LOCK, flush=True)
    classes.update(seen)
    return result, libs


def bridge(aar, work, classes):
    """Consume only the exact FINGMI_STAGE_BRIDGE=1 handoff of check-tv.sh --runner."""
    require(not work.resolve().is_relative_to(REPO), "Use external bridge diagnostics")
    source = REPO / "native-bridge"
    lock = local(REPO / "scripts/xray-android-repro/native-source.sha256", SNAPSHOT)
    for row in lock.decode("ascii").splitlines():
        pin, path = row.split()
        local(source / path, pin)
    data = local(aar, BRIDGE)
    seen = set(classes)
    result = GATE["add_aar"](data, work / "tv-bridge.jar", seen)
    require("com.fingmi593.bridge.Bridge" in seen - classes, "Missing current Bridge")
    print("OPEN_TV_PROJECT_BRIDGE", BRIDGE, "classes", len(seen - classes), flush=True)
    classes.update(seen)
    return result
