"""One isolated, test-only TV APK pair for a local AVD. No publishing or signing inputs."""
import argparse
from hashlib import sha512
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import time
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import build_opener

HERE = Path(__file__).resolve().parent


def module(name):
    return runpy.run_path(str(HERE / ("tv-" + name + ".py")))


M = module("maven")
A, O = M["A"], M["O"]
R, S, N = module("rtmp"), module("sardine"), module("nanojson")
require, read, sha = A["require"], A["read"], A["sha"]
MIRROR = "84baedad35b5308d4dfa5c95de46d4e508835bbebaecd1c8ccda63d403056685"
JBR = ("690fbea6224aeb57478f98ad56671fdbb6e927b3513555e78088f276552c554f"
       "e672705e9c6da4a65ed8279846f42e0756bae539d8282bee01f78d2fd68f846a")
JBR_URL = "https://cache-redirector.jetbrains.com/intellij-jbr/jbrsdk-21.0.11-linux-x64-b1163.125.tar.gz"
GRADLE_URL = "https://services.gradle.org/distributions/gradle-9.7.1-bin.zip"
REBUILT = {
    "com.github.mcxinyu:LibRtmp-Client-for-Android:v3.2.0.m2": "com.fingmi593.source:rtmp-client:3.2.0.m2-f0f713a",
    S["ORIGINAL"]: S["LOCAL"],
    N["REQUEST"]: N["LOCAL"],
}
DIALOG = "com/fongmi/android/tv/ui/dialog/"
PHONE = {("L" + name + ";").encode() for name in
         (DIALOG + "TvPhoneInput", DIALOG + "PhonePage", DIALOG + "PhoneTransfer",
          "com/fingmi593/policy/PhoneDraft", "com/fingmi593/tv/TvXraySettings")}


def inventory():
    rows = M["parse"](read(HERE / "assemble-maven.lock", M["LOCK"]))
    require(sha(M["manifest"]({k: v[0] for k, v in rows.items()})) == MIRROR, "Maven inventory changed")
    return rows


def download(url, path, pin):
    # A publisher redirect is needed for the two distribution archives only.
    opener = build_opener() if url in (JBR_URL, GRADLE_URL) else build_opener(A["TV"]["NoRedirect"]())
    digest = sha512 if len(pin) == 128 else None
    with opener.open(url, timeout=120) as response:
        require(response.status == 200 and response.geturl().startswith("https://")
                and response.headers.get("Retry-After") is None, "Unexpected publisher response: " + path.name)
        data = response.read((384 << 20) + 1)
    require((digest(data).hexdigest() if digest else sha(data)) == pin, "Different publisher bytes: " + path.name)
    with path.open("xb") as out:
        out.write(data)


def prepare(root, sdk):
    # All three already-locked public source trees are verified before any fetch.
    locked_sources = runpy.run_path(str(HERE / "tv-ci-derived-sources.py"))["checkout"]()
    root.mkdir(mode=0o700)
    tmp = root.parent
    pkg = root / "jbr.tar.gz"
    download(JBR_URL, pkg, JBR)
    with tarfile.open(pkg, "r:gz") as tar:
        tar.extractall(root / "runtime", filter="data")
    pkg.unlink()
    java, = (root / "runtime").iterdir()
    java.rename(root / "jbr")
    toolchain = M["toolchain"](root / "jbr", sdk)
    require(all(toolchain.values()), "Wrong SDK, NDK or JBR: " + str(toolchain))
    download(GRADLE_URL, root / "gradle.zip", A["GRADLE"])
    for row in read(HERE / "app-media-modules.lock", A["MODS"]).decode().splitlines():
        pin, name, url = row.split()
        download(url, root / (name + "-1.11.1.module"), pin)
    # Same-job compiler inputs are content-addressed seeds only; layout() verifies
    # both size and digest, and the 835-file Maven inventory remains unchanged.
    seed, m2 = root / "seed", root / "m2"
    reuse = {sha(read(p)): p for p in (tmp / "tv-compiler-inputs").iterdir() if p.is_file()}
    rows = inventory()
    count = 0
    for key, (pin, _, _) in rows.items():
        if pin in reuse:
            dest = seed / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(reuse[pin], dest)
            count += 1
    print("TV_TEST_INPUTS", len(rows), "reused", count)
    require(M["layout"](seed, m2, rows, fetch=True) == MIRROR and not M["missing_metadata"](m2, rows),
            "Incomplete Maven input")
    M["variant_names"](m2, rows)
    print("TV_TEST_MAVEN", MIRROR)
    R["rebuild"](root / "rtmp", locked_sources["rtmp"], sdk=sdk)
    S["rebuild"](root / "sardine", locked_sources["sardine"], sdk, m2)
    N["build"](m2, locked_sources["nanojson"], locked_sources["nanojson_license"], root / "nanojson")
    print("TV_TEST_DERIVED", {n: receipt(root / n)["sha256"] for n in ("rtmp", "sardine", "nanojson")})


def receipt(folder):
    return json.loads(read(folder / "receipt.json"))


def derived(root, dest):
    # Only add separate, explicitly named, source-built modules. Never install a
    # rebuild into the vendor repository or accept an original GAV as equivalent.
    for name, recipe in (("rtmp", R), ("sardine", S)):
        folder = root / name
        meta = receipt(folder)
        require((meta["commit"], meta["module"], meta["lock"], meta["pom"]) ==
                (recipe["COMMIT"], recipe["PREFIX"], recipe["LOCK"], sha(recipe["POM"])), "Wrong " + name)
        target = dest / recipe["PREFIX"]
        target.mkdir(parents=True)
        for suffix, key in ((".aar", "sha256"), (".pom", "pom")):
            filename = recipe["ID"] + suffix
            (target / filename).write_bytes(read(folder / filename, meta[key]))
    meta = receipt(root / "nanojson")
    require((meta["local"], meta["revision"], meta["lockSha256"], meta["extractorJarSha256"]) ==
            (N["LOCAL"], N["REV"], N["LOCK"], N["CONSUMER"]), "Wrong NanoJSON")
    group, lib, version = N["LOCAL"].split(":")
    target = dest / group.replace(".", "/") / lib / version
    target.mkdir(parents=True)
    (target / N["JAR"]).write_bytes(read(root / "nanojson" / N["JAR"], meta["sha256"]))
    (target / N["JAR"]).with_suffix(".pom").write_text(
        '<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>'
        f"<groupId>{group}</groupId><artifactId>{lib}</artifactId><version>{version}</version>"
        "<packaging>jar</packaging></project>\n")
    rtmp = receipt(root / "rtmp")["jni"]
    require(rtmp.keys() == A["ABIS"].keys(), "Incomplete RTMP pair")
    return {(abi, R["SO"]): pin for abi, pin in rtmp.items()}


def settings():
    marker = 'url = uri("media")'
    require(A["SETTINGS"].count(marker) == 1, "Changed dependency repositories")
    return A["SETTINGS"].replace(marker, '''url = uri("derived")
            content { includeGroup("com.fingmi593.source") }
        }
        maven {
            url = uri("media")''')


def plugins():
    lines = "\n".join(f"            substitute(module('{request}')).using(module('{local}'))"
                      for request, local in REBUILT.items())
    return A["PLUGINS"] + """allprojects {
    configurations.configureEach {
        resolutionStrategy.dependencySubstitution {
""" + lines + """
        }
    }
}
"""


def path_for(coord):
    group, lib, version = coord.split(":")
    return "/".join((group.replace(".", "/"), lib, version))


def selection(selected, stock):
    expected = {"androidx/media3/media3-" + key + "/1.11.1" for key in stock if key != "ui"}
    require({x for x in selected if x.startswith("androidx/media3/")} == expected, "Media runtime drift")
    require({x for x in selected if x.startswith("com/fingmi593/source/")} ==
            {path_for(v) for v in REBUILT.values()} and not selected.intersection(map(path_for, REBUILT)),
            "Wrong source-build selection")



# The app and library resolve independently. Obtain actual App selections in a
# separate Gradle invocation, not a cross-project read during configuration.
EXPORT = """
tasks.register('exportTvVersions') {
    doLast {
        ['Compile', 'Runtime'].each { role ->
            def config = configurations.getByName('leanbackDebug' + role + 'Classpath')
            def graph = config.incoming.resolutionResult
            def unresolved = graph.allDependencies.findAll {
                it instanceof org.gradle.api.artifacts.result.UnresolvedDependencyResult
            }
            if (unresolved) throw new GradleException("Unresolved App " + role + ": " + unresolved*.requested)
            def coordinates = graph.allComponents*.id.findAll {
                it instanceof org.gradle.api.artifacts.component.ModuleComponentIdentifier
            }.collect { it.group + ':' + it.module + ':' + it.version }.sort()
            file('selected-' + role + '.txt').text = coordinates.join('\\n') + '\\n'
        }
    }
}
"""


def catvod_alignment(project):
    body = ["project(':catvod') {", "    configurations.configureEach {"]
    for role in ("Compile", "Runtime"):
        rows = read(project / "app" / ("selected-" + role + ".txt")).decode().splitlines()
        by_name = {}
        for row in rows:
            require(re.fullmatch(r"[\w.-]+:[\w.-]+:[\w.+-]+", row, re.ASCII), "Invalid App module")
            name, version = row.rsplit(":", 1)
            require(name not in by_name and not name.startswith("com.android.support:"), "Conflicting App variant")
            by_name[name] = version
        require({"org.jetbrains.kotlin:kotlin-stdlib", "androidx.appcompat:appcompat", "androidx.core:core",
                 "androidx.activity:activity-ktx", "androidx.fragment:fragment-ktx", "androidx.recyclerview:recyclerview"}
                <= by_name.keys(), "Missing TV classpath selections")
        body += [f"        if (name == 'debug{role}Classpath') {{",
                 "            exclude group: 'stax', module: 'stax-api'",
                 "            exclude group: 'xpp3', module: 'xpp3'",
                 "            exclude group: 'com.android.support'",
                 "            resolutionStrategy.force(" + ", ".join("'" + item + "'" for item in rows) + ")",
                 "        }"]
    return "\n".join(body + ["    }", "}", ""])


def sign_pair(project, work, gate, pins, output, *, media=False, hls_only=False, xray_probe=False,
              p10_test_companion=False, stock_only=False, l05_helper=False, p06_helper=False,
              l05_unsigned=None,p06_unsigned=None,p05_helper=False,p05_unsigned=None,p08_helper=False,p08_unsigned=None,p07_helper=False,p07_unsigned=None,p09_unsigned=None):
    require(sum((bool(l05_helper),bool(p06_helper),bool(p05_helper),bool(p08_helper),bool(p07_helper)))<=1,"TEST_HELPER_SELECTION_CONFLICT")
    if p09_unsigned is not None:
        require(media and not (hls_only or xray_probe or p10_test_companion or stock_only or l05_helper or
                               p06_helper or p05_helper or p08_helper or p07_helper)
                and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and module("ci-lane")["tv_p09_management"](A["ROOT"]), "P09_MGMT_SIGN_SCOPE")
    require(not stock_only or (media and not hls_only and not xray_probe and not p10_test_companion),
            "L04_SIGN_SCOPE")
    if l05_helper:
        require(media and not (hls_only or xray_probe or p10_test_companion or stock_only)
                and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and (module("ci-lane")["tv_live_channel_journey"](A["ROOT"])
                     or module("ci-lane")["tv_live_channel_tail"](A["ROOT"])
                     or module("ci-lane")["tv_live_channel_keep"](A["ROOT"])), "L05_SIGN_SCOPE")
    if p06_helper:
        require(media and not (hls_only or xray_probe or p10_test_companion or stock_only)
                and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and module("ci-lane")["tv_exo_audio_focus"](A["ROOT"]), "P06_SIGN_SCOPE")
    if p05_helper:
        require(media and not (hls_only or xray_probe or p10_test_companion or stock_only)
                and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and (module("ci-lane")["tv_p05_owned_visual"](A["ROOT"]) or module("ci-lane")["tv_p05_aspect"](A["ROOT"])
                     or module("ci-lane")["tv_p05_aspect_exit"](A["ROOT"])
                     or module("ci-lane")["tv_p06_audio_pack"](A["ROOT"])
                     or module("ci-lane")["tv_a05_edit_return"](A["ROOT"])
                     or module("ci-lane")["tv_v04_vod_lines"](A["ROOT"])), "P05_SIGN_SCOPE")
    if p07_helper:
        require(media and not (hls_only or xray_probe or p10_test_companion or stock_only)
                and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and module("ci-lane")["tv_focused_timebar"](A["ROOT"]), "P07_TIMEBAR_SIGN_SCOPE")
    if p08_helper:
        require(media and not (hls_only or xray_probe or p10_test_companion or stock_only)
                and os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and module("ci-lane")["tv_dual_subtitles"](A["ROOT"]), "P08_DUAL_SIGN_SCOPE")
    if p10_test_companion:
        require(not media and not hls_only and not xray_probe and os.environ.get("GITHUB_ACTIONS")=="true"
                and os.environ.get("GITHUB_RUN_ATTEMPT")=="1", "P10_SYNTHETIC_PACKAGE_SCOPE")
    unsigned = A["apks"](project, gate, pins)
    print("TV_TEST_UNSIGNED", json.dumps(unsigned, sort_keys=True))
    stage = work / "pair"
    stage.mkdir(mode=0o700)
    signed = {}
    sdk = gate.tools.parents[1]
    helper_tool = (runpy.run_path(str(HERE/"p06-audio-focus/build_helper.py")) if p06_helper else
                   runpy.run_path(str(HERE/"l05-channel/build_helper.py")) if l05_helper else
                   None if stock_only else module("ci-media-helper"))
    helper_unsigned = None
    helper_name="media-helper"
    require(not xray_probe or (not media and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"),"XRAY_CALL_PROBE_SCOPE")
    if xray_probe:
        helper_name="bridge-call-helper"
        helper_tool=runpy.run_path(str(HERE.parent / "xray-android-repro/call-probe/probe-apk.py"))
        helper_unsigned=helper_tool["build"](gate,sdk,work)
    if l05_helper:
        require(l05_unsigned == work/"l05-helper"/"aligned.apk" and l05_unsigned.is_file(),
                "L05_SIGN_HELPER_UNAVAILABLE")
        helper_unsigned=l05_unsigned
    if p06_helper:
        require(p06_unsigned == work/"p06-helper"/"aligned.apk" and p06_unsigned.is_file(),
                "P06_SIGN_HELPER_UNAVAILABLE")
        helper_unsigned=p06_unsigned
    if p05_helper:
        require(p05_unsigned == work/"helper"/"aligned.apk" and p05_unsigned.is_file() and not p05_unsigned.is_symlink(),
                "P05_SIGN_HELPER_UNAVAILABLE")
        helper_unsigned=p05_unsigned
    if p08_helper:
        require(p08_unsigned == work/"helper"/"aligned.apk" and p08_unsigned.is_file() and not p08_unsigned.is_symlink(),
                "P08_DUAL_SIGN_INPUT_UNAVAILABLE")
        helper_unsigned=p08_unsigned
    if p07_helper:
        require(p07_unsigned == work/"helper"/"aligned.apk" and p07_unsigned.is_file() and not p07_unsigned.is_symlink(),
                "P07_TIMEBAR_SIGN_INPUT_UNAVAILABLE")
        helper_unsigned=p07_unsigned
    if not xray_probe and not hls_only and not stock_only and not (l05_helper or p06_helper or p05_helper or p08_helper or p07_helper):
        held=media and (module("ci-lane")["tv_home_history_view"](A["ROOT"])
                        or module("ci-lane")["tv_a04_single_delete"](A["ROOT"]))
        try:
            if held:
                require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
                        and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","A04_HELD_BUILD_SCOPE")
                selected=runpy.run_path(str(HERE/"a04-home/held-project.py"))
                helper_unsigned=selected["build"](gate,sdk,work,builder=HERE/"tv-ci-media-helper.py",
                    source=HERE/"media-proof-helper",scope=selected["SCOPE"])
                print("A04_HELD_UNSIGNED_VERIFIED",flush=True)
            else:
                helper_unsigned = helper_tool["build"](gate, sdk, work)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            if held:
                approved={"A04_HELD_BUILD_SCOPE","A04_HELD_SOURCE_LEAF","A04_HELD_WHOLE_PIN",
                          "A04_HELD_PROJECTION_ANCHOR","A04_HELD_PROJECTION_SCOPE","A04_HELD_OUTSIDE_PROJECTION",
                          "A04_HELD_SOURCE_TREE","A04_HELD_BUILDER_PIN","A04_HELD_BUILDER_ANCHOR",
                          "A04_HELD_SIZE_CAP","A04_HELD_DEX_UNWITNESSED"}
                code=str(exc) if isinstance(exc,ValueError) else None
                raise SystemExit(code if code in approved else "A04_HELD_HELPER_BUILD_UNAVAILABLE") from None
            print("TV_SYNTHETIC_UI_HELPER NOT_RUN")
    if p10_test_companion:
        require(helper_unsigned is not None, "P10_UI_HELPER_UNAVAILABLE")
    with TemporaryDirectory(dir=work) as keys:
        k = Path(keys)
        # A fresh, single-test signer, never read from or written to existing keystores.
        def openssl(*args):
            subprocess.run(["/usr/bin/openssl", *args], cwd=k, env={"PATH": "/usr/bin:/bin"},
                           check=True, capture_output=True, timeout=45)
        openssl("req", "-new", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                "-outform", "DER", "-subj", "/CN=Ephemeral TV test/", "-keyout", "key.pem", "-out", "cert.der")
        openssl("pkcs8", "-topk8", "-nocrypt", "-in", "key.pem", "-outform", "DER", "-out", "key.pk8")
        cert = sha(read(k / "cert.der"))
        for source in (project / "app/build/outputs/apk").rglob("*.apk"):
            original = read(source)
            contents = O["archive"](original)
            abi = A["split"](contents, pins)
            require(sha(original) == unsigned[abi], "APK changed before test signing")
            classes = {t for key, data in contents.items() if key.endswith(".dex") for t in A["dex_types"](data)}
            require(PHONE <= classes, "Missing phone, policy or TV editor")
            if media and abi != "arm64-v8a":
                continue
            target = stage / (abi + ".apk")
            gate.call("Throwaway Android test signature", gate.java, "-jar", gate.tools / "lib/apksigner.jar",
                      "sign", "--key", k / "key.pk8", "--cert", k / "cert.der",
                      "--v1-signing-enabled", "false", "--v2-signing-enabled", "true",
                      "--v3-signing-enabled", "false", "--v4-signing-enabled", "false",
                      "--out", target, source)
            gate.verify_signature(target, cert)
            gate.verify_alignment(target)
            gate.read_manifest(target, "com.fongmi.android.tv", abi, 593, "5.9.3", True)
            data = read(target)
            require(O["archive"](data) == contents, "Signature changed payload")
            if media or p10_test_companion:
                target.chmod(0o600)
            signed[abi] = sha(data)
            print("TV_TEST_SIGNED", abi, len(data), signed[abi], "native", sum(a == abi for a, _ in pins),
                  "v2 verified, disposable key, no release")
        if helper_unsigned is not None:
            helper = stage / (helper_name+".apk")
            gate.call("Sign synthetic track helper with the one-run key", gate.java, "-jar", gate.tools/"lib/apksigner.jar",
                      "sign","--key",k/"key.pk8","--cert",k/"cert.der",
                      "--v1-signing-enabled","false","--v2-signing-enabled","true",
                      "--v3-signing-enabled","false","--v4-signing-enabled","false","--out",helper,helper_unsigned)
            gate.verify_signature(helper,cert)
            gate.verify_alignment(helper)
            blob=read(helper)
            if not xray_probe:
                require(0<len(blob)<=helper_tool["MAX_HELPER"],
                        "Synthetic UI helper exceeds its fixed size limit")
            require(O["archive"](blob)==O["archive"](read(helper_unsigned)) and
                    0<len(blob)<=helper_tool["MAX_APK" if xray_probe else "MAX_HELPER"],"Synthetic helper changed when signing")
            helper.chmod(0o600)
        expected_files = {abi + ".apk" for abi in (("arm64-v8a",) if media else A["ABIS"])}
        if helper_unsigned is not None:
            expected_files.add(helper_name+".apk")
        require({p.name for p in stage.iterdir()} == expected_files, "Wrong test pair")
        require(not os.path.lexists(output), "Previous test pair present")
        # Bind the later install to this exact tested, signed pair. Never export the APKs or this file.
        ci_id = (runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-receipt.py")))["identity"](os.environ)
                 if os.environ.get("GITHUB_ACTIONS") == "true" else None)
        with os.fdopen(os.open(stage / "signed-pair.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump({"identity": ci_id, "sha256": signed}, f, sort_keys=True, separators=(",", ":"))
        if helper_unsigned is not None:
            with os.fdopen(os.open(stage/(helper_name+".json"),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w") as f:
                json.dump(dict(identity=ci_id,size=len(blob),sha256=sha(blob)),f,sort_keys=True,separators=(",",":"))
            print("TV_XRAY_CALL_HELPER" if xray_probe else "TV_SYNTHETIC_UI_HELPER", "SIGNED_V2_ALIGNED",len(blob))
        if p10_test_companion:
            signer_ci=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
            companion=runpy.run_path(str(HERE/"p10-external/staging.py"))
            _, stock_sha, _=companion["prepare"](signer_ci,gate,bundle=stage/"p10-companion",
                                                pair=stage,who=ci_id,key=k/"key.pk8",cert=k/"cert.der")
            require(stock_sha==signed["arm64-v8a"],"P10_STOCK_APK_IDENTITY")
            print("P10_SYNTHETIC_PACKAGE_STAGED")
        if p09_unsigned is not None:
            require(helper_unsigned is not None and ci_id is not None and output.name=="pair" and
                    output.parent.name=="tv-local-sources-work","P09_MGMT_STAGE_SIGN_SCOPE")
            ci=module("ci-receipt")
            module("ci-local-sources-stage")["own"](ci,output.parent,ci_id)
            cm=runpy.run_path(str(HERE/"p09-management/hosted.py"))
            cm["stage"](ci,gate,work,output.parent,ci_id,signed["arm64-v8a"],k/"key.pk8",k/"cert.der",cert,p09_unsigned)
            print("P09_MGMT_COMPANION_SIGNED_V2_VERIFIED")
    stage.rename(output)


def assemble(root, sdk, *, media=False, hls_only=False, xray_probe=False, p10_test_companion=False, local_sources=False, live_import=False):
    tmp = root.parent
    java = root / "jbr"
    require(all(M["toolchain"](java, sdk).values()), "Toolchain changed")
    verifier = runpy.run_path(str(HERE.parent / "fingmi593-verify-mpv-pair.py"))
    gate = verifier["Sdk"](sdk / "build-tools/37.0.0", java / "bin/java")
    pin, = re.findall(r"^OPEN_TV_UNSIGNED_INPUT_SHA256 ([0-9a-f]{64})$", read(root / "attribution").decode(), re.M)
    scratch = tmp
    require(not hls_only or media, "HLS requires the media signing lane")
    require(not (local_sources and live_import), "L04_SIGN_SCOPE")
    l05_helper=local_sources and (module("ci-lane")["tv_live_channel_journey"](A["ROOT"])
                                  or module("ci-lane")["tv_live_channel_tail"](A["ROOT"])
                                  or module("ci-lane")["tv_live_channel_keep"](A["ROOT"]))
    p06_helper=local_sources and module("ci-lane")["tv_exo_audio_focus"](A["ROOT"])
    p09_management=local_sources and module("ci-lane")["tv_p09_management"](A["ROOT"])
    v04_lines=local_sources and module("ci-lane")["tv_v04_vod_lines"](A["ROOT"])
    p05_aspect_exit=local_sources and module("ci-lane")["tv_p05_aspect_exit"](A["ROOT"])
    p06_track_pick=local_sources and module("ci-lane")["tv_p06_audio_pack"](A["ROOT"])
    p06_view_proof=p06_track_pick and module("ci-lane")["tv_p06_view_audio"](A["ROOT"])
    a05_edit_return=local_sources and module("ci-lane")["tv_a05_edit_return"](A["ROOT"])
    p05_aspect=local_sources and module("ci-lane")["tv_p05_aspect"](A["ROOT"])
    p03_render=local_sources and module("ci-lane")["tv_p03_render_switch"](A["ROOT"])
    p05_helper=local_sources and (module("ci-lane")["tv_p05_owned_visual"](A["ROOT"]) or p05_aspect or p05_aspect_exit or p06_track_pick or v04_lines or a05_edit_return or p03_render)
    p08_helper=local_sources and module("ci-lane")["tv_dual_subtitles"](A["ROOT"])
    p07_helper=local_sources and module("ci-lane")["tv_focused_timebar"](A["ROOT"])
    require(sum((bool(l05_helper),bool(p06_helper),bool(p05_helper),bool(p08_helper),bool(p07_helper)))<=1,"TEST_HELPER_SELECTION_CONFLICT")
    if local_sources or live_import:
        require(media and not hls_only and not xray_probe and not p10_test_companion
                and os.environ.get("GITHUB_ACTIONS")=="true"
                and os.environ.get("GITHUB_JOB")=="android-test"
                and (module("ci-lane")["tv_stock_only_pack"](A["ROOT"]) if live_import else
                     module("ci-lane")["tv_stock_with_helper_pack"](A["ROOT"])), "L04_SIGN_SCOPE")
        ci=module("ci-receipt")
        who=ci["identity"](os.environ)
        scratch=module("ci-local-sources-stage")["scratch"](ci,tmp,who)
    elif media:
        require(os.environ.get("GITHUB_RUN_ATTEMPT") == "1", "Media requires the first attempt")
        # An interrupted signer can leave its nested TemporaryDirectory behind.
        # Both paths are owned and scrubbed by the matching media runner job.
        scratch = tmp / ("tv-hls-work" if hls_only else "tv-media-work")
        scratch.mkdir(mode=0o700)
    if p10_test_companion:
        require(not media and not hls_only and not xray_probe and os.environ.get("GITHUB_ACTIONS")=="true",
                "P10_SYNTHETIC_PACKAGE_SCOPE")
        who=module("ci-receipt")["identity"](os.environ)
        companion=runpy.run_path(str(HERE/"p10-external/staging.py"))
        scratch=companion["scratch"](module("ci-receipt"),tmp,who)
    with TemporaryDirectory(dir=scratch) as folder:
        work = Path(folder)
        l05_unsigned=None
        if l05_helper:
            require(who["attempt"]=="1", "L05_SIGN_SCOPE")
            try:
                l05_unsigned=runpy.run_path(str(HERE/"l05-channel/build_helper.py"))["build"](gate,sdk,work)
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                code=str(exc)
                # Keep diagnostics finite and local; no raw compiler/paths.
                if not re.fullmatch(r"L05_HELPER_[A-Z0-9_]{1,44}",code):
                    code="L05_HELPER_BUILD_UNCLASSIFIED"
                raise SystemExit(code) from None
            print("L05_HELPER_UNSIGNED_VERIFIED",flush=True)
        p06_unsigned=None
        if p06_helper:
            require(who["attempt"]=="1", "P06_SIGN_SCOPE")
            try:
                p06_unsigned=runpy.run_path(str(HERE/"p06-audio-focus/build_helper.py"))["build"](gate,sdk,work)
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                code=str(exc)
                # Keep diagnostics finite and local; no raw compiler/paths.
                if not re.fullmatch(r"P06_HELPER_[A-Z0-9_]{1,44}",code):
                    code="P06_HELPER_BUILD_UNCLASSIFIED"
                raise SystemExit(code) from None
            print("P06_HELPER_UNSIGNED_VERIFIED",flush=True)
        p09_unsigned=None
        if p09_management:
            require(who["attempt"]=="1","P09_MGMT_SIGN_SCOPE")
            try:
                comments=runpy.run_path(str(HERE/"p09-management/companion.py"))
                p09_unsigned=comments["build"](gate,sdk,work,deadline=time.monotonic()+110.)
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                code=str(exc)
                raise SystemExit(code if re.fullmatch(r"P09_MGMT_HELPER_[A-Z0-9_]{1,63}",code)
                                 else "P09_MGMT_HELPER_BUILD_UNCLASSIFIED") from None
            print("P09_MGMT_COMPANION_UNSIGNED_VERIFIED")
        p05_unsigned=None
        if p05_helper:
            require(who["attempt"]=="1", "P05_SIGN_SCOPE")
            try:
                if v04_lines:
                    v04=runpy.run_path(str(HERE/"v04-vod-lines/project-helper.py"))
                    p05_unsigned=v04["build"](gate,sdk,work,base=HERE,scope=v04["SCOPE"])
                elif a05_edit_return:
                    editor=runpy.run_path(str(HERE/"a05-edit-rollback/project-held.py"))
                    p05_unsigned=editor["build"](gate,sdk,work,base=HERE,builder=HERE/"tv-ci-media-helper.py",
                                                  source=HERE/"media-proof-helper",scope=editor["SCOPE"])
                elif p06_track_pick:
                    audio=runpy.run_path(str(HERE/"p06-track-pick/project_audio.py"))
                    scope=audio["VIEW_SCOPE"] if p06_view_proof else audio["SCOPE"]
                    p05_unsigned=audio["build"](gate,sdk,work,base=HERE,builder=HERE/"tv-ci-media-helper.py",
                                               source=HERE/"media-proof-helper",scope=scope)
                elif p03_render:
                    render=runpy.run_path(str(HERE/"p03-render-switch/project-helper.py"))
                    p05_unsigned=render["build"](gate,sdk,work,base=HERE,scope=render["SCOPE"])
                elif p05_aspect_exit:
                    tail=runpy.run_path(str(HERE/"p05-aspect-exit/project_tail.py"))
                    p05_unsigned=tail["build"](gate,sdk,work,base=HERE,builder=HERE/"tv-ci-media-helper.py",
                                              source=HERE/"media-proof-helper",scope=tail["SCOPE"])
                else:
                    p05=runpy.run_path(str(HERE/("p05-tv-aspect/project-scale.py" if p05_aspect else "p05-visual/project.py")))
                    p05_unsigned=p05["build"](gate,sdk,work,builder=HERE/"tv-ci-media-helper.py",
                                             source=HERE/"media-proof-helper",scope=p05["SCOPE"])
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                code=str(exc)
                if p06_view_proof and code=="Synthetic UI helper exceeds its fixed size limit":
                    code="P06_VIEW_HELPER_FIXED_LIMIT_REFUSED"
                elif p06_view_proof and code in {"P06_COMPACT_PANEL_PIN","P06_COMPACT_GRAFT",
                                                "P06_COMPACT_DEX_SCOPE","P06_SELECT_DEX_MARKERS"}:
                    pass
                elif not re.fullmatch(r"(?:P05|V04|A05_EDIT_HELPER|P03_RENDER_HELPER)_[A-Z0-9_]{1,68}",code):
                    code="P05_HELPER_BUILD_UNCLASSIFIED"
                raise SystemExit(code) from None
            print("V04_HELPER_UNSIGNED_VERIFIED" if v04_lines else "A05_EDIT_HELPER_UNSIGNED_VERIFIED" if a05_edit_return else "P06_TRACK_PICK_HELPER_UNSIGNED_VERIFIED" if p06_track_pick else "P03_RENDER_HELPER_UNSIGNED_VERIFIED" if p03_render else "P05_HELPER_UNSIGNED_VERIFIED",flush=True)
        p08_unsigned=None
        if p08_helper:
            require(who["attempt"]=="1", "P08_DUAL_SIGN_SCOPE")
            try:
                dual=runpy.run_path(str(HERE/"p08-dual/project-dual-optical.py"))
                p08_unsigned=dual["build"](gate,sdk,work,builder=HERE/"tv-ci-media-helper.py",
                                           source=HERE/"media-proof-helper",scope=dual["STOCK_SCOPE"])
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                code=str(exc)
                if code not in {"DUAL_UNSIGNED_BUILD_SCOPE","DUAL_UNSIGNED_BUILDER_PIN","DUAL_EXISTING_HELPER_SIZE_CAP",
                    "DUAL_MISSING_EXACT_PROJECTED_DEX","DUAL_PIN_CHANGED","DUAL_PIN_LEAF","DUAL_PROJECTION_CONTEXT"}:
                    code="DUAL_UNSIGNED_HELPER_UNCLASSIFIED"
                raise SystemExit(code) from None
            print("P08_DUAL_HELPER_UNSIGNED_VERIFIED",flush=True)
        p07_unsigned=None
        if p07_helper:
            require(who["attempt"]=="1", "P07_TIMEBAR_SIGN_SCOPE")
            try:
                preview=runpy.run_path(str(HERE/"p07-focused/project-timebar.py"))
                p07_unsigned=preview["build"](gate,sdk,work,builder=HERE/"tv-ci-media-helper.py",
                                              source=HERE/"media-proof-helper",scope=preview["STOCK_SCOPE"])
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                code=str(exc)
                if code not in {"P07_UNSIGNED_BUILD_SCOPE","P07_UNSIGNED_FILE_SCOPE","P07_UNSIGNED_PIN_CHANGED",
                    "P07_UNSIGNED_BUILDER_SCOPE","P07_EXISTING_HELPER_SIZE_CAP","P07_MISSING_EXACT_D8_ROUTES",
                    "P07_LAYOUT_INVALID","P07_HELPER_EXTRA_SCOPE","P07_STOCK_WHOLE_PIN","P07_STOCK_CONTEXT"}:
                    code="P07_TIMEBAR_UNSIGNED_HELPER_UNCLASSIFIED"
                raise SystemExit(code) from None
            print("P07_TIMEBAR_HELPER_UNSIGNED_VERIFIED",flush=True)
        project = work / "proof"
        names, pins, stock = O["materialize"](tmp / "open-media", tmp / "fingmi593-owned/bridge.aar",
                                               project, sdk / "ndk/30.0.16248370", pin)
        if module("ci-lane")["tv_return"](A["ROOT"]):
            # The ordinary canonical product graph has already been attested.
            # Add fixed test evidence only to the throwaway hosted projection.
            require(not media and not xray_probe and os.environ.get("GITHUB_ACTIONS")=="true"
                    and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                    and os.environ.get("GITHUB_JOB")=="android-test", "N01_TRACE_WRONG_SOURCE_OR_SCOPE")
            module("ci-n01-witness")["add_to_disposable"](project,A["ROOT"],synthetic_isolated=True)
            print("TV_SYNTHETIC_RETURN_TEST_APK FIXED_EVENTS_ONLY NOT_RELEASE",flush=True)
        deps = A["modules"](root, stock, project / "media")
        entries = A["offline_repo"](root / "m2", MIRROR, project / "verified")
        replacements = derived(root, project / "derived")
        (project / "settings.gradle").write_text(settings())
        (project / "build.gradle").write_text(plugins())
        app_dsl = A["dsl"](names, deps)
        if media:
            # Select the existing verified toolchain in this disposable DSL.
            # AGP otherwise asks for 36.0.0 even when pinned 37.0.0 is preinstalled.
            def pinned_build_tools(dsl):
                require(dsl.count("android {\n") == 1 and "buildToolsVersion" not in dsl, "Unexpected Android DSL")
                return dsl.replace("android {\n", 'android {\n    buildToolsVersion = "37.0.0"\n', 1)
            app_dsl = pinned_build_tools(app_dsl)
            catvod_dsl = project / "catvod/build.gradle"
            catvod_dsl.write_text(pinned_build_tools(read(catvod_dsl).decode()))
        (project / "app/build.gradle").write_text(app_dsl + EXPORT)
        with TemporaryDirectory(dir=work) as metadata:
            A["gradle"](Path(metadata), root / "gradle.zip", java, sdk, project, [":app:exportTvVersions"])
        (project / "build.gradle").write_text(plugins() + catvod_alignment(project))
        A["gradle"](work, root / "gradle.zip", java, sdk, project,
                    [":app:openRuntime", ":app:assembleLeanbackDebug", "--continue"])
        selected = set(read(project / "app/runtime.txt").decode().splitlines())
        require(selected == {path_for(row) for row in read(project / "app/selected-Runtime.txt").decode().splitlines()},
                "App runtime changed after aligning CatVod")
        selection(selected, stock)
        extra = A["native_extras"](entries, project / "verified", selected)
        require(len(pins | extra | replacements) == len(pins) + len(extra) + len(replacements), "Native collision")
        sign_pair(project, work, gate, pins | extra | replacements,
                  (scratch/"pair" if local_sources or live_import else tmp/("media-pair" if media else "test-pair")), media=media, hls_only=hls_only,
                  **({"xray_probe": True} if xray_probe else {}),
                  **({"p10_test_companion": True} if p10_test_companion else {}),
                  **({"stock_only": True} if live_import else {}),
                  **({"l05_helper": True, "l05_unsigned": l05_unsigned} if l05_helper else {}),
                  **({"p06_helper": True, "p06_unsigned": p06_unsigned} if p06_helper else {}),
                  **({"p05_helper": True, "p05_unsigned": p05_unsigned} if p05_helper else {}),
                  **({"p08_helper": True, "p08_unsigned": p08_unsigned} if p08_helper else {}),
                  **({"p07_helper": True, "p07_unsigned": p07_unsigned} if p07_helper else {}),
                  **({"p09_unsigned": p09_unsigned} if p09_management else {}))
        if local_sources or live_import:
            _,staged_pin=module("ci-local-sources-stage")["verify"](ci,scratch/"pair",who,stock_only=live_import)
            if l05_helper or p06_helper:
                folder="l05-channel" if l05_helper else "p06-audio-focus"
                channel=runpy.run_path(str(HERE/folder/"hosted.py"))
                channel["stage_assets"](ci,scratch,who,staged_pin)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "assemble", "assemble-media", "assemble-hls", "assemble-l04", "assemble-import"])
    args = parser.parse_args()
    temp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(not temp.is_relative_to(A["ROOT"]), "Use a separate test workspace")
    sdk = Path(os.environ["ANDROID_HOME"]).resolve(strict=True)
    if args.stage == "prepare":
        prepare(temp / "test-inputs", sdk)
    else:
        lanes=module("ci-lane")
        probe=(args.stage=="assemble" and lanes["xray_probe"](A["ROOT"]))
        companion=(args.stage=="assemble" and lanes["tv_external_search"](A["ROOT"]))
        l04 = args.stage == "assemble-l04"
        # The existing import pack entrypoint produces an owned single-stock
        # ARM64 APK for both import and ordinary settings, not a test run.
        imports = args.stage == "assemble-import"
        require(l04 == lanes["tv_stock_with_helper_pack"](A["ROOT"]) and
                imports == lanes["tv_stock_only_pack"](A["ROOT"]), "L04_SIGN_SCOPE")
        assemble(temp / "test-inputs", sdk, media=args.stage != "assemble", hls_only=args.stage == "assemble-hls",
                 **({"local_sources": True} if l04 else {}),
                 **({"live_import": True} if imports else {}),
                 **({"xray_probe": True} if probe else {}),
                 **({"p10_test_companion": True} if companion else {}))
