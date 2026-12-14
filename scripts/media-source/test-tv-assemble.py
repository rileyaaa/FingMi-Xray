"""Offline checks with the actual pinned Media3 AARs, module files and standalone GIF renderer.
No mock AGP, no substitute Android framework, no fabricated open-media or APK receipt.
Pass producer-style audio/inputs/google root, flat app-media.lock extras,
flat .module directory, android-gif-drawable-1.2.32.aar and Gradle ZIP.
"""
import argparse
from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE / "tv-assemble.py"))
O, TV, require = A["O"], A["TV"], A["require"]


def reject(label, func, *args):
    try:
        func(*args)
    except (ValueError, FileNotFoundError, FileExistsError):
        print("REFUSED", label)
    else:
        raise AssertionError("Accepted " + label)


def sources(work):
    root = A["ROOT"]
    before = {k: A["sha"](v) for k, v in O["product"]()}
    fixture = runpy.run_path(str(HERE.parent / "fingmi593-tv-resources.py"))
    fixture["check_launcher"](root / "app/src")
    fixture["check_titles"](root / "app/src")
    stage = runpy.run_path(str(HERE / "tv-source.py"))["stage"]
    changed = stage(work / "java")
    original = dict(O["files"](root / "app/src/main/java"))
    staged = dict(O["files"](work / "java"))
    require(original.keys() == staged.keys() and
            {k for k in staged if staged[k] != original[k]} == {str(p) for p in changed}, "Source drift")
    reject("source destination reuse", stage, work / "java")
    require(before == {k: A["sha"](v) for k, v in O["product"]()}, "Product modified")
    print("PRODUCT", len(before), "staged", len(staged), "rewrites", len(changed))


def abi(work, gif):
    path = A["GIF"]
    dest = work / "verified"
    file = dest / path
    file.parent.mkdir(parents=True)
    payload = A["read"](gif, A["approved"]()[path])
    file.write_bytes(payload)
    entries = O["archive"](payload)
    pins = A["native_extras"]({path}, dest, {path.rsplit("/", 1)[0]})
    for abi in A["ABIS"]:
        lib = "libpl_droidsonroids_gif.so"
        name = f"lib/{abi}/{lib}"
        data = entries["jni/" + abi + "/" + lib]
        split = {name: data}
        require(A["split"](split, pins) == abi, "ABI readback")
        other = next(key for key in A["ABIS"] if key != abi)
        reject("wrong ELF " + abi, O["architecture"], data, other)
        reject("stray JNI " + abi, A["split"], {**split, "lib/" + abi + "/libother.so": data}, pins)
        reject("changed byte " + abi, A["split"], {name: data[:-1]}, pins)
        reject("multiple ABIs " + abi, A["split"], {**split, "lib/x86/libx.so": data}, pins)
    reject("not same-run MPV", O["native"], O["MPV"], entries)
    reject("not bridge", A["read"], gif, O["PROJECT"]["BRIDGE"])
    require(O["DISC"] <= O["JNI"][O["MPV"]], "Disc closure lost")
    for name, package in O["MANIFESTS"].items():
        xml = ('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="' + package +
               '"><uses-sdk android:minSdkVersion="24"/></manifest>').encode()
        O["manifest"](xml, name)
        reject("changed minSdk " + name, O["manifest"], xml.replace(b"24", b"23"), name)
        reject("autostart permission " + name, O["manifest"], xml.replace(b"</manifest>",
               b'<uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED"/></manifest>'), name)
    signed = O["FF"]["archive"]({"META-INF/TEST.SF": b"test"})
    reject("signature record", A["unsigned"], signed)
    reject("missing producer", O["materialize"], work, gif, work / "project", work / "ndk", "0" * 64)
    # These invalid trees must fail before Gradle is invoked.
    for bad in ["../a.jar", "a/b.jar\na/b.jar", "androidx/media3/media3-ui/1/ui.aar", path]:
        raw = "".join("0" * 64 + "  " + p + "\n" for p in bad.splitlines()).encode()
        (work / "SHA256SUMS").write_bytes(raw)
        reject("invalid Maven pin " + bad.splitlines()[0], A["offline_repo"], work, A["sha"](raw), work / "out")
    require(not (work / "out").exists(), "Unexpected writes")


def maven(work, source):
    # Selected preflight only: do not claim this is a complete AGP resolution.
    known = A["approved"]()
    prefix = A["AGP"]
    where = work / "maven"
    selected = {prefix + ext for ext in (".jar", ".module", ".pom")} | {A["GIF"]}
    for _, _, url, alias in O["PROJECT"]["pins"]():
        if alias != "@agp":
            path = url.removeprefix("https://jitpack.io/")
            selected.update({path, path.rsplit(".", 1)[0] + ".pom"})
    for path in selected:
        dest = where / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(A["read"](source / dest.name, known[path]))
    body = "".join(known[p] + "  " + p + "\n" for p in sorted(selected)).encode()
    (where / "SHA256SUMS").write_bytes(body)
    pin = A["sha"](body)
    inventory = A["offline_repo"](where, pin, work / "staged")
    require(inventory.keys() == selected, "Staged wrong Maven set")
    print("M2_PARTIAL", len(inventory), "AGP, GIF, 4 JitPack jars/AARs + metadata only")
    reject("inventory changed", A["offline_repo"], where, "0" * 64, work / "bad-pin")
    (where / A["GIF"]).write_bytes(b"")
    reject("tracked Maven content changed", A["offline_repo"], where, pin, work / "bad-jar")


def metadata(work, args):
    project = work / "metadata"
    project.mkdir()
    for keys, source, subdir in ((TV["STANDARD"], args.google, "audio/inputs/google"),
                                 (TV["EXTRA"], args.extras, "app-check")):
        dest = work / subdir
        dest.mkdir(parents=True)
        for key in keys:
            name = key + ".aar"
            shutil.copyfile(source / name, dest / name)
    google = O["stock"](work)
    classes = set()
    for key, data in google.items():
        TV["add_aar"](data, work / (key + ".jar"), classes)
    require("androidx.media3.container.NalUnitUtil" in classes, "Missing container")
    reject("duplicate UI", TV["add_aar"], google["ui"], work / "duplicate.jar", classes)
    reject("missing container", A["modules"], args.modules,
           {k: v for k, v in google.items() if k != "container"}, work / "bad")
    reject("wrong stock AAR", A["modules"], args.modules, dict(google, common=google["ui"]), work / "bad2")
    deps = A["modules"](args.modules, google, project / "media")
    original = list((project / "media").rglob("*.aar"))
    require(len(original) == 16 and not any("media3-ui-" in p.name for p in original), "Unmodified UI")
    builds = sorted([*O["OUTPUTS"], "bridge.aar"])
    dsl = A["dsl"](builds, deps)
    reject("second UI", A["dsl"], builds + ["media3-ui-1.11.1.aar"], deps)
    for marker in ("annotationProcessor libs.room.compiler", "annotationProcessor libs.eventbus.annotation.processor",
                   "annotationProcessor libs.glide.compiler", "signingConfig = null", "viewBinding = true",
                   "buildConfig = true", "leanbackDebug", "media3-container:1.11.1", *builds):
        require(dsl.count(marker) == (2 if marker == "leanbackDebug" else 1), "Invalid DSL: " + marker)
    require(not any(item in dsl for item in ("app-check", "local.properties", "signingConfigs", "media3-ui:",
                                             "buildSrc", "archiveFiles", "tv-bridge.jar")), "Stale app inputs")
    (project / "app.gradle").write_text(dsl)
    (project / "settings.gradle").write_text(A["SETTINGS"].split("include ':app'")[0])
    # Ask the genuine pinned Gradle distribution to parse the generated script
    # and resolve each stock artifact, isolated from the remaining AGP graph.
    selected = [key for key in deps if key.startswith("androidx.media3:")]
    closure = [key for key in selected if key != 'androidx.media3:media3-container:1.11.1']
    (project / "build.gradle").write_text("""configurations {
    verified {
        transitive = false
        attributes {
            attribute(Usage.USAGE_ATTRIBUTE, objects.named(Usage, Usage.JAVA_RUNTIME))
        }
    }
    mediaOnly {
        attributes {
            attribute(Usage.USAGE_ATTRIBUTE, objects.named(Usage, Usage.JAVA_RUNTIME))
        }
    }
}
dependencies {
""" + "".join(f"    verified '{key}'\n" for key in selected) + "".join(
        f"    mediaOnly '{key}'\n" for key in closure) + """

}
tasks.register('resolveInputs') {
    doLast {
        def unit = new org.codehaus.groovy.control.CompilationUnit()
        unit.addSource(file("app.gradle"))
        unit.compile(org.codehaus.groovy.control.Phases.CONVERSION)
        def aars = configurations.verified.files
        assert aars.size() == 16
        // Inspect only the immutable Media3 portion of the graph; other
        // artifacts require the separately reviewed complete repository.
        def fromEdges = configurations.mediaOnly.incoming.resolutionResult.allComponents*.id.findAll {
            it instanceof org.gradle.api.artifacts.component.ModuleComponentIdentifier && it.group == 'androidx.media3'
        }.collect { it.module + '-' + it.version + '.aar' }.toSet()
        assert fromEdges == aars*.name.toSet()
        println "MEDIA3_GRAPH: 15 roots resolve 16 modules including media3-container"
        assert aars.every { it.name.endsWith('-1.11.1.aar') }
        file("resolved.txt").text = aars*.name.sort().join('\\n')
    }
}
""")
    java = Path(shutil.which("java")).resolve().parents[1]
    A["gradle"](work, args.gradle, java, work / "unused", project, ["resolveInputs"])
    require((project / "resolved.txt").read_text().splitlines() == sorted(p.name for p in original),
            "Gradle selected wrong modules")
    print("MEDIA3", len(google), "stock classes", len(classes), "non-UI AARs", len(original),
          "UI external edges", len(deps) - len(original))
    (work / "app-check/container.aar").write_bytes(google["ui"])
    reject("mixed producer", O["stock"], work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("google", "extras", "modules", "gif", "gradle"):
        parser.add_argument(name, type=lambda val: Path(val).absolute())
    parser.add_argument("--maven-inputs", type=lambda val: Path(val).absolute(),
                        help="Optional flat app-project.lock + POMs, AGP module file and GIF AAR")
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        work = Path(temporary).resolve()
        sources(work)
        abi(work, args.gif)
        if args.maven_inputs:
            maven(work, args.maven_inputs)
        metadata(work, args)
    require(not work.exists(), "Temporary output survived")
    print("OPEN_593_PREFLIGHT_OK no AGP assemble, Java pass, APK, signing or Android execution")
