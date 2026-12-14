"""Generate real compile-time TV R and ViewBinding Java with the pinned Android build tools.

This isolated diagnostic does not process manifests, link resources, or build an APK.
Generator JARs are never put on the app classpath. Only the three runtime AARs and
the sources written by Android's own generators are returned to the caller.
"""
import argparse
from io import BytesIO
import os
from pathlib import Path
import re
import runpy
import subprocess
import tomllib
from urllib.request import build_opener
from xml.etree import ElementTree
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GATE = runpy.run_path(str(HERE / "tv-compile.py"))
require, checked = GATE["require"], GATE["checked"]
LOCK = "d51c8a45ecb07268e1f08bba2ba7ff1373a85567bd8c355b8375d7bd1a51fd89"


def inputs(source, output):
    lock = checked((HERE / "app-binding.lock").read_bytes(), LOCK, "binding lock")
    versions = tomllib.loads((REPO / "gradle/libs.versions.toml").read_text())["versions"]
    expected = {f"{key}-{versions[key]}.aar": package for key, package in (
        ("appcompat", "androidx.appcompat"), ("material", "com.google.android.material"))}
    expected[f"viewbinding-{versions['agp']}.aar"] = "androidx.viewbinding"
    if source is None:
        require(os.environ.get("FINGMI_CENTRAL_LIMIT") != "1", "Maven Central backoff active")
        fetch = build_opener(GATE["NoRedirect"]()).open
    compiler, android = [], {}
    for line in lock.decode("ascii").splitlines():
        pin, name, url = line.split()
        if source is None:
            with fetch(url, timeout=90) as response:
                require(response.status == 200 and response.geturl() == url and
                        response.headers.get("Retry-After") is None, "Unexpected binding input: " + name)
                data = response.read(8 * 1024 * 1024)
        else:
            target = source / name
            require(target.is_file() and not target.is_symlink(), "Missing generator input: " + name)
            data = target.read_bytes()
        checked(data, pin, name)
        if name.endswith(".jar"):
            jar = output / name
            jar.write_bytes(data)
            compiler.append(jar)
        else:
            android[expected[name]] = data
    require(len(compiler) == 13 and len(android) == 3, "Incomplete binding classpaths")
    return os.pathsep.join(map(str, compiler)), android


def generate(ui, source, work, classes):
    output = work / "tv-bindings"
    require(not output.resolve().is_relative_to(REPO), "Use an external work directory")
    output.mkdir(mode=0o700)
    for res in ("app/src/main/res", "app/src/leanback/res", "catvod/src/main/res"):
        base = REPO / res
        require(base.is_dir() and base.resolve() == base and not any(p.is_symlink() for p in base.rglob("*")),
                "Expected regular resources: " + res)
        require(not any(p.name.startswith("layout-") for p in base.iterdir()),
                "Review layout qualifier overlay before generating bindings")
    compiler, android = inputs(source, output)
    libs = [GATE["add_aar"](data, output / f"{package}.jar", classes) for package, data in android.items()]
    media_lock = (HERE / "ffmpeg.lock").read_text().splitlines()
    pin, = [line.split()[0] for line in media_lock if line.split()[1] == "google/ui.aar"]
    android["androidx.media3.ui"] = checked(ui.read_bytes(), pin, "Media3 UI symbols")
    for package, data in android.items():
        with ZipFile(BytesIO(data)) as archive:
            manifest = ElementTree.fromstring(archive.read("AndroidManifest.xml"))
            require(manifest.get("package") == package, "Unexpected R namespace")
            if package != "androidx.viewbinding":
                (output / f"{package}.txt").write_bytes(archive.read("R.txt"))

    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "21", "-target", "21",
                    "-encoding", "UTF-8", "-proc:none", "-cp", compiler, "-d", output,
                    HERE / "TvBindings.java"], cwd=output, check=True)
    subprocess.run(["java", "-Djavax.xml.accessExternalDTD=", "-Djavax.xml.accessExternalSchema=",
                    "-Djavax.xml.accessExternalStylesheet=", "-cp", str(output) + os.pathsep + compiler,
                    "TvBindings", REPO, output], cwd=output, check=True)
    generated = sorted((output / "generated").rglob("*.java"))
    names = {path.stem for path in generated if path.name != "R.java"}
    imports = {binding for layer in ("main", "leanback")
               for path in (REPO / "app/src" / layer / "java").rglob("*.java")
               for binding in re.findall(r"^import com\.fongmi\.android\.tv\.databinding\.(\w+);", path.read_text(), re.M)}
    require(imports and imports <= names and len(generated) == len(names) + 5, "Missing real binding or R source")
    print("TV_COMPILE_INPUTS", len(imports), "binding imports covered;", len(generated), "generated Java files;",
          len(libs), "runtime AARs; generator lock", LOCK, flush=True)
    return generated, libs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ui", type=Path, help="Locked Media3 ui.aar")
    parser.add_argument("source", type=Path, help="Offline app-binding.lock files")
    parser.add_argument("work", type=Path, help="Existing external directory")
    args = parser.parse_args()
    generate(args.ui.resolve(strict=True), args.source.resolve(strict=True), args.work.resolve(strict=True), set())
