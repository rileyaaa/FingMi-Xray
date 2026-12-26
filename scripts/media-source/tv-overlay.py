"""Open 593, never the private upstream AAR gate. No network or signing.

tv-compile creates a receipt only after the Java / EventBus gates. Pass the
digest it printed to tv-assemble in the SAME trusted job. This is an integrity
handoff, not authentication of a downloaded producer or an upstream receipt.
"""
from hashlib import sha1
from io import BytesIO
import json
from pathlib import Path
import runpy
import subprocess
from xml.etree import ElementTree
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TV = runpy.run_path(str(HERE / "tv-compile.py"))
PROJECT = runpy.run_path(str(HERE / "tv-project.py"))
COHORT = runpy.run_path(str(HERE.parent / "mpv-surface-probe/native-av-cohort.py"))
FF, MP = TV["FF"], TV["MPV"]
require, checked, sha = TV["require"], TV["checked"], TV["digest"]
AUDIO, MPV, TEXT = TV["AUDIO"], TV["OPEN"], TV["SUPPORT"]
UI = "fingmi593-ui-open.aar"
APP = "app-check"
READY = "open-leanback-debug.json"
ABIS = COHORT["ABIS"]
DISC = {"libfingmi593-udfread.so", "libfingmi593-disc.so"}
JNI = {AUDIO: {"libffmpeg.so", "libffmpegJNI.so", "libfingmi593-video.so"},
       MPV: MP["LIBS"] | DISC | {"libfingmi593-caption.so"}, "bridge.aar": {"libgojni.so"}}
OUTPUTS = {AUDIO: "audio/" + AUDIO, MPV: MPV, TEXT: TEXT, UI: APP + "/captions/" + UI}
MANIFESTS = {
    AUDIO: "androidx.media3.decoder.ffmpeg", MPV: "com.fingmi593.openmpv",
}
trees = ("app/src/main", "app/src/leanback", "app/schemas", "catvod/src/main", "tv-extension/src/main")
PIN = {
    "app/build.gradle": PROJECT["DSL"],
    "app/src/main/AndroidManifest.xml": "6df6ad9a1f46b4cec274dc14e23a0bae1f0be28c396ec7ae1277d91cdf441151",
    "app/src/leanback/AndroidManifest.xml": "7bcc9fb34f4576a959dd895255dc3915a9d352056b26cc2fb78b89e23ab18346",
    "catvod/consumer-rules.pro": "3ba2e037b281818dd50c579cb9238df22a2efb378ad25784143871c69b4757a1",
    "catvod/build.gradle": "73519b2d37cf9e1d78f31ed41e33804d9e1f4e3ce63c8f657ca2f9d633b4e6c8",
    "tv-extension/build.gradle": "02b7dc7b69a32dd176495320bc48b0b295da1b6e0c2bdc7b6964592f09c85381",
    "gradle/gradle-daemon-jvm.properties": "4ebe5bf0554dbd36bfb84890af0c25dee2c25f7e67995ab1ccd5c038d4b1741d",
    "gradle/libs.versions.toml": "becba300d7c3088f595225298b82092b368a1af0ee303c0f47ec9d49e91e266a",
    "gradle.properties": "06d255c975ba732bebce05e53a4497a9eac38618c5f2ba6ab051c90717fbaa9e",
    **{"app/libs/" + key: value for key, value in TV["VENDORED"].items()}
}


def read(file, pin=None):
    require(file == file.resolve(strict=True) and file.is_file(), "Not a regular isolated input: " + file.name)
    body = file.read_bytes()
    return checked(body, pin, file.name) if pin else body


def files(root):
    require(root.is_dir() and root == root.resolve(strict=True), "Invalid source directory")
    for p in sorted(root.rglob("*")):
        require(not p.is_symlink(), "Symlink in tree")
        if not p.is_dir():
            yield p.relative_to(root).as_posix(), read(p)


def verify_draft_service(data):
    key = "{http://schemas.android.com/apk/res/android}"
    services = ElementTree.fromstring(data).findall("application/service")
    draft = [item for item in services if item.get(key+"name") == "com.fingmi593.tv.TvDraftVerifier"]
    require(len(draft) == 1 and draft[0].get(key+"exported") == "false"
            and draft[0].get(key+"process") == ":fingmi_draft" and not len(draft[0])
            and sum(item.get(key+"process") == ":fingmi_draft" for item in services) == 1,
            "TV draft verification must be private and separate from playback")
    probe = [item for item in services if item.get(key+"name") == "com.fingmi593.tv.TvLatencyService"]
    require(len(probe) == 1 and probe[0].get(key+"exported") == "false"
            and probe[0].get(key+"process") == ":fingmi_latency" and not len(probe[0])
            and sum(item.get(key+"process") == ":fingmi_latency" for item in services) == 1,
            "TV measurement must be private and separate from playback and offline verification")


def product():
    names = set(PIN)
    for directory in trees:
        names.update(directory + "/" + name for name, _ in files(ROOT / directory))
    listing = subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD", "--", *trees, *PIN], cwd=ROOT)
    tracked = {}
    for row in listing.decode().split("\0")[:-1]:
        meta, name = row.split("\t", 1)
        mode, kind, oid = meta.split()
        require(mode in {"100644", "100755"} and kind == "blob", "Invalid product entry")
        tracked[name] = oid
    require(names == tracked.keys(), "Unexpected source tree")
    for name in sorted(names):
        require(not name.endswith(("/R.java", "/BuildConfig.java", "/EventIndex.java", ".class")),
                "Generated source entered project tree")
        data = read(ROOT / name, PIN.get(name))
        if name == "app/src/leanback/AndroidManifest.xml":
            verify_draft_service(data)
        git_oid = sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
        require(git_oid == tracked[name], "Uncommitted input: " + name)
        yield name, data


def stock(producer):
    approved = {}
    for lock in ("ffmpeg.lock", "app-media.lock"):
        for line in (HERE / lock).read_text().splitlines():
            pin, rel, url = line.split()
            if rel.startswith("google/") and rel.endswith(".aar"):
                key = Path(rel).stem
                require(key not in approved and rel == f"google/{key}.aar" and
                        url == "https://dl.google.com/dl/android/maven2/androidx/media3/" +
                        f"media3-{key}/1.11.1/media3-{key}-1.11.1.aar", "Bad AndroidX metadata")
                path = producer / ("audio/inputs/google" if lock == "ffmpeg.lock" else APP) / (key + ".aar")
                approved[key] = read(path, pin)
    require(set(approved) == TV["STANDARD"] | TV["EXTRA"], "Incomplete AndroidX inputs")
    return approved


def receipt(root, bridge):
    require(not root.is_relative_to(ROOT) and root == root.resolve(strict=True), "Use isolated producer")
    data = {"kind": "fingmi593-rebuilt-unsigned-v1",
            "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
            "files": {name: sha(body) for name, body in product()},
            "sources": {name: sha(body) for name, body in files(root / "tv-sources")},
            "google": {name: sha(body) for name, body in stock(root).items()},
            "artifacts": {name: sha(read(root / path)) for name, path in OUTPUTS.items()}}
    data["artifacts"]["bridge.aar"] = sha(read(bridge, PROJECT["BRIDGE"]))
    return COHORT["canonical"](data)


def seal(root, bridge, before):
    body = receipt(root, bridge)
    require(body == before, "Source or media changed during javac")
    with (root / APP / READY).open("xb") as out:
        out.write(body)
    print("OPEN_TV_UNSIGNED_INPUT_SHA256", sha(body), flush=True)


def archive(data):
    with ZipFile(BytesIO(data)) as z:
        entries = [f.filename for f in z.infolist() if not f.is_dir()]
        require(len(entries) == len(set(entries)) and all(
            not name.startswith("/") and "\\" not in name and ".." not in name.split("/") for name in entries
        ), "Invalid archive paths")
        return {name: z.read(name) for name in entries}


def manifest(data, name):
    doc = ElementTree.fromstring(data)
    require(doc.tag == "manifest" and doc.attrib == {"package": MANIFESTS[name]} and len(doc) == 1
            and doc[0].tag == "uses-sdk" and not len(doc[0]) and
            doc[0].attrib == {"{http://schemas.android.com/apk/res/android}minSdkVersion": "24"},
            "Unexpected rebuilt manifest: " + name)


def architecture(data, abi):
    width, machine = ABIS[abi]
    require(len(data) >= 64 and data[:7] == b"\x7fELF" + bytes((width, 1, 1))
            and data[16:20] == b"\3\0" + machine.to_bytes(2, "little"), "Wrong ELF: " + abi)


def native(aar, entries):
    wanted = {f"jni/{abi}/{lib}" for abi in ABIS for lib in JNI[aar]}
    require({k for k in entries if k.startswith("jni/") or k.endswith(".so")} == wanted,
            "Unexpected native set: " + aar)
    result = {}
    for key in wanted:
        _, abi, lib = key.split("/")
        architecture(entries[key], abi)
        result[(abi, lib)] = sha(entries[key])
    return result


def verify_native(root, media, ndk):
    ff, mp = root / "audio/native", root / "mpv"
    cohort = COHORT["receipt"](ff, mp, ndk)
    data = COHORT["canonical"](cohort)
    require(cohort["profile"] == "mpegts+spdif" and data == read(mp / "AV-COHORT.json") and
            sha(data) == read(mp / "AV-COHORT.sha256").decode().strip(), "Native cohort changed")
    locked = COHORT["manifest"](root / "linked", "SHA256SUMS",
              [abi + "/" + lib for abi in ABIS for lib in MP["LIBS"] | set(COHORT["FF_LIBS"])])
    expected = {}
    for name in JNI:
        entries = archive(media[name])
        if name in MANIFESTS:
            manifest(entries["AndroidManifest.xml"], name)
            require(entries["classes.jar"] == read((root / "audio" if name == AUDIO else root) / "classes.jar"),
                    "AAR class input changed")
            require(not any(path.endswith((".jar", ".dex")) and path != "classes.jar" for path in entries),
                    "Hidden program in AAR")
        if name == MPV:
            require(entries["META-INF/AV-COHORT.json"] == data and
                    entries["META-INF/disc-inputs.sha256"] == read(HERE / "disc.lock") and
                    entries["META-INF/libudfread-COPYING.txt"] == read(root / "disc/libudfread-1.2.0/COPYING") and
                    entries["META-INF/ndk-NOTICE.txt"] == read(ndk / "NOTICE") and
                    entries["META-INF/FFMPEG-PAIR.sha256"] == f"{sha(media[AUDIO])}  {AUDIO}\n".encode() and
                    all(entries[k] == v for k, v in MP["licenses"](root / "ass", mp).items()),
                    "Wrong paired native libraries or notices")
        if name == AUDIO:
            require(entries["META-INF/ffmpeg.lock"] == read(HERE / "ffmpeg.lock") and
                    entries["META-INF/FINGMI-NOTICE.txt"] == FF["NOTICE"].encode() and
                    entries["META-INF/Apache-2.0.txt"] == read(root / "audio/inputs/open/LICENSE") and
                    entries["META-INF/LGPL-2.1.txt"] == read(ff / "ffmpeg-8.1.4/COPYING.LGPLv2.1"),
                    "Wrong FFmpeg source or notices")
        expected.update(native(name, entries))
    for abi in ABIS:
        for lib, pin in cohort["bindings"][abi]["libraries"].items():
            require(expected[abi, lib] == pin, "Wrong native cohort")
        for lib in MP["LIBS"] | set(COHORT["FF_LIBS"]):
            require(expected[abi, lib] == locked[abi + "/" + lib], "Wrong linked native file")
        for lib in DISC:
            require(expected[abi, lib] == sha(read(root / "disc" / abi / lib)), "Wrong disc JNI output")
        for source, part in ((root / "audio", "video"), (root, "caption")):
            require(expected[abi, f"libfingmi593-{part}.so"] == sha(read(source / f"{abi}-{part}.so")),
                    "Wrong standalone JNI output")
    return expected


def captions(original, replacement, license_text):
    cap = runpy.run_path(str(HERE / "tv-captions.py"))
    before, after = archive(original), archive(replacement)
    classes = archive(after["classes.jar"])
    changes = cap["EXPECTED"] | {cap["UI"] + "TvCaptionMetrics.class"}
    require(replacement == cap["merge"](original, {key: classes[key] for key in changes}, license_text),
            "Out-of-scope UI change")
    prior = archive(before["classes.jar"])
    for item in cap["CONVERT"]:
        name = cap["UI"] + item + ".class"
        require(classes[name] != prior[name], "Stock UI class survived")


def materialize(root, bridge, target, ndk, pin):
    body = read(root / APP / READY, pin)
    require(body == receipt(root, bridge), "Stale Java receipt")
    data = json.loads(body)
    # Recreate the rewrite in isolation and compare *all* paths and bytes.
    (target / "app/src/main").mkdir(parents=True)
    runpy.run_path(str(HERE / "tv-source.py"))["stage"](target / "app/src/main/java")
    staged = {n: sha(v) for n, v in files(target / "app/src/main/java")}
    require(staged == data["sources"], "Wrong staged App sources")
    for rel, value in product():
        require(data["files"][rel] == sha(value), "Project changed")
        if not rel.startswith("app/src/main/java/") and rel != "app/build.gradle":
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write(value)
    media = {k: read(root / v, data["artifacts"][k]) for k, v in OUTPUTS.items()}
    media["bridge.aar"] = read(bridge, PROJECT["BRIDGE"])
    expected = verify_native(root, media, ndk)
    google = stock(root)
    pins = {name: digest for digest, name, _ in (row.split() for row in (HERE / "ffmpeg.lock").read_text().splitlines())}
    captions(google["ui"], media[UI], read(root / "audio/inputs/open/LICENSE", pins["open/LICENSE"]))
    dest = target / "app/open"
    dest.mkdir()
    for name, content in media.items():
        (dest / name).write_bytes(content)
    return sorted(media), expected, google
