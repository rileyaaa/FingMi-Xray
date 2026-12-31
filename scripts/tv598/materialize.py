#!/usr/bin/env python3
"""Materialize a TV-only disposable build; never alter the tracked upstream tree."""
import argparse
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "34de5c3d83f21a4064195ab4ca707eb4d94c39d7"

def relative(value):
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or any(x in ("", ".", "..") for x in p.parts):
        raise ValueError("Unsafe relative path: " + value)
    return p

def sha(body):
    return hashlib.sha256(body).hexdigest()

def snapshot(root):
    return {p.relative_to(root).as_posix(): sha(p.read_bytes())
            for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("target", type=Path)
    parser.add_argument("--release", action="store_true", help="Isolated unsigned non-debuggable TV release; signed separately")
    args = parser.parse_args()
    target = args.target.absolute()
    if target.exists() or ROOT == target or ROOT in target.parents:
        raise ValueError("Use a fresh directory outside the checkout")
    subprocess.run(["python3", "-I", "-B", str(ROOT / "scripts/tv598/verify-upstream-inputs.py")], cwd=ROOT, check=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    body = subprocess.check_output(["git", "archive", "--format=tar", commit], cwd=ROOT)
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(body)) as archive:
        for member in archive:
            path = relative(member.name)
            if str(path).startswith("signing/") and str(path) != "signing/release-certificate.sha256":
                raise ValueError("Refusing to materialize a tree with private signing files")
            dest = target.joinpath(*path.parts)
            if member.isdir():
                dest.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.extractfile(member).read())
            else:
                raise ValueError("Unsupported archive member: " + member.name)
    mobile = snapshot(target / "app/src/mobile")
    applied = {}
    for path in sorted((ROOT / "tv/overrides").rglob("*")):
        if path.is_symlink():
            raise ValueError("Symlink override")
        if not path.is_file():
            continue
        rel = relative(path.relative_to(ROOT / "tv/overrides").as_posix())
        if not str(rel).startswith(("app/src/main/", "app/src/leanback/", "catvod/src/",
                                    "tv-extension/", "native-bridge/")):
            raise ValueError("Out-of-scope override: " + str(rel))
        dest = target.joinpath(*rel.parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes()
        if args.release and str(rel) == "app/src/leanback/res/values/tv_banner.xml":
            # Release lint correctly refuses a mipmap-typed alias to @drawable.
            # Supply the exact existing fallback image as a real mipmap instead;
            # leave the API26 adaptive banner and upstream/mobile files unchanged.
            assert b'<item type="mipmap" name="ic_banner">@drawable/ic_banner</item>' in data
            image = target / "app/src/leanback/res/drawable/ic_banner.png"
            assert sha(image.read_bytes()) == "dbd18a62b92452a3b1c8fcdd5edbcf43b88927c747c6a1297575e956cea7e7af"
            mipmap = target / "app/src/leanback/res/mipmap/ic_banner.png"
            assert not mipmap.exists() and not dest.exists()
            mipmap.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(image, mipmap)
            applied[str(mipmap.relative_to(target))] = sha(image.read_bytes())
            continue
        dest.write_bytes(data)
        applied[str(rel)] = sha(data)
    deleted = []
    for line in (ROOT / "tv/deletions.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        rel = relative(line)
        if not str(rel).startswith("app/src/leanback/") and str(rel) != "app/src/main/java/com/fongmi/android/tv/player/mpv/MpvSabrSource.java":
            raise ValueError("Out-of-scope deletion")
        target.joinpath(*rel.parts).unlink()
        deleted.append(str(rel))
    if snapshot(target / "app/src/mobile") != mobile:
        raise ValueError("Mobile source changed")
    # Distinguish the parallel-installed test app without changing tracked TV/Mobile labels.
    for labels in (() if args.release else (target / "app/src/leanback/res").glob("values*/strings.xml")):
        body = labels.read_text()
        body = body.replace('<string name="app_name">FongMi-Xray</string>',
                            '<string name="app_name">FongMi-Xray 598 Test</string>')
        labels.write_text(body)
    # Project and dependency versions are inherited, not silently upgraded.
    # Debug-only unsigned output cannot replace an installed production signature.
    app = (target / "app/build.gradle").read_text()
    dsl = "plugins {\n    alias libs.plugins.android.application\n}\n\n"
    dsl += app[app.index("android {"):app.index("    signingConfigs {")]
    if args.release:
        # Keep the accepted unminified implementation; formal release is non-debuggable,
        # with the existing production package and monotonically greater fork code.
        dsl = dsl.replace('versionCode 598', 'versionCode 598001').replace('versionName "5.9.8"', 'versionName "v5.9.8-xray.1"')
        dsl += "    buildTypes { release { signingConfig = null; minifyEnabled = false; shrinkResources = false; debuggable = false } }\n"
    else:
        dsl += "    buildTypes { debug { signingConfig = null; applicationIdSuffix = '.tv598test'; versionNameSuffix = '-tv-test' } }\n"
    dsl += "    packaging { jniLibs { keepDebugSymbols.add('**/*.so') } }\n\n"
    dsl += app[app.index("    configurations.configureEach {"):app.index("androidComponents.onVariants")]
    dsl += """configurations.configureEach { exclude group: 'androidx.media3', module: 'media3-ui' }
androidComponents.beforeVariants(androidComponents.selector().all()) { v ->
    v.enable = (v.name == 'leanbackDebug')
}
dependencies {
    implementation files('libs/hook-release.aar', 'libs/tvbus-release.aar')
    leanbackImplementation project(':tv-extension')
    leanbackCompileOnly 'org.checkerframework:checker-qual:3.13.0'
    leanbackImplementation fileTree(dir: 'open', include: ['*.aar', '*.jar'])
"""
    modules = ("common", "container", "datasource", "database", "decoder", "exoplayer",
               "extractor", "effect", "exoplayer-hls", "transformer", "muxer", "session",
               "datasource-okhttp", "exoplayer-dash", "exoplayer-smoothstreaming")
    for module in modules:
        dsl += "    leanbackImplementation 'androidx.media3:media3-" + module + ":1.11.1'\n"
    dsl += app[app.index("    implementation project(':catvod')"):app.index("if (file('test.gradle')")]
    dsl += """
tasks.withType(JavaCompile).configureEach {
    options.compilerArgs.addAll(['-Xmaxerrs', '2000'])
    doFirst {
        if (name == 'compileLeanbackDebugJavaWithJavac') {
            def actual = (classpath.files + (options.bootstrapClasspath?.files ?: [])).collect { it.absolutePath }
            rootProject.file('TV598_COMPILE_CLASSPATH.json').text = groovy.json.JsonOutput.toJson(actual)
        }
    }
}

"""
    if args.release:
        dsl = dsl.replace("'leanbackDebug'", "'leanbackRelease'").replace("'compileLeanbackDebugJavaWithJavac'", "'compileLeanbackReleaseJavaWithJavac'")
    (target / "app/build.gradle").write_text(dsl)
    settings = target / "settings.gradle"
    settings.write_text(settings.read_text() + "\ninclude ':tv-extension'\n")
    # Build-logic APK packaging is intentionally not used by this isolated diagnostic.
    # All other tracked files are copied byte-for-byte, before explicit TV overrides.
    record = {"source_commit": commit, "baseline": BASELINE, "overrides": applied,
              "deletions": deleted, "mobile_unchanged": True,
              "state": "UNSIGNED_TV_RELEASE_BUILD_NOT_SIGNED_OR_ACCEPTED" if args.release else "DISPOSABLE_TV_DIAGNOSTIC_NOT_APK_ACCEPTANCE",
              "media3_stock_diagnostic_version": "1.11.1",
              "media_input_role": "593 reference compatibility inputs; 598 API coverage not assumed",
              "app_gradle_sha256": sha(dsl.encode())}
    (target / "TV598_MATERIALIZATION.json").write_text(json.dumps(record, indent=2) + "\n")
    print("TV598_MATERIALIZED", commit, len(applied), "overrides;", len(deleted), "deletions")
if __name__ == "__main__":
    main()
