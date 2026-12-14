"""Offline fixture tests. --seed is the actual Maven tree, --report is the fresh tv-maven.py report."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
M = runpy.run_path(str(HERE / "tv-maven.py"))
read, sha, require = M["read"], M["sha"], M["require"]
parse, layout = M["parse"], M["layout"]


def reject(label, func, *args):
    try:
        func(*args)
    except (ValueError, FileExistsError, FileNotFoundError, HTTPError):
        print("REFUSED", label)
        return
    raise AssertionError("accepted " + label)


def test_inventory(seed, contents, inventory, work):
    first, last = contents.splitlines()[0], contents.splitlines()[-1]
    reject("duplicate", parse, contents + first + b"\n")
    reject("reordered", parse, b"\n".join(reversed(contents.splitlines())))
    reject("repository", parse, contents.replace(b" google ", b" central ", 1))
    reject("classifier", parse, contents.replace(b"gradle813.jar", b"gradle810.jar", 1))
    reject("JitPack scope", parse, contents.replace(b" jitpack ", b" central ", 1))
    reject("traversal", parse, contents.replace(first, first.rsplit(b"/", 1)[0] + b"/../part.jar"))
    reject("foreign Media3", parse, contents + last.rsplit(b" ", 1)[0] + b" androidx/media3/x/1/x-1.aar\n")
    key = next(path for path in inventory if path.endswith(M["AAPT_FILE"]))
    off = {key: inventory[key]}
    target, bad = work / "out", work / "seed"
    each = bad / key
    each.parent.mkdir(parents=True)
    reject("missing", layout, bad, target, off)
    each.write_bytes(b"bad")
    reject("hash", layout, bad, target, off)
    each.unlink()
    each.symlink_to(seed / key)
    reject("symlink", layout, bad, target, off)
    each.unlink()
    with patch.dict("os.environ", {"FINGMI_CENTRAL_LIMIT": "1"}):
        reject("active backoff", layout, bad, target, off, True)
    with patch("urllib.request.build_opener") as request, patch.dict("os.environ", {}, clear=True):
        request.return_value.open.side_effect = HTTPError("https://unused.invalid/", 429, "rate", {}, None)
        reject("429", layout, bad, target, off, True)
        require(request.return_value.open.call_count == 1, "Retried after 429")
        request.return_value.open.reset_mock()
        request.return_value.open.side_effect = None
        response = request.return_value.open.return_value.__enter__.return_value
        response.status = 200
        response.geturl.return_value = M["ORIGINS"]["google"] + key
        response.headers = {"Retry-After": "60"}
        reject("Retry-After", layout, bad, target, off, True)
        require(not response.read.called and request.return_value.open.call_count == 1, "Consumed backoff body")
    require(not target.exists(), "Partial manifest published")
    digest = layout(seed, target, inventory)
    require(sha(read(target / "SHA256SUMS")) == digest, "Inventory did not match")
    reject("existing output", layout, seed, target, inventory)
    return digest


def test_metadata(seed, inventory):
    key = "androidx/room/room-runtime-android/2.8.5/room-runtime-android-2.8.5.module"
    owner = "androidx/room/room-runtime/2.8.5/room-runtime-2.8.5.module"
    pom = key[:-6] + "pom"
    wrong = read(seed / pom).replace(b"<artifactId>room-runtime-android</artifactId>",
                                     b"<artifactId>room-runtime</artifactId>", 1)
    reject("wrong POM owner", M["verify_pom"], pom, wrong)
    model = json.loads(read(seed / key, inventory[key][0]))
    wrong = json.loads(read(seed / owner, inventory[owner][0]))
    wrong["component"]["version"] = "0"
    reject("mismatched module version", M["verify_module"], owner, wrong)
    wrong = deepcopy(model)
    wrong["component"]["url"] = "../../foreign/2.8.5/foreign-2.8.5.module"
    reject("unbound multiplatform owner", M["verify_module"], key, wrong)
    orphan = dict(inventory)
    del orphan[owner]
    reject("orphan Android variant", M["variant_names"], seed, orphan)

    def renamed(**edits):
        changed = deepcopy(model)
        for variant in changed["variants"]:
            for item in variant.get("files", []):
                if item["name"] == "room-runtime.aar":
                    item.update(edits)
                    return changed
        raise AssertionError("Expected Android artifact missing")

    reject("wrong variant size", M["aliases"], key, renamed(size=0), inventory, dict(inventory))
    reject("escaping variant URL", M["aliases"], key, renamed(url="../room-runtime.aar"), inventory, dict(inventory))
    reject("escaping variant name", M["aliases"], key, renamed(name="../room-runtime.aar"), inventory, dict(inventory))
    reject("alias collision", M["aliases"], key, renamed(name=key.split("/")[-1]), inventory, dict(inventory))


def test_projection(report, digest, inventory, modules, metadata):
    data = json.loads(read(report))
    require(data["inventory"] == digest, "Report references another inventory")
    actual = data["graphs"]
    stock = {}
    for line in read(HERE / "app-media-modules.lock", M["A"]["MODS"]).decode().splitlines():
        digest_module, name, url = line.split()
        if name == "media3-ui":
            continue
        model = json.loads(read(modules / url.split("/")[-1], digest_module))
        filename = name + "-1.11.1.aar"
        pin_file, = {f["sha256"] for v in model["variants"] for f in v.get("files", []) if f["name"] == filename}
        stock[filename] = pin_file
    require(len(stock) == 16, "Missing non-UI stock files")
    report_for = M["report_for"]
    require(data == report_for(actual, inventory, digest, stock, metadata), "Report summary drift")
    require(not data["status"]["aaptLinux"]["unresolved"] and data["status"]["aaptLinux"]["files"] == 1,
            "Linux AAPT2 unresolved")
    require(data["gaps"] and data["scope"] == "offline-projection-only", "Unreviewed completeness claim")
    # Pin the actual boundary, not just a count. These exceptions remain fatal
    # in tv-maven.py; an unrelated missing Maven input fails this control too.
    roots = {"root project 'FingMi593OpenCheck'|com.github.mcxinyu:LibRtmp-Client-for-Android:v3.2.0.m2",
             "root project 'FingMi593OpenCheck'|com.github.thegrizzlylabs:sardine-android:0.9"}
    nano = ("com.github.TeamNewPipe:NewPipeExtractor:v0.26.5|"
            "com.github.TeamNewPipe:nanojson:e9d656ddb49a412a5a0a5d5ef20ca7ef09549996")
    expected = {"leanbackCompile": roots, "leanbackRuntime": roots | {nano}}
    for group, graph in actual.items():
        missing = expected.get(group, set())
        require(graph["unresolved"] == sorted(missing) and
                graph["failures"] == sorted("Could not find " + s.split("|")[1] + "." for s in missing),
                "Unexpected unresolved coordinate/file in " + group)
    failed = deepcopy(actual)
    failed.pop("annotationProcessors")
    reject("omitted processor scope", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["repeated"]["wrong-file"] = 2
    reject("unbound repeated request", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["edges"] = [s.replace("|runtimeElements", "|apiElements")
                                         for s in failed["agpRuntime"]["edges"]]
    reject("wrong AGP variant", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["edges"] = [s.replace("|gradle813RuntimeElements", "|runtimeElements")
                                         for s in failed["agpRuntime"]["edges"]]
    reject("wrong Kotlin plugin variant", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["edges"] = [s.replace("|runtimeElementsWithFixedAttribute", "|gradle813RuntimeElements")
                                         for s in failed["agpRuntime"]["edges"]]
    reject("wrong Kotlin API variant", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["artifacts"] = [s.replace("|" + M["KGP_API"] + "|", "|" + M["KGP_API_ALT"] + "|")
                                             for s in failed["agpRuntime"]["artifacts"]]
    reject("equal-hash wrong API file", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["artifacts"] = [s for s in failed["agpRuntime"]["artifacts"]
                                         if "|" + M["KGP_API_ALT"] + "|" not in s]
    reject("omitted Kotlin API classifier", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["agpRuntime"]["edges"] = [s for s in failed["agpRuntime"]["edges"]
                                     if not s.startswith("org.jetbrains.kotlin:fus-statistics-gradle-plugin:2.2.10|"
                                                         + M["KOTLIN_API"] + "|")]
    reject("unbound Kotlin API classifier", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["leanbackCompile"]["edges"] = [s.replace("|releaseApiElements-published", "|desktopApiElements-published")
                                                  for s in failed["leanbackCompile"]["edges"]]
    reject("desktop graphics instead of Android", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["leanbackRuntime"]["artifacts"] = [s for s in failed["leanbackRuntime"]["artifacts"]
                                                 if not s.startswith("androidx.graphics:graphics-shapes-android:")]
    reject("missing graphics AAR", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["annotationProcessors"]["edges"] = [s for s in failed["annotationProcessors"]["edges"]
                                                  if not s.startswith("root project")]
    reject("missing compiler root", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["leanbackRuntime"]["artifacts"].append(failed["leanbackRuntime"]["artifacts"][0])
    reject("duplicate artifact", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["aaptLinux"]["artifacts"][0] += "0"
    reject("wrong artifact proof", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    failed["leanbackCompile"]["artifacts"] = [s for s in failed["leanbackCompile"]["artifacts"]
                                                 if not s.startswith("androidx.media3:media3-container:")]
    reject("missing Media3", report_for, failed, inventory, digest, stock, metadata)
    failed = deepcopy(actual)
    probe = failed["leanbackRuntime"]
    probe["edges"] = [x.replace("|com.github.TeamNewPipe:NewPipeExtractor:v0.26.5|runtimeElements",
                                "|com.github.TeamNewPipe:NewPipeExtractor:v0.26.5|sourcesElements")
                      for x in probe["edges"]]
    reject("documentation selected", report_for, failed, inventory, digest, stock, metadata)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--modules", type=Path, required=True)
    args = parser.parse_args()
    lock = read(HERE / "assemble-maven.lock", M["LOCK"])
    items = parse(lock)
    with TemporaryDirectory() as scratch:
        pin = test_inventory(args.seed.absolute(), lock, items, Path(scratch).resolve())
    test_metadata(args.seed.absolute(), items)
    names = M["variant_names"](args.seed.absolute(), items)
    require("androidx/room/room-runtime-android/2.8.5/room-runtime.aar" in names, "Missing verified module alias")
    suspect = dict(items)
    key = "androidx/room/room-runtime-android/2.8.5/room-runtime-android-2.8.5.aar"
    suspect[key] = ("0" * 64, *items[key][1:])
    reject("wrong module alias digest", M["variant_names"], args.seed.absolute(), suspect)
    metadata = M["missing_metadata"](args.seed.absolute(), items)
    require(not metadata, "Missing published metadata")
    ext = M["EXTRACTOR"] + ".module"
    require(M["missing_metadata"](args.seed.absolute(), {k: v for k, v in items.items() if k != ext}) == [ext],
            "Missing extractor publication no longer detected")
    reject("unapproved extractor", parse, lock.replace(M["EXTRACTOR_PIN"].encode(), b"0" * 64))
    for i in range(4):
        model = json.loads(read(args.seed / ext))
        model["variants"][i]["files"][0]["sha256"] = "0" * 64
        reject("extractor file " + str(i), M["aliases"], ext, model, items, dict(items))
    model = json.loads(read(args.seed / ext))
    model["variants"][2]["attributes"]["org.gradle.category"] = "library"
    reject("extractor sources treated as binary", M["aliases"], ext, model, items, dict(items))
    test_projection(args.report.absolute(), pin, names, args.modules.absolute(), metadata)
    print("OFFLINE_MAVEN_CONTROLS", len(items), pin)
