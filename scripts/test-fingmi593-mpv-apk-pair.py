"""Build, sign, and discard non-product APK fixtures; exercise real official Android tools offline."""
import argparse
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from zipfile import ZIP_STORED, ZipFile

SOURCE = Path(__file__).with_name("fingmi593-verify-mpv-pair.py")
spec = importlib.util.spec_from_file_location("fingmi_pair_gate", SOURCE)
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)

PROFILE = gate.Profile("com.fingmi593.fixture.host", 593, "fixture.tv", "com.fingmi593.fixture.sidecar")
RUNTIME_VERSION = (100, "fixture.runtime")
TEST_ONLY_PASSWORD = "discard-this-fixture"
DEX_PINS = {
    "d8": "b773a721be3d4988dea9660815a9e441b76100e5b0f5c72b5893cfadadc76c6f",
    "lib/d8.jar": "a26ee56252adcff6752c379ae255a0ad538ebec60189e078ec6855487107637d",
}


class FixtureBuilder:
    def __init__(self, sdk, platform, java_home, tmp):
        self.sdk = sdk
        self.platform = platform
        self.java_home = java_home
        self.tmp = tmp
        self.env = gate.safe_environment()
        self.env["JAVA_HOME"] = str(java_home)
        self.keys = {}
        self.sequence = 0
        for name, sha in DEX_PINS.items():
            if gate.file_hash(sdk.tools / name) != sha:
                raise AssertionError("not the pinned D8 build tool")
        if gate.file_hash(platform) != "bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177":
            raise AssertionError("not the pinned API37 Android SDK")
        self.dex = self.make_dex()

    def run(self, *args):
        result = subprocess.run([str(a) for a in args], env=self.env, capture_output=True, timeout=90)
        if result.returncode:
            raise AssertionError("fixture-only SDK tool failed: " + result.stderr.decode("utf-8", errors="replace"))
        return result.stdout

    def make_dex(self):
        source = self.tmp / "OnlyFixture.java"
        source.write_text("package com.fingmi593.fixture; public class OnlyFixture {}\n", encoding="utf-8")
        classes, output = self.tmp / "classes", self.tmp / "dex"
        classes.mkdir()
        output.mkdir()
        self.run(self.java_home / "bin/javac", "--release", "17", "-d", classes, source)
        self.run(self.sdk.tools / "d8", "--min-api", "24", "--release", "--lib", self.platform,
                 "--output", output, classes / "com/fingmi593/fixture/OnlyFixture.class")
        return (output / "classes.dex").read_bytes()

    def signer(self, identifier):
        if identifier not in self.keys:
            key_path = self.tmp / f"disposable-{identifier}.p12"
            keytool = self.java_home / "bin/keytool"
            self.run(keytool, "-genkeypair", "-keystore", key_path, "-storetype", "PKCS12",
                     "-storepass", TEST_ONLY_PASSWORD, "-keypass", TEST_ONLY_PASSWORD, "-alias", identifier,
                     "-dname", "CN=Disposable test fixture only", "-keyalg", "RSA", "-keysize", 2048,
                     "-validity", 2, "-noprompt")
            cert = self.run(keytool, "-exportcert", "-keystore", key_path, "-storepass", TEST_ONLY_PASSWORD,
                            "-alias", identifier)
            self.keys[identifier] = (key_path, gate.hashlib.sha256(cert).hexdigest())
        return self.keys[identifier]

    def package(self, name, package, abi, libs, version, *, metadata=None, host=False,
                leanback=True, align=True, signed=True, signer="fixture-a", v3=False,
                manifest_extra="", application_extra=""):
        self.sequence += 1
        label = f"{self.sequence:02}-{name}"
        manifest = self.tmp / f"{label}.xml"
        code, version_name = version
        # These are distinct, non-product package names. Nothing is installed.
        intent = ""
        if host and leanback:
            intent = '''
              <activity android:name="com.fingmi593.fixture.OnlyFixture" android:exported="true">
                 <intent-filter>
                   <action android:name="android.intent.action.MAIN"/>
                   <category android:name="android.intent.category.LEANBACK_LAUNCHER"/>
                 </intent-filter>
              </activity>
            '''
        manifest.write_text(f'''
          <manifest xmlns:android="http://schemas.android.com/apk/res/android"
              package="{package}" android:versionCode="{code}" android:versionName="{version_name}">
            <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="37" />
            {manifest_extra}
            <application android:hasCode="{str(host).lower()}" android:label="Disposable fixture only">
              {intent}
              {application_extra}
            </application>
          </manifest>
        ''', encoding="utf-8")
        raw = self.tmp / f"{label}-raw.apk"
        self.run(self.sdk.tools / "aapt2", "link", "-I", self.platform, "--manifest", manifest, "-o", raw)
        with ZipFile(raw, "a", compression=ZIP_STORED) as archive:
            if host:
                archive.writestr("classes.dex", self.dex)
            else:
                archive.writestr("assets/runtime.json", json.dumps(metadata).encode("utf-8"))
            for lib, content in libs.items():
                if isinstance(content, bytes):
                    archive.writestr(f"lib/{abi}/{lib}", content)
                else:
                    archive.write(content, f"lib/{abi}/{lib}")
        candidate = raw
        if align:
            candidate = self.tmp / f"{label}-aligned.apk"
            self.run(self.sdk.tools / "zipalign", "-P", 16, 4, raw, candidate)
            raw.unlink()
        if not signed:
            return candidate
        key, _ = self.signer(signer)
        packaged = self.tmp / f"{label}-signed.apk"
        self.run(self.java_home / "bin/java", "-Xmx512m", "-jar", self.sdk.tools / "lib/apksigner.jar",
                 "sign", "--min-sdk-version", 24, "--ks", key, "--ks-key-alias", signer,
                 "--ks-pass", "pass:" + TEST_ONLY_PASSWORD, "--key-pass", "pass:" + TEST_ONLY_PASSWORD,
                 "--v1-signing-enabled", "true", "--v2-signing-enabled", "true", "--v3-signing-enabled", str(v3).lower(),
                 "--v4-signing-enabled", "false", "--lib-page-alignment", 16384 if align else 4096,
                 "--out", packaged, candidate)
        candidate.unlink()
        return packaged


def fixture_inputs(builder, handoff_dir, linked_dir):
    pairs, fixtures = [], {}
    for abi in gate.ABIS:
        handoff = handoff_dir / abi / "verification/mpv-native-handoff.json"
        raw = json.loads(handoff.read_text(encoding="utf-8"))
        lib_dir = handoff_dir / abi / "lib" / abi
        host_lib = {name: linked_dir / abi / name for name in raw["hostLibraries"]}
        sidecar_lib = {name: lib_dir / name for name in raw["sidecarLibraries"]}
        source_meta = handoff_dir / abi / "assets/runtime.json"
        runtime_meta = json.loads(source_meta.read_text(encoding="utf-8"))
        runtime_meta.update(packageName=PROFILE.sidecar, versionCode=RUNTIME_VERSION[0], versionName=RUNTIME_VERSION[1])
        host = builder.package("host-" + abi, PROFILE.host, abi, host_lib,
                               (PROFILE.host_code, PROFILE.host_version), host=True)
        side = builder.package("sidecar-" + abi, PROFILE.sidecar, abi, sidecar_lib, RUNTIME_VERSION, metadata=runtime_meta)
        pairs.append(gate.Pair(abi, host, side, handoff, gate.file_hash(handoff)))
        fixtures[abi] = (host_lib, sidecar_lib, runtime_meta)
    return pairs, fixtures, raw["mediaReceiptSha256"]


def check(read, label, reason):
    try:
        read()
    except gate.Refusal as fault:
        if reason not in str(fault):
            raise AssertionError(label + " returned the wrong refusal: " + str(fault)) from fault
        print("PASS denied:", label)
    else:
        raise AssertionError(label + " passed unexpectedly")



def receiver(action):
    return f'''<receiver android:name="com.fingmi593.fixture.Unexpected"
      android:exported="false" android:directBootAware="true">
    <intent-filter><action android:name="{action}"/></intent-filter></receiver>'''


def run_boot_cases(builder, admission, pairs, fixtures, media, cert, altered):
    valid_permission = '<uses-permission android:name="android.permission.WAKE_LOCK"/>'
    non_boot_receiver = receiver("android.intent.action.MEDIA_BUTTON")
    query_only = ("<queries><intent><action android:name=\"android.intent.action.BOOT_COMPLETED\"/>"
                  "</intent></queries>")
    dlna_manifest = ('<service android:name="com.fingmi593.fixture.Renderer" android:exported="false" '
                     'android:foregroundServiceType="mediaPlayback"/>')
    valid = altered("host", label="valid-non-boot", manifest_extra=valid_permission + query_only,
                    application_extra=non_boot_receiver + dlna_manifest)
    admission.verify(valid, builder.sdk, media, cert, PROFILE)
    valid[0].host.unlink()
    print("PASS benign permission, query-only boot string, media receiver and DLNA-like service declaration")

    perms = ['<'+kind+' android:name="android.permission.RECEIVE_BOOT_COMPLETED"/>'
             for kind in ("uses-permission", "uses-permission-sdk-23")]
    fixtures_to_check = [
        ("host boot permission only", "host", "APK declares boot receive permission",
         dict(label="host-permission", manifest_extra=perms[0])),
        ("host alternate boot permission only", "host", "APK declares boot receive permission",
         dict(label="host-permission-23", manifest_extra=perms[1])),
        ("sidecar boot permission", "sidecar", "APK declares boot receive permission",
         dict(label="side-permission", manifest_extra=perms[0])),
        ("renamed private receiver, normal boot only", "host", "APK declares a boot receiver action",
         dict(label="normal-boot", application_extra=receiver("android.intent.action.BOOT_COMPLETED"))),
        ("renamed private receiver, locked boot only", "host", "APK declares a boot receiver action",
         dict(label="locked-boot", application_extra=receiver("android.intent.action.LOCKED_BOOT_COMPLETED"))),
        ("renamed private receiver, platform quickboot only", "host", "APK declares a boot receiver action",
         dict(label="platform-quickboot", application_extra=receiver("android.intent.action.QUICKBOOT_POWERON"))),
        ("renamed private receiver, OEM quickboot only", "host", "APK declares a boot receiver action",
         dict(label="oem-quickboot", application_extra=receiver("com.htc.intent.action.QUICKBOOT_POWERON"))),
        ("renamed private receiver, resource-valued action", "host", "boot-relevant name is not a literal",
         dict(label="nonliteral-action", application_extra=receiver("@android:string/ok"))),
        ("native-only sidecar with new boot receiver", "sidecar", "APK declares a boot receiver action",
         dict(label="side-action", application_extra=receiver("android.intent.action.LOCKED_BOOT_COMPLETED"))),
    ]
    for name, which, message, fields in fixtures_to_check:
        pair = altered(which, **fields)
        check(lambda: admission.verify(pair, builder.sdk, media, cert, PROFILE), name, message)
        getattr(pair[0], which).unlink()

    a64, a32 = pairs
    libs = fixtures[a32.abi][0]
    a32_bad = builder.package("arm32-boot", PROFILE.host, a32.abi, libs, (PROFILE.host_code, PROFILE.host_version),
                              host=True, application_extra=receiver("android.intent.action.BOOT_COMPLETED"))
    check(lambda: admission.verify([a64, replace(a32, host=a32_bad)], builder.sdk, media, cert, PROFILE),
          "boot action not just checked for first ABI", "armeabi-v7a: APK declares a boot receiver action")
    a32_bad.unlink()

    # Additional parser controls: the SDK output must describe one readable
    # tree and every selected node must have one literal Android name.
    root = "  E: manifest (line=1)\n"
    perm = "      E: uses-permission (line=2)\n"
    name_field = ('        A: http://schemas.android.com/apk/res/android:name(0x01010003)'
                  '="android.permission.WAKE_LOCK" (Raw: "android.permission.WAKE_LOCK")\n')
    for kind, text, reason in (
        ("malformed tree output", root + "unreadable\n", "unreadable binary manifest tree"),
        ("multiple manifest roots", root + root, "unreadable binary manifest tree"),
        ("selected permission with no name", root + perm, "name is missing or duplicated"),
        ("selected permission with duplicate name", root + perm + name_field * 2, "name is missing or duplicated"),
    ):
        check(lambda: admission.verify_no_boot(text), kind, reason)


def run_cases(builder, handoff_dir, linked_dir):
    pairs, fixtures, media = fixture_inputs(builder, handoff_dir, linked_dir)
    _, cert = builder.signer("fixture-a")
    good = gate.verify(pairs, builder.sdk, media, cert, PROFILE)
    assert good["signerSha256"] == cert and good["runtimeVersionName"] == RUNTIME_VERSION[1]
    assert {pair["abi"] for pair in good["pairs"]} == set(gate.ABIS)
    for row, pair in zip(good["pairs"], sorted(pairs, key=lambda p: p.abi)):
        assert row["hostSha256"] == gate.file_hash(pair.host)
        assert row["sidecarSha256"] == gate.file_hash(pair.sidecar)
        assert row["handoffSha256"] == pair.handoff_sha256
    print("PASS real apksig/aapt2/zipalign and actual native byte admission for both synthetic ARM pairs")

    a64, a32 = pairs
    host_lib, side_lib, meta = fixtures[a64.abi]
    host_version = (PROFILE.host_code, PROFILE.host_version)

    def altered(which, **fields):
        if which == "host":
            other = builder.package(fields.pop("label"), PROFILE.host, a64.abi, fields.pop("libs", host_lib),
                                    host_version, host=True, **fields)
            return [replace(a64, host=other), a32]
        other = builder.package(fields.pop("label"), PROFILE.sidecar, a64.abi, fields.pop("libs", side_lib),
                                fields.pop("runtime_version", RUNTIME_VERSION), metadata=fields.pop("metadata", meta), **fields)
        return [replace(a64, sidecar=other), a32]

    run_boot_cases(builder, gate, pairs, fixtures, media, cert, altered)

    check(lambda: gate.verify(pairs, builder.sdk, media, cert), "fixture IDs cannot pass production profile",
          "unexpected manifest package or version")
    check(lambda: gate.verify([a64], builder.sdk, media, cert, PROFILE), "missing partner ABI",
          "require exactly one")
    check(lambda: gate.verify([replace(a64, handoff_sha256="0" * 64), a32], builder.sdk, media, cert, PROFILE),
          "changed handoff hash", "native handoff digest mismatch")
    check(lambda: gate.verify(pairs, builder.sdk, "0" * 64, cert, PROFILE), "unapproved media receipt",
          "different media receipt or ABI")
    extra_v3 = altered("sidecar", label="same-signer-v3", v3=True)
    gate.verify(extra_v3, builder.sdk, media, cert, PROFILE)
    extra_v3[0].sidecar.unlink()
    print("PASS same approved signer with verified v2 and v3 schemes")

    # Independent ELF-vs-ZIP alignment checks: keep a real ARM64 object with
    # a bad program-header alignment inside an otherwise normally aligned ZIP.
    changed_elf = bytearray(host_lib["libass.so"].read_bytes())
    header_start = struct.unpack_from("<Q", changed_elf, 32)[0]
    header_stride, header_count = struct.unpack_from("<HH", changed_elf, 54)
    first_load = next(header_start + i * header_stride for i in range(header_count)
                      if struct.unpack_from("<I", changed_elf, header_start + i * header_stride)[0] == 1)
    struct.pack_into("<Q", changed_elf, first_load + 48, 4096)
    to_test = [
        ("other correctly signed sidecar", "APK signer differs", "sidecar", {"label": "wrong-signer", "signer": "fixture-b"}),
        ("unsigned sidecar", "APK signature verification failed", "sidecar", {"label": "no-signature", "signed": False}),
        ("signed unaligned sidecar", "16 KiB ZIP alignment failed", "sidecar", {"label": "unaligned", "align": False}),
        ("wrong real host dependency bytes under valid signature", "host native bytes differ", "host",
         {"label": "changed-library", "libs": {
             **host_lib, "libass.so": host_lib["libass.so"].read_bytes() + b"fixture changed bytes"}}),
        ("ARMv7 ELF in the ARM64 host", "packaged ELF ABI or shared-object type mismatch", "host",
         {"label": "abi-swapped", "libs": {**host_lib, "libass.so": fixtures[a32.abi][0]["libass.so"]}}),
        ("signed sidecar runtime metadata mismatch", "incompatible signed runtime metadata", "sidecar",
         {"label": "stale-metadata", "metadata": {**meta, "hostLibraries": {"libc++_shared.so": "0" * 64}}}),
        ("same package shape but no TV launcher", "host is not a Leanback launcher APK", "host",
         {"label": "no-leanback", "leanback": False}),
        ("aligned ZIP contains 4 KiB ARM64 ELF", "ARM64 ELF load segment is not 16 KiB compatible", "host",
         {"label": "bad-elf-page", "libs": {**host_lib, "libass.so": bytes(changed_elf)}}),
        ("signed ARM variants have different runtime versions", "sidecar versions differ between ARM ABIs", "sidecar",
         {"label": "different-version", "runtime_version": (101, "fixture.different"),
          "metadata": {**meta, "versionCode": 101, "versionName": "fixture.different"}}),
    ]
    for name, expected_message, which, fields in to_test:
        supplied = altered(which, **fields)
        check(lambda: gate.verify(supplied, builder.sdk, media, cert, PROFILE), name, expected_message)
        getattr(supplied[0], which).unlink()



def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sdk-home", type=Path, required=True)
    cli.add_argument("--java-home", type=Path, required=True)
    cli.add_argument("--scratch-dir", type=Path)
    cli.add_argument("--fixture-handoff", type=Path, required=True)
    cli.add_argument("--verified-tagged-link", type=Path, required=True)
    cfg = cli.parse_args()
    platform = cfg.sdk_home / "platforms/android-37.0/android.jar"
    sdk = gate.Sdk(cfg.sdk_home / "build-tools/37.0.0", cfg.java_home / "bin/java")
    with tempfile.TemporaryDirectory(prefix="593-synthetic-apk-pair-", dir=cfg.scratch_dir) as out:
        builder = FixtureBuilder(sdk, platform, cfg.java_home, Path(out))
        run_cases(builder, cfg.fixture_handoff, cfg.verified_tagged_link)
    print("PASS all paired APK cases (synthetic ephemeral keystores and packages removed; no release)")


if __name__ == "__main__":
    main()
