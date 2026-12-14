"""Rebuild the pinned Sardine Android library as a *separate* source artifact.

JitPack build metadata for 0.9 names the same commit as annotated tag v0.9.
This is not evidence of a downloadable JitPack AAR. No upstream scripts run here.
Only the locked framework SDK can produce output. Java 17 matches upstream;
we check compatibility against the application's selected Android OkHttp 5.5.1.
"""
import argparse
from hashlib import sha1
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
from urllib.request import build_opener
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FF = runpy.run_path(str(HERE / "build-ffmpeg.py"))
N = runpy.run_path(str(HERE / "tv-nanojson.py"))
archive, digest, java = FF["archive"], N["digest"], N["java"]
require, read = N["require"], N["read"]
REPO = "thegrizzlylabs/sardine-android"
COMMIT = "d0af7ae8e7ee0654a763c4c6f638a5e98b1782e9"
TAG = "82317cf10940395551898f35bc02f2c162d53e80"
# Read-only https://jitpack.io/api/builds/com.github.thegrizzlylabs/sardine-android/0.9
# version=0.9, status=ok, message="Not found"; use as a commit mapping only.
BUILD_METADATA = "89603c5641dbcdd5e8dfc9e42d959c298f0d1fa937bcfae829157a11b5b017b6"
LOCK = "9eed87b859f74419c547ea2a9e392cee9e0fcbad2deb3c75ab78de78a6a6086d"
MANIFEST = "src/main/AndroidManifest.xml"
PACKAGE = "com/thegrizzlylabs/sardineandroid/"
JAVA = "src/main/java/"
VERSION = "0.9-d0af7ae-rebuilt"
ID = "sardine-android-" + VERSION
PREFIX = "com/fingmi593/source/sardine-android/" + VERSION
ORIGINAL = "com.github.thegrizzlylabs:sardine-android:0.9"
LOCAL = "com.fingmi593.source:sardine-android:" + VERSION
HTTP = "com/squareup/okhttp3/okhttp-android/5.5.1/okhttp-android-5.5.1.aar"
DEPS = {
    HTTP: "ce00fd7751cf7e4f28ba73a0287b3cc0c62b8b83f038e428592eeef189513ee1",
    "com/squareup/okio/okio-jvm/3.18.1/okio-jvm-3.18.1.jar":
        "b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be",
    "org/jetbrains/annotations/23.0.0/annotations-23.0.0.jar":
        "7b0f19724082cbfcbc66e5abea2b9bc92cf08a1ea11e191933ed43801eb3cd05",
    "org/jetbrains/kotlin/kotlin-stdlib/2.4.20/kotlin-stdlib-2.4.20.jar":
        "2226de463d309d4a5500a481320b3dea515a6981dcae1def531fbc158884e25f",
    "org/simpleframework/simple-xml/2.7.1/simple-xml-2.7.1.jar":
        "7a43d2d5e488e0dac57a6de0284df4413a4733365239649309c4b693f4e429f9",
}
NOTICE = (f"Sardine Android v0.9, https://github.com/{REPO}/tree/{COMMIT}\n"
          "Copyright 2009-2011 Jon Stevens et al.\n"
          "copyright(c) 2014 SAS Institute, Cary NC 27513 Created on Oct 23, 2014\n"
          "Independent TV source build. Implementation and consumer rules unchanged.\n").encode()
# Retain the author's declared dependency minima, scopes and exclusions (build.gradle
# blob afcfe138509fe0c72ba798d41ed4222c49ac3db5), not a POM for the original coordinate.
POM = f"""<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>com.fingmi593.source</groupId>
  <artifactId>sardine-android</artifactId>
  <version>{VERSION}</version>
  <packaging>aar</packaging>
  <url>https://github.com/{REPO}/tree/{COMMIT}</url>
  <licenses><license><name>Apache-2.0</name></license></licenses>
  <dependencies>
    <dependency>
      <groupId>com.squareup.okhttp3</groupId><artifactId>okhttp</artifactId>
      <version>4.12.0</version><scope>compile</scope>
    </dependency>
    <dependency>
      <groupId>org.simpleframework</groupId><artifactId>simple-xml</artifactId>
      <version>2.7.1</version><scope>runtime</scope>
      <exclusions>
        <exclusion><groupId>*</groupId><artifactId>stax</artifactId></exclusion>
        <exclusion><groupId>*</groupId><artifactId>stax-api</artifactId></exclusion>
        <exclusion><groupId>*</groupId><artifactId>xpp3</artifactId></exclusion>
      </exclusions>
    </dependency>
  </dependencies>
</project>
""".encode()


def inventory():
    rows = read(HERE / "sardine-source.lock", LOCK).decode().splitlines()
    pins = {}
    for row in rows:
        pin, blob, size, name = row.split()
        require(name not in pins and (name in {"LICENSE", "proguard-rules.pro", MANIFEST}
                or re.fullmatch(JAVA + PACKAGE + r"(?:[a-z]+/)*[A-Za-z]+\.java", name)),
                "Invalid Sardine source path")
        pins[name] = pin, blob, int(size)
    require(len(pins) == 93 and sum(name.endswith(".java") for name in pins) == 90, "Wrong source set")
    return pins


def snapshot(seed):
    pins = inventory()
    if seed is not None:
        require(seed.is_dir() and seed.resolve() == seed.absolute(), "Missing or linked seed")
        paths = list(seed.rglob("*"))
        require(not any(p.is_symlink() for p in paths) and
                {p.relative_to(seed).as_posix() for p in paths if not p.is_dir()} == set(pins), "Wrong input tree")
        return validate({key: read(seed / key, value[0]) for key, value in pins.items()})
    url = f"https://codeload.github.com/{REPO}/zip/{COMMIT}"
    with build_opener(N["NoRedirect"]()).open(url, timeout=75) as response:
        require(response.status == 200 and response.url == url and "Retry-After" not in response.headers,
                "Source origin unavailable; stop")
        raw = response.read(2 << 20)
        require(len(raw) < (2 << 20), "Oversized source archive")
    with ZipFile(BytesIO(raw)) as tree:
        base = "sardine-android-" + COMMIT + "/"
        require(len(set(tree.namelist())) == len(tree.namelist()), "Duplicate archive entry")
        require({i.filename[len(base):] for i in tree.infolist()
                 if i.filename.startswith(base + "src/main/") and not i.is_dir()} ==
                {p for p in pins if p.startswith("src/main/")}, "Unexpected Android input")
        require(all(tree.getinfo(base + name).file_size == info[2] for name, info in pins.items()), "Bad size")
        # Never extract or run project build scripts, wrappers or tests.
        return validate({name: tree.read(base + name) for name in pins})


def validate(files):
    pins = inventory()
    require(set(files) == set(pins), "Incomplete source snapshot")
    for name, data in files.items():
        pin, oid, size = pins[name]
        require(len(data) == size and digest(data) == pin and
                sha1(f"blob {size}\0".encode() + data).hexdigest() == oid, "Source mismatch: " + name)
    return files


def classpath(work, m2, framework):
    deps = work / "deps"
    deps.mkdir()
    (deps / "framework.jar").write_bytes(framework)
    for key, pin in DEPS.items():
        data = read(m2 / key, pin)
        if key == HTTP:
            with ZipFile(BytesIO(data)) as aar:
                data = aar.read("classes.jar")
            require(digest(data) == "1dc59d283780d37a351698cc7b6f790fe8dab522c2a048541e625296bdf6e837",
                    "Unexpected OkHttp Android classes")
            key = "okhttp-android.jar"
        (deps / Path(key).name).write_bytes(data)
    return sorted(deps.glob("*.jar"))


def javac(work, name, level, cp, files):
    dest = work / name
    dest.mkdir()
    compiler = ["-m", "jdk.compiler/com.sun.tools.javac.Main"]
    version = java(work, *compiler, "-version")
    require(re.fullmatch(r"javac 21(?:\.\d+)*(?:[+-]\S+)?", version.splitlines()[-1] if version else ""),
            "JDK 21 required; compiler reported: " + version[:256])
    java(work, *compiler, "-proc:none", "-encoding", "UTF-8", "-g:none", "-source", str(level), "-target",
         str(level), "-classpath", os.pathsep.join(map(str, cp)), "-sourcepath", str(work / "empty"),
         "-d", str(dest), *sorted(files))
    return {p.relative_to(dest).as_posix(): p.read_bytes() for p in dest.rglob("*") if p.is_file()}


def compile_library(work, cp, entries):
    validate(entries)
    inputs = {name: data for name, data in entries.items() if name.endswith(".java")}
    for name, data in inputs.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    classes = javac(work, "classes", 17, cp, inputs)
    top = {name.removeprefix(JAVA).removesuffix(".java") + ".class" for name in inputs}
    nested = {PACKAGE + inner + ".class" for inner in (
        "DavResource$DavProperties", "DavPrincipal$PrincipalType", "DavAce$1",
        "impl/OkHttpSardine$AuthenticationInterceptor", "report/SyncCollectionReport$Result",
        "report/SyncCollectionReport$SyncLevel", "model/Property$PropertyConverter")}
    require(set(classes) == top | nested, "Unexpected compiled class")
    require(all(body[:8] == bytes.fromhex("cafebabe0000003d") for body in classes.values()), "Wrong JVM target")
    return classes


def assemble(entries, classes):
    license_files = {"META-INF/sardine/LICENSE": entries["LICENSE"], "META-INF/sardine/NOTICE": NOTICE}
    jar = archive({**classes, **license_files})
    aar = archive({"AndroidManifest.xml": entries[MANIFEST], "classes.jar": jar,
                   "proguard.txt": entries["proguard-rules.pro"], "R.txt": b"", **license_files})
    sources = archive({**entries, "META-INF/sardine/NOTICE": NOTICE})
    return aar, jar, sources


def rebuild(out, seed, sdk, m2):
    out = out.absolute()
    require(out.resolve() == out and out.parent.is_dir() and not out.exists() and not out.is_symlink()
            and not any(out.is_relative_to(p.resolve()) for p in (ROOT, seed, sdk, m2) if p),
            "New external output required")
    framework = read(sdk / "platforms/android-37.0/android.jar", FF["SDK"])
    entries = snapshot(seed)
    with TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp)
        cp = classpath(work, m2, framework)
        classes = compile_library(work, cp, entries)
        aar, jar, sources = assemble(entries, classes)
        stage = work / "result"
        stage.mkdir()
        for suffix, blob in ((".aar", aar), (".pom", POM), ("-sources.jar", sources)):
            (stage / (ID + suffix)).write_bytes(blob)
        receipt = {"requested": ORIGINAL, "local": LOCAL, "commit": COMMIT, "tagObject": TAG,
                   "mapping": BUILD_METADATA, "lock": LOCK, "module": PREFIX, "framework": FF["SDK"],
                   "sha256": digest(aar), "classes": digest(jar), "sources": digest(sources), "pom": digest(POM),
                   "compiled": len(classes), "dependencies": DEPS, "scope": "SOURCE_BUILD_ONLY_NOT_JITPACK"}
        (stage / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
        stage.rename(out)
        print("SARDINE_SOURCE_AAR", json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--m2", type=Path, required=True)
    p.add_argument("--android-home", type=Path, required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=Path)
    source.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    rebuild(args.out, args.seed, args.android_home, args.m2)
