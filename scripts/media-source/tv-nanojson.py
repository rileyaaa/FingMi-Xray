"""Rebuild NewPipe's exact NanoJSON source dependency without running upstream build scripts.

No Maven publication or implied substitution. The result is a separate local source build,
not the JitPack binary. The origin's pom.xml uses source/target 1.8, with no runtime deps.
All 14 implementation files have Apache-2.0 notices. The unlicensed documentation-only
package-info.java is deliberately excluded. No upstream project scripts are inputs.
"""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import HTTPRedirectHandler, build_opener
from xml.etree import ElementTree
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPO = "TeamNewPipe/nanojson"
REV = "e9d656ddb49a412a5a0a5d5ef20ca7ef09549996"
REQUEST = "com.github.TeamNewPipe:nanojson:" + REV
LOCAL = "com.fingmi593.source:nanojson:e9d656d-rebuilt"
JAR = "nanojson-e9d656d-rebuilt.jar"
LOCK = "bf6368a8e679757313d96852c6eadf0a8187d4519272926abf442c79ed9c2dce"
LICENSE = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
DEFAULT_LICENSE = Path("/usr/share/common-licenses/Apache-2.0")
EXTRACTOR = "com/github/TeamNewPipe/NewPipeExtractor/v0.26.5/NewPipeExtractor-v0.26.5"
POM = "481318ff094defdc73586ac3f3502cc97dc2c57240011fcd96d83659d45e510c"
CONSUMER = "923bf0a60938d570ad176ed7b08fa9fec7d0772d7a386ca89a2dd3b9212979c7"
PACKAGE = "com/grack/nanojson/"
PREFIX = "src/main/java/" + PACKAGE
COPYRIGHT = "Copyright 2011 The nanojson Authors"
NOTICE = (COPYRIGHT + "\nUnmodified implementation sources from https://github.com/" + REPO +
          "/tree/" + REV + "\nIndependent source build; documentation-only package-info.java omitted.\n")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(body):
    return sha256(body).hexdigest()


def read(path, pin):
    require(path.is_file() and path.resolve() == path.absolute(), "Missing or linked input: " + path.name)
    data = path.read_bytes()
    require(digest(data) == pin, "Digest mismatch: " + path.name)
    return data


def extractor(repo):
    pom = ElementTree.fromstring(read(repo / (EXTRACTOR + ".pom"), POM))
    refs = [tuple(dep.findtext("{*}" + key) for key in ("groupId", "artifactId", "version", "scope"))
            for dep in pom.findall("{*}dependencies/{*}dependency")
            if dep.findtext("{*}artifactId") == "nanojson"]
    require(refs == [(*REQUEST.split(":"), "runtime")], "Wrong NewPipe dependency")
    return read(repo / (EXTRACTOR + ".jar"), CONSUMER)


def inventory():
    result = {}
    for row in read(HERE / "nanojson-source.lock", LOCK).decode().splitlines():
        pin, blob, size, name = row.split()
        require(re.fullmatch(PREFIX + r"Json[A-Za-z]+\.java", name) and name not in result, "Bad source path")
        result[name] = (pin, blob, int(size))
    require(len(result) == 14, "Bad source set")
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected source redirect")


def fetch(name, size):
    url = f"https://raw.githubusercontent.com/{REPO}/{REV}/{name}"
    with build_opener(NoRedirect).open(url, timeout=45) as response:
        require(response.status == 200 and response.url == url and "Retry-After" not in response.headers,
                "Source origin unavailable; stop")
        return response.read(size + 1)


def sources(seed):
    pins = inventory()
    if seed is not None:
        require(seed.is_dir() and seed.resolve() == seed.absolute(), "Missing or linked seed")
        entries = list(seed.rglob("*"))
        require(not any(p.is_symlink() for p in entries) and
                {p.relative_to(seed).as_posix() for p in entries if not p.is_dir()} == set(pins),
                "Incorrect source set")
    files = {}
    for name, (pin, blob, size) in pins.items():
        body = read(seed / name, pin) if seed is not None else fetch(name, size)
        require(len(body) == size and digest(body) == pin and
                sha1(f"blob {size}\0".encode() + body).hexdigest() == blob, "Unverified source: " + name)
        require(COPYRIGHT.encode() in body and b"Licensed under the Apache License, Version 2.0" in body
                and b"package com.grack.nanojson;" in body, "License or package mismatch")
        files[name] = body
    return files


def java(work, *arguments):
    exe = shutil.which("java")
    require(exe, "JDK 21 required")
    return subprocess.run([exe, "-Djava.io.tmpdir=" + str(work), *arguments], cwd=work, check=True,
                          env={"HOME": str(work), "LANG": "C.UTF-8"}, timeout=90,
                          text=True, stdout=subprocess.PIPE).stdout.strip()


def compile_sources(work, files):
    target = work / "classes"
    target.mkdir()
    empty = work / "empty"
    empty.mkdir()
    for name, body in files.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    compiler = ["-m", "jdk.compiler/com.sun.tools.javac.Main"]
    version = java(work, *compiler, "-version")
    require(re.match(r"javac 21(?:\.|$)", version), "JDK 21 required")
    # Keep the upstream source/target settings. This alone does not prove the Android API floor.
    java(work, *compiler, "-proc:none", "-g:none", "-encoding", "UTF-8", "-source", "8", "-target", "8",
         "-classpath", str(empty), "-sourcepath", str(empty), "-d", str(target), *sorted(files))
    classes = {p.relative_to(target).as_posix(): p.read_bytes() for p in target.rglob("*") if p.is_file()}
    expected = {name.removeprefix("src/main/java/").removesuffix(".java") + ".class" for name in files}
    expected.update(PACKAGE + inner + ".class" for inner in (
        "JsonParser$JsonParserContext", "JsonReader$Type", "JsonTokener$PseudoUtf8Reader",
        "JsonWriter$1", "JsonWriter$JsonWriterContext"))
    require(set(classes) == expected and all(body[:8] == bytes.fromhex("cafebabe00000034")
                                             for body in classes.values()), "Wrong class inventory or target")
    return version, classes


def build(repo, seed, license_file, out):
    out = out.absolute()
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir() and out.resolve() == out
            and not out.is_relative_to(ROOT) and not out.is_relative_to(repo.resolve())
            and (seed is None or not out.is_relative_to(seed.resolve())), "Need a fresh external output")
    extractor(repo)
    license_bytes = read(license_file, LICENSE)
    files = sources(seed)
    with TemporaryDirectory(dir=out.parent) as directory:
        work = Path(directory)
        version, classes = compile_sources(work, files)
        entries = {**classes, "META-INF/LICENSE": license_bytes, "META-INF/NOTICE": NOTICE.encode()}
        stage = work / "result"
        stage.mkdir()
        with ZipFile(stage / JAR, "x") as archive:
            for name, body in sorted(entries.items()):
                archive.writestr(ZipInfo(name), body)
        receipt = {
            "origin": "https://github.com/" + REPO, "revision": REV, "lockSha256": LOCK,
            "license": "Apache-2.0", "licenseSha256": LICENSE, "sources": len(files), "classes": len(classes),
            "compiler": version, "target": 8, "requested": REQUEST, "local": LOCAL,
            "extractorPomSha256": POM, "extractorJarSha256": CONSUMER, "jar": JAR,
            "sha256": digest((stage / JAR).read_bytes()), "scope": "SOURCE_BUILD_ONLY_NOT_JITPACK",
        }
        (stage / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
        stage.rename(out)
        return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m2", type=Path, required=True)
    parser.add_argument("--license", type=Path, default=DEFAULT_LICENSE)
    parser.add_argument("--output", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=Path, help="Isolated source tree containing the 14 pinned .java files only")
    source.add_argument("--fetch", action="store_true", help="Read the pinned implementation files from GitHub")
    args = parser.parse_args()
    result = build(args.m2, args.seed, args.license, args.output)
    print("NANOJSON", result["scope"], result["local"], result["sha256"])
