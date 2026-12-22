"""Stage exact public Maven coordinates and run the offline data-only Gradle projection.

Only the Gradle distribution is executed, never a downloaded plugin. A graph report
is NOT LeanbackDebug compilation, Android variant selection by AGP, or an APK.
One reviewed inventory, with independent SHA256SUMS, feeds tv-assemble.py later.
"""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
import tomllib
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE / "tv-assemble.py"))
JUPNP = runpy.run_path(str(HERE / "tv-jupnp-checkout.py"))
O, ROOT = A["O"], A["ROOT"]
read, sha, require = A["read"], A["sha"], A["require"]
LOCK = "69a935380c720973e8f35bc9ec0c162762a914e462fc0300245b4aa19ea64ef3"
EXTRACTOR = "com/github/TeamNewPipe/NewPipeExtractor/v0.26.5/NewPipeExtractor-v0.26.5"
EXTRACTOR_PIN = "229ee44415608906b6f3485b5b38bb2f98300a53e2217980b24fa93db8292d9c"
EXTRACTOR_DOC = {
    "sources": (512084, "693c1e23cfaae77af3693af2441261ab89d55a89b11a35d36ecdec03dbb4e7c8"),
    "javadoc": (2076753, "f0be525a3f1ccbd07b717070253388d55e0b4fefe6a465517382e25e87986a2f"),
}
KOTLIN = "org.jetbrains.kotlin:kotlin-gradle-plugin:2.2.10"
KOTLIN_API = "org.jetbrains.kotlin:kotlin-gradle-plugin-api:2.2.10"
AGP = "com.android.tools.build:gradle:9.5.3"
AAPT = "com.android.tools.build:aapt2:9.5.3-16666295:linux"
KGP = "kotlin-gradle-plugin-2.2.10-gradle813.jar"
KGP_API = "kotlin-gradle-plugin-api-2.2.10.jar"
KGP_API_ALT = "kotlin-gradle-plugin-api-2.2.10-gradle813.jar"
KGP_SHA = "bd6b97bd9e563bb57db55a98eaad4306e3f0b39c8a0f9be76e476b22ad51f3b8"
GROUPS = {"agpRuntime", "leanbackRuntime", "leanbackCompile", "annotationProcessors", "desugarLibraries", "aaptLinux"}


def manifest(entries):
    return "".join(f"{digest}  {path}\n" for path, digest in sorted(entries.items())).encode()


def roots(media):
    def pinned(name):
        return read(ROOT / name, O["PIN"][name]).decode()

    catalog = tomllib.loads(pinned("gradle/libs.versions.toml"))

    def coord(alias):
        lib = catalog["libraries"][alias]
        return ":".join((lib["group"], lib["name"], catalog["versions"][lib["version"]["ref"]]))

    def source(name):
        body = pinned(name).split("\ndependencies {\n", 1)[1].split("\n}", 1)[0]
        deps = []
        for role, item in re.findall(
                r"^    (api|implementation|leanbackImplementation|annotationProcessor|coreLibraryDesugaring) "
                r"libs\.([.\w]+)$", body, re.M):
            keys = (catalog["bundles"][item[8:]] if item.startswith("bundles.") else [item.replace(".", "-")])
            deps.extend((role, coord(key)) for key in keys)
        return deps

    direct = source("app/build.gradle") + source("catvod/build.gradle")
    common = {x for r, x in direct if r in {"implementation", "leanbackImplementation", "api"}}
    common.update(media)
    common.add("androidx.databinding:viewbinding:9.5.3")
    return {
        "okhttp": coord("okhttp"),
        "groups": {
            "agpRuntime": [AGP],
            "aaptLinux": [AAPT],
            "leanbackCompile": sorted(common),
            "leanbackRuntime": sorted(common),
            "annotationProcessors": sorted({x for r, x in direct if r == "annotationProcessor"}),
            "desugarLibraries": sorted({x for r, x in direct if r == "coreLibraryDesugaring"}),
        }
    }


def projection(work, repo, pin, dist, modules, google, java):
    project = work / "probe"
    project.mkdir()
    A["offline_repo"](repo, pin, project / "verified")
    media = A["modules"](modules, google, project / "media")
    declarations = roots(media)
    (project / "settings.gradle").write_text(A["SETTINGS"].split("include ':app'")[0])
    (project / "build.gradle").write_bytes(read(HERE / "tv-maven.gradle"))
    (project / "roots.json").write_text(json.dumps(declarations, sort_keys=True))
    A["gradle"](work, dist, java, work / "no-sdk", project, ["mavenReport"])
    report = json.loads(read(project / "observed.json"))
    return report


def encode(data):
    return json.dumps(data, separators=(",", ":"), sort_keys=True).encode() + b"\n"


ORIGINS = {
    "google": "https://dl.google.com/dl/android/maven2/",
    "central": "https://repo.maven.apache.org/maven2/",
    "jitpack": "https://jitpack.io/",
}
AAPT_FILE = "aapt2-9.5.3-16666295-linux.jar"
CLASSIFIERS = {
    "org/jetbrains/kotlin/kotlin-gradle-plugin/2.2.10/" + KGP: KGP_SHA,
    "org/jetbrains/kotlin/kotlin-gradle-plugin-api/2.2.10/" + KGP_API:
        "9411be7345c4161a97d39796041d3b4c5e9d70cea744404f181199256265bfb5",
    "org/jetbrains/kotlin/kotlin-gradle-plugin-api/2.2.10/" + KGP_API_ALT:
        "9411be7345c4161a97d39796041d3b4c5e9d70cea744404f181199256265bfb5",
    "org/jetbrains/kotlin/fus-statistics-gradle-plugin/2.2.10/fus-statistics-gradle-plugin-2.2.10-gradle813.jar":
        "5b6e2c379cb83f3eed18094f3de5e1e168f71be73f26b6618efcd39cd90324c3",
    "org/jetbrains/kotlin/kotlin-gradle-plugin-model/2.2.10/kotlin-gradle-plugin-model-2.2.10-gradle813.jar":
        "90be3a572be6cee45e5cd65f216d446b26942b0e4c5aa7b6cb8733a79fd5a84c",
    "com/android/tools/build/aapt2/9.5.3-16666295/" + AAPT_FILE:
        "fa1014cb1431622d292ef55ba870e75882ea19987bec541698b912f446a2d08f",
}


def parse(data):
    prior, entries = A["approved"](), {}
    jitpack = {url.removeprefix(ORIGINS["jitpack"]) for _, _, url, alias in O["PROJECT"]["pins"]()
               if alias != "@agp"}
    jitpack.update(path.rsplit(".", 1)[0] + ".pom" for path in tuple(jitpack))
    jitpack.add(EXTRACTOR + ".module")
    prior[EXTRACTOR + ".module"] = EXTRACTOR_PIN
    for line in data.decode("ascii").splitlines():
        pin, length, repo, path = line.split()
        require(repo in ORIGINS and path not in entries and 0 < int(length) <= (128 << 20)
                and re.fullmatch(r"(?:[A-Za-z0-9][A-Za-z0-9_.+-]*/){3,18}[A-Za-z0-9][A-Za-z0-9_.+-]*\.(jar|pom|module|aar)", path)
                and ".." not in path and "SNAPSHOT" not in path and not path.startswith("androidx/media3/")
                and prior.get(path, pin) == pin, "Bad Maven row: " + path)
        artifact, version, name = path.split("/")[-3:]
        require((name.rsplit(".", 1)[0] == artifact + "-" + version and path not in CLASSIFIERS)
                or CLASSIFIERS.get(path) == pin,
                "Unexpected artifact/classifier: " + path)
        require((path in jitpack) == (repo == "jitpack"), "Wrong project source: " + path)
        google = path.startswith(("androidx/", "com/android/", "com/google/testing/platform/",
                                  "com/google/android/material/", "com/google/android/flexbox/"))
        require(google == (repo == "google"), "Wrong Google Maven source: " + path)
        entries[path] = A["check_hash"](pin), int(length), repo
    require(list(entries) == sorted(entries) and (jitpack | CLASSIFIERS.keys()) <= entries.keys(),
            "Unordered or missing project inputs")
    return entries


def layout(seed, output, inventory, fetch=False):
    # Do not let an accidental local substitution become part of an offline proof.
    # The publisher must take the SHA256SUMS digest from this lock, not the output tree.
    require(output == output.resolve() and not output.is_relative_to(ROOT) and not output.exists(),
            "Need a new private output directory outside the checkout")
    if fetch:
        from urllib.request import build_opener
        require(not os.environ.get("FINGMI_CENTRAL_LIMIT"), "Backoff active")
        download = build_opener(A["TV"]["NoRedirect"]()).open
    with TemporaryDirectory(dir=output.parent) as tmp:
        target = Path(tmp) / "verified"
        for path, (pin, size, repo) in inventory.items():
            local = seed / path
            coord = JUPNP["maven_coordinate"](path, repo)
            if coord is not None:
                body = JUPNP["read_checkout"](ROOT, pin, size, coordinate=coord)
                if coord in JUPNP["JAXB_RIGHTS"]:
                    print("JAXB_LOCKED_CHECKOUT MAVEN", path.rsplit("/", 1)[-1], len(body), pin, flush=True)
                if coord == JUPNP["ACTIVATION_COORD"]:
                    print("ACTIVATION_PINNED_CHECKOUT MAVEN", len(body), pin, flush=True)
                if coord == JUPNP["OKHTTP_COORD"]:
                    print("OKHTTP_PINNED_CHECKOUT MAVEN", len(body), pin, flush=True)
                if coord == JUPNP["JUNIVERSALCHARDET_COORD"]:
                    print("JUNIVERSALCHARDET_PINNED_CHECKOUT MAVEN", path.rsplit("/", 1)[-1], len(body), pin, flush=True)
            elif local.exists() or local.is_symlink() or not fetch:
                body = read(local, pin)
            elif (ROOT / "m2" / path).is_file():
                body = read(ROOT / "m2" / path, pin)
            else:
                url = ORIGINS[repo] + path
                # No redirects, fallback, retries or parallel worker. HTTP errors (including 429) abort.
                with download(url, timeout=90) as response:
                    require(response.status == 200 and response.geturl() == url and
                            response.headers.get("Retry-After") is None, "Backoff or unexpected response: " + path)
                    body = O["checked"](response.read(size + 1), pin, path)
            require(len(body) == size, "Unexpected length: " + path)
            dest = target / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as handle:
                handle.write(body)
        listing = manifest({p: x[0] for p, x in inventory.items()})
        (target / "SHA256SUMS").write_bytes(listing)
        target.rename(output)
    return sha(listing)


def toolchain(java, sdk):
    daemon = "gradle/gradle-daemon-jvm.properties"
    read(ROOT / daemon, O["PIN"][daemon])
    result = {}
    info = read(java / "release").decode()
    result["jdk21"] = bool(re.search(r'^JAVA_VERSION="21[."]', info, re.M))
    result["jetbrains"] = bool(re.search(r'^IMPLEMENTOR="JetBrains[^"]*"', info, re.M))
    result["compiler"] = (java / "bin/javac").is_file() and os.access(java / "bin/javac", os.X_OK)
    result["sdk37"] = result["buildTools37"] = result["ndk30"] = False
    if sdk is None:
        return result
    android = sdk / "platforms/android-37.0/android.jar"
    if android.is_file():
        result["sdk37"] = sha(read(android)) == O["FF"]["SDK"]
    tools = sdk / "build-tools/37.0.0"
    checks = runpy.run_path(str(HERE.parent / "fingmi593-verify-mpv-pair.py"))["SDK_PINS"]
    result["buildTools37"] = bool(checks) and all((tools / name).is_file() and
                                                sha(read(tools / name)) == pin for name, pin in checks.items())
    revision = sdk / "ndk/30.0.16248370/source.properties"
    if revision.is_file():
        result["ndk30"] = bool(re.search(r"^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$", read(revision).decode(), re.M))
    return result


def coordinates(key):
    parts = key.split("/")
    return ".".join(parts[:-3]), parts[-3], parts[-2]


def verify_pom(key, data):
    # Some publications inherit their group or version from an exact parent.
    root = ElementTree.fromstring(data)
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    identity = (root.findtext("groupId", root.findtext("parent/groupId")), root.findtext("artifactId"),
                root.findtext("version", root.findtext("parent/version")))
    require(root.tag == "project" and identity == coordinates(key), "Misplaced POM: " + key)


def module_key(key, link):
    # Kotlin multiplatform publishes reciprocal root/platform .module links.
    # Do not follow arbitrary URLs, adopt a sibling version, or cross projects.
    group, module, version = coordinates(key)
    target = link["module"]
    require((link["group"], link["version"]) == (group, version) and target != module
            and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", target)
            and link["url"] == f"../../{target}/{version}/{target}-{version}.module",
            "Foreign module reference: " + key)
    return f"{group.replace('.', '/')}/{target}/{version}/{target}-{version}.module"


def verify_module(key, model):
    owner = model["component"]
    if "url" not in owner:
        require(tuple(owner[field] for field in ("group", "module", "version")) == coordinates(key),
                "Misplaced Gradle metadata: " + key)
    else:
        module_key(key, owner)
    for variant in model["variants"]:
        if "available-at" in variant:
            module_key(key, variant["available-at"])


def aliases(key, model, inventory, resolved):
    base = key.rsplit("/", 1)[0] + "/"
    extractor = key == EXTRACTOR + ".module"
    if extractor:
        require(inventory[key] == (EXTRACTOR_PIN, 4168, "jitpack") and
                [v["name"] for v in model["variants"]] ==
                ["apiElements", "runtimeElements", "sourcesElements", "javadocElements"],
                "Unexpected extractor publication")
    for variant in model["variants"]:
        if extractor:
            attr = variant["attributes"]
            item, = variant["files"]
            name = variant["name"].removesuffix("Elements")
            require(item["name"] == item["url"] == "NewPipeExtractor-v0.26.5.jar",
                    "Unexpected extractor file")
            if name in EXTRACTOR_DOC:
                # JitPack publishes both documentation variants under the same filename as
                # the runtime JAR. Reject any change; they are never binary aliases or inputs.
                require(attr["org.gradle.category"] == "documentation" and
                        attr["org.gradle.docstype"] == name and attr["org.gradle.usage"] == "java-runtime" and
                        (item["size"], item["sha256"]) == EXTRACTOR_DOC[name], "Wrong extractor doc variant")
                continue
            require(attr["org.gradle.category"] == "library" and attr["org.gradle.usage"] == "java-" + name and
                    (item["sha256"], item["size"]) == inventory[EXTRACTOR + ".jar"][:2],
                    "Unexpected extractor binary")
        for item in variant.get("files", []):
            name, url = item["name"], item["url"]
            require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_+.-]*", name), "Bad module alias: " + name)
            # Published Guava variants can point to the companion JRE/Android coordinate
            # without including a hash. Never synthesize an alias for these files.
            if "/" in url:
                group, module, version = coordinates(key)
                number, _, flavor = version.rpartition("-")
                other = {"jre": "android", "android": "jre"}.get(flavor)
                require(group == "com.google.guava" and module == "guava" and other and
                        name == f"guava-{number}-{other}.jar" and url == f"../{number}-{other}/{name}",
                        "Unexpected external variant URL: " + url)
                continue
            require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_+.-]*", url), "Bad artifact URL: " + url)
            path = base + url
            if path not in inventory:
                continue
            actual = inventory[path]
            if "sha256" not in item:
                require(name == url, "No alias without a module digest")
                continue
            require(actual[:2] == (item["sha256"], item["size"]), "Module disagrees with " + path)
            require(resolved.setdefault(base + name, actual) == actual, "Ambiguous module artifact: " + name)


def variant_names(seed, inventory):
    resolved, models = dict(inventory), {}
    for key, (pin, _, _) in inventory.items():
        if key.endswith(".pom"):
            verify_pom(key, read(seed / key, pin))
        elif key.endswith(".module"):
            model = json.loads(read(seed / key, pin))
            verify_module(key, model)
            aliases(key, model, inventory, resolved)
            models[key] = model
    for key, model in models.items():
        if "url" in model["component"]:
            owner = module_key(key, model["component"])
            require(owner in models and any("available-at" in v and module_key(owner, v["available-at"]) == key
                                            for v in models[owner]["variants"]),
                    "Missing reciprocal platform metadata: " + key)
    return resolved


def missing_metadata(seed, inventory):
    # Some Gradle versions fall back to the POM when a published .module is absent.
    # Keep that fallback visible as an unresolved input, even when file resolution succeeded.
    return sorted(key[:-3] + "module" for key, (pin, _, _) in inventory.items()
                  if key.endswith(".pom") and key[:-3] + "module" not in inventory and
                  b"published-with-gradle-metadata" in read(seed / key, pin))


def report_for(report, entries, repository_sha, stock_sha, metadata):
    require(set(report) == GROUPS, "Missing dependency group")
    # The derived UI is an AAR rather than a Maven component. Its three locked external
    # dependencies are declared explicitly by tv-assemble.modules() and must survive selection.
    media = ["androidx.media3:" + n.removesuffix("-1.11.1.aar") + ":1.11.1" for n in stock_sha]
    media += ["org.jetbrains.kotlin:kotlin-stdlib:2.2.10", "androidx.recyclerview:recyclerview:1.3.0",
              "androidx.annotation:annotation:1.6.0"]
    expected = roots(media)["groups"]
    expected["aaptLinux"] = [AAPT.rsplit(":", 1)[0]]
    status, gaps, evidence = {}, set(), {}
    if metadata:
        gaps.add("Advertised Gradle metadata missing")
    for group, result in sorted(report.items()):
        edges = result["edges"]
        unresolved, failures = result["unresolved"], result["failures"]
        files, selected = result["artifacts"], {}
        api_813 = False
        require(all(f in files and type(n) is int and n > 1 for f, n in result["repeated"].items()) and
                len(result["reasons"]) == len(unresolved), "Invalid repeated request or missing failure details")
        require(result["components"] > 0 and edges and files, "Empty graph: " + group)
        direct = [e.split("|")[1] for e in edges + unresolved if e.startswith("root project 'FingMi593OpenCheck'|")]
        require(sorted(direct) == expected[group], "Omitted or changed direct dependency: " + group)
        for row in files:
            gav, name, size, digest = row.split("|")
            # Kotlin FUS requests the 8.13 capability while AGP's own API requests
            # the regular capability of the same component. Verify both physical
            # names and both incoming edges. No other double binding is allowed.
            additional = group == "agpRuntime" and gav == KOTLIN_API and name == KGP_API_ALT
            require((not api_813 if additional else gav not in selected), "Ambiguous artifact for " + gav)
            org, module, version = gav.split(":")
            if org == "androidx.media3":
                require(group.startswith("leanback") and name in stock_sha
                        and stock_sha[name] == digest and name == module + "-1.11.1.aar",
                        "Unexpected Media3 input: " + name)
            else:
                path = "/".join((org.replace(".", "/"), module, version, name))
                require(path in entries and entries[path][:2] == (digest, int(size)), "Unpinned artifact: " + path)
            if additional:
                api_813 = True
            else:
                selected[gav] = name
        if group == "agpRuntime":
            agp_edges = sum(s.startswith(AGP + "|") for s in edges + unresolved)
            require(agp_edges == 39 and selected.get(AGP) == "gradle-9.5.3.jar" and
                    any(s.endswith("|" + AGP + "|runtimeElements") for s in edges), "AGP variant changed")
            fus = "org.jetbrains.kotlin:fus-statistics-gradle-plugin:2.2.10"
            require(api_813 and fus + "|" + KOTLIN_API + "|" + KOTLIN_API + "|gradle813RuntimeElements" in edges and
                    "com.android.tools.build:gradle-api:9.5.3|" + KOTLIN_API + "|" + KOTLIN_API +
                    "|runtimeElementsWithFixedAttribute" in edges,
                    "Missing Kotlin API capability or requester")
            for artifact, jar, variant in (
                    (KOTLIN, KGP, "gradle813RuntimeElements"),
                    (KOTLIN_API, KGP_API, "runtimeElementsWithFixedAttribute"),
                    (fus, "fus-statistics-gradle-plugin-2.2.10-gradle813.jar", "gradle813RuntimeElements"),
                    ("org.jetbrains.kotlin:kotlin-gradle-plugin-model:2.2.10", "kotlin-gradle-plugin-model-2.2.10.jar",
                     "runtimeElementsWithFixedAttribute")):
                if artifact in selected:
                    require(selected[artifact] == jar and
                            any(s.endswith("|" + artifact + "|" + variant) for s in edges),
                            "Wrong Kotlin Gradle variant: " + artifact)
                else:
                    gaps.add(artifact + " " + variant + " not proven")
        if group == "aaptLinux":
            require(selected.get(AAPT.rsplit(":", 1)[0]) == AAPT_FILE, "Missing Linux AAPT2")
        if group.startswith("leanback"):
            require({f for f in selected.values() if f in stock_sha} == set(stock_sha),
                    "Incomplete Media3 inputs")
            extractor = "com.github.TeamNewPipe:NewPipeExtractor:v0.26.5"
            usage = "apiElements" if group == "leanbackCompile" else "runtimeElements"
            require(selected.get(extractor) == "NewPipeExtractor-v0.26.5.jar" and
                    any(e.endswith("|" + extractor + "|" + usage) for e in edges) and
                    all(e.endswith("|" + usage) for e in edges if e.split("|")[2] == extractor),
                    "Wrong extractor binary or variant: " + group)
            variant = "androidApiElements-published" if group == "leanbackCompile" else "androidRuntimeElements-published"
            # java-base alone can select a desktop JAR in place of the Android AAR.
            # Check both the logical variant and the real selected platform component.
            graphics = "androidx.graphics:graphics-shapes"
            flavor = "releaseApiElements-published" if group == "leanbackCompile" else "releaseRuntimeElements-published"
            require(not any(graphics + "-desktop:" in e for e in edges + unresolved) and
                    any(e.endswith("|" + graphics + ":1.0.1|" + flavor) for e in edges),
                    "Missing or non-Android graphics-shapes variant: " + group)
            require(selected.get(graphics + "-android:1.0.1", "").endswith(".aar"),
                    "Missing graphics-shapes Android artifact: " + group)
            if not any(e.endswith("|androidx.room:room-runtime:2.8.5|" + variant) for e in edges):
                gaps.add(group + ": Android Room variant not proven")
        if unresolved or failures:
            gaps.add(group + ": unresolved dependencies or files")
        status[group] = {"direct": len(direct),
                         "unresolvedDirect": sum(e.startswith("root project 'FingMi593OpenCheck'|") for e in unresolved),
                         "components": result["components"], "files": len(files), "edges": len(edges),
                         "unresolved": len(unresolved), "failures": len(failures), "sha256": sha(encode(result))}
        evidence[group] = result
    return {"inventory": repository_sha, "scope": "offline-projection-only", "gaps": sorted(gaps),
            "status": status, "missingMetadata": metadata, "graphs": evidence}


def run(args):
    require(not args.report.resolve().is_relative_to(ROOT) and not args.report.exists() and
            not args.report.resolve().is_relative_to(args.output.resolve()), "Need a new external report path")
    inventory = parse(read(HERE / "assemble-maven.lock", LOCK))
    pin = layout(args.seed.absolute(), args.output.absolute(), inventory, args.fetch)
    print("MAVEN_INPUTS", len(inventory), "SHA256SUMS", pin, flush=True)
    java = args.java.resolve(strict=True)
    sdk = args.sdk.resolve(strict=True) if args.sdk else None
    env = toolchain(java, sdk)
    print("ASSEMBLE_TOOLCHAIN", json.dumps(env, sort_keys=True), flush=True)
    jars = {}
    for directory, keys in [(args.google, A["TV"]["STANDARD"]), (args.extras, A["TV"]["EXTRA"])]:
        jars.update({key: read(directory.absolute() / (key + ".aar")) for key in keys})
    media = {"media3-" + name + "-1.11.1.aar": sha(data) for name, data in jars.items() if name != "ui"}
    # Check coordinates and aliases before any metadata is presented to Gradle.
    variants = variant_names(args.output.absolute(), inventory)
    with TemporaryDirectory(prefix="open593-graph-") as scratch:
        work = Path(scratch).resolve()
        require(not work.is_relative_to(ROOT), "Keep output outside checkout")
        actual = projection(work, args.output.absolute(), pin, args.gradle.absolute(),
                            args.modules.absolute(), jars, java)
    detail = report_for(actual, variants, pin, media,
                        missing_metadata(args.output.absolute(), inventory))
    with args.report.open("xb") as f:
        f.write(encode(detail))
    print("MAVEN_PROJECTION", sha(encode(detail)), json.dumps(detail["status"], sort_keys=True))
    if detail["gaps"] or not all(env.values()):
        raise SystemExit("BLOCKED: " + "; ".join(detail["gaps"] + [k for k, ok in env.items() if not ok]))
    print("DATA_ONLY: no AGP execution, compile, APK or signing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("seed", "output", "report", "gradle", "modules", "google", "extras", "java"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--sdk", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Fill missing pinned files from exact repository origins")
    run(parser.parse_args())
