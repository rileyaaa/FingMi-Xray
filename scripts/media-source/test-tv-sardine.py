"""Compile-only checks for the TV Sardine source rebuild, never a device or network test.

--host-framework accepts only the non-instrumented official Robolectric API 24 release:
org.robolectric:android-all:7.0.0_r1-robolectric-r1; Maven SHA1 3aa946712a7f6db7569b8a65f09b49f176ab1a72.
This mode cannot issue or install an AAR. No Robolectric or Sardine code is executed.
"""
import argparse
from io import BytesIO
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

S = runpy.run_path(str(Path(__file__).with_name("tv-sardine.py")))
require, read = S["require"], S["read"]
HOST_ONLY = "567bfa3cd3a8c9c5ca736bd86b3f90ff4d6a7ba333b9cfea6ff7d81924f90ce9"
TRACE = "7921c96c52f08a6d6ad86ba120a0b76c4cbf0364b4761856692d02703e9358ab"
BOUNDARY = b"""package com.github.catvod.net;
import com.thegrizzlylabs.sardineandroid.Sardine;
import com.thegrizzlylabs.sardineandroid.impl.OkHttpSardine;
import okhttp3.OkHttpClient;
final class SardineBoundary {
    static Sardine bind(OkHttpClient.Builder builder, NetTrace trace) {
        return new OkHttpSardine(builder.eventListenerFactory(trace::listener).build());
    }
}
"""


def verify_pom():
    pom = ElementTree.fromstring(S["POM"])
    for e in pom.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]

    def gav(element):
        return ":".join(element.findtext(key) for key in ("groupId", "artifactId", "version"))

    require(gav(pom) == S["LOCAL"] != S["ORIGINAL"] and pom.findtext("packaging") == "aar",
            "Missing source identity")
    deps = pom.findall("dependencies/dependency")
    require([(gav(dep), dep.findtext("scope")) for dep in deps] ==
            [("com.squareup.okhttp3:okhttp:4.12.0", "compile"), ("org.simpleframework:simple-xml:2.7.1", "runtime")],
            "Incorrect dependencies")
    require({(e.findtext("groupId"), e.findtext("artifactId")) for e in deps[1].findall("exclusions/exclusion")} ==
            {("*", key) for key in ("stax", "stax-api", "xpp3")}, "Lost XML exclusions")


def check(work, args):
    verify_pom()
    entries = S["snapshot"](args.seed)
    host = args.host_framework
    framework = read(host, HOST_ONLY) if host else read(
        args.android_home / "platforms/android-37.0/android.jar", S["FF"]["SDK"])
    cp = S["classpath"](work, args.m2, framework)
    classes = S["compile_library"](work, cp, entries)
    require(len(classes) == 97, "Unexpected Sardine output")
    # CatVod exports Sardine by api; no direct shipped Java use. Compile the actual
    # NetTrace and a synthetic consumer sharing one OkHttp client without dialing out.
    source = S["ROOT"] / "catvod/src/main/java/com/github/catvod/net/NetTrace.java"
    (work / "NetTrace.java").write_bytes(read(source, TRACE))
    (work / "SardineBoundary.java").write_bytes(BOUNDARY)
    probes = S["javac"](work, "interop", 21, cp + [work / "classes"], ["NetTrace.java", "SardineBoundary.java"])
    require(set(probes) == {"com/github/catvod/net/" + name + ".class"
                            for name in ("SardineBoundary", "NetTrace", "NetTrace$1", "NetTrace$Entry")},
            "No application interop proof")
    rejected = []

    def reject(key, fn, *inputs):
        try:
            fn(*inputs)
        except ValueError:
            rejected.append(key)
            return
        raise AssertionError("Unexpected pass: " + key)

    for name in ("LICENSE", "proguard-rules.pro", S["MANIFEST"], S["JAVA"] + S["PACKAGE"] + "Sardine.java"):
        reject(name, S["validate"], {**entries, name: entries[name] + b" "})
    reject("missing", S["validate"], {k: v for k, v in entries.items() if k != "LICENSE"})
    reject("extra", S["validate"], {**entries, "src/main/java/Extra.java": b"unreviewed"})
    reject("wrong framework", read, work / "deps/framework.jar", S["FF"]["SDK"] if host else HOST_ONLY)
    reject("wrong OkHttp", read, work / "deps/okhttp-android.jar", S["DEPS"][S["HTTP"]])
    reject("unknown sdk", S["rebuild"], work / "out", args.seed, work / "missing-sdk", args.m2)
    reject("overlap", S["rebuild"], args.m2, args.seed, work, args.m2)
    require(len(rejected) == 10 and not (work / "out").exists(), "Incomplete controls")
    if not host:
        aar, jar, sources = S["assemble"](entries, classes)
        with ZipFile(BytesIO(aar)) as a, ZipFile(BytesIO(jar)) as j, ZipFile(BytesIO(sources)) as src:
            require(a.read("classes.jar") == jar and a.read("proguard.txt") == entries["proguard-rules.pro"]
                    and a.read("AndroidManifest.xml") == entries[S["MANIFEST"]]
                    and a.read("META-INF/sardine/LICENSE") == j.read("META-INF/sardine/LICENSE") == entries["LICENSE"]
                    and set(j.namelist()) == set(classes) | {"META-INF/sardine/LICENSE", "META-INF/sardine/NOTICE"}
                    and all(src.read(key) == value for key, value in entries.items()), "Unexpected AAR payload")
    mode = "ROBOLECTRIC_API24_COMPILE_ONLY_NO_AAR" if host else "SDK37_COMPILE_AND_AAR_LAYOUT"
    print(f"SARDINE {mode} java=90 classes={len(classes)} netTraceBoundary={len(probes)} "
          f"okhttp-android=5.5.1 simple-xml=2.7.1 negative={len(rejected)}/10")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--m2", type=Path, required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=Path)
    source.add_argument("--fetch", action="store_true")
    platform = p.add_mutually_exclusive_group(required=True)
    platform.add_argument("--host-framework", type=Path)
    platform.add_argument("--android-home", type=Path)
    with TemporaryDirectory() as tmp:
        check(Path(tmp), p.parse_args())
