"""Read-only final-form Leanback/MPV pair check. No signing, build, install or publishing."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile

ABIS = ("arm64-v8a", "armeabi-v7a")
SIDECAR_LIBRARIES = {"libmpv.so", "libplayer.so"}
HOST_BASE = {"libc++_shared.so", "libffmpeg.so"}
MPV_COMPAT = "mpv-jni-ffmpeg-shared-v1"
MAX_APK = 512 * 1024 * 1024
MAX_NATIVE = 128 * 1024 * 1024
MIN_SDK = 24
LIB_NAME = re.compile(r"lib[A-Za-z0-9._+-]+\.so")
HEX = re.compile(r"[a-fA-F0-9]{64}")
# Exact official Linux x64 Build Tools 37.0.0. Use the already SDK-verified distribution.
SDK_PINS = {
    "aapt2": "0f1c0e560f99db510a76ebc99ad5c3e68438f62e8e8617018a716ca4a589a699",
    "lib/apksigner.jar": "2defad215d7ff52968a409cde528cdaef7918b115e276b8e3378ca7a178e4180",
    "zipalign": "0859ed6e59d3ded7519cd6e6409c0d9ce914af0e09dadc2dce7965ee2e991852",
}


class Refusal(ValueError):
    """Bounded operational error. Never includes paths, signer DNs or raw tool output."""


@dataclass(frozen=True)
class Profile:
    host: str
    host_code: int
    host_version: str
    sidecar: str


PRODUCTION = Profile("com.fongmi.android.tv", 593, "5.9.3", "com.fongmi.runtime.mpv")


@dataclass(frozen=True)
class Pair:
    abi: str
    host: Path
    sidecar: Path
    handoff: Path
    handoff_sha256: str


def checked_hash(value, description):
    if not isinstance(value, str) or HEX.fullmatch(value) is None:
        raise Refusal("invalid " + description)
    return value.lower()


def file_hash(file):
    with file.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def safe_environment():
    # No build environment, signing variables, JVM overrides or preloads are
    # needed by the pinned read-only SDK tools.
    return {"PATH": os.defpath, "LC_ALL": "C", "LANG": "C"}



BOOT_PERMISSION = "android.permission.RECEIVE_BOOT_COMPLETED"
BOOT_RECEIVER_ACTION_SUFFIXES = {"BOOT_COMPLETED", "LOCKED_BOOT_COMPLETED", "QUICKBOOT_POWERON"}
PERMISSION_ELEMENTS = {"uses-permission", "uses-permission-sdk-23", "uses-permission-sdk-m"}
# The one accepted tool is pinned below. Match its binary-XML tree shape, and
# do not infer a name from badging, a receiver class, or a text/Raw value alone.
XMLTREE_ELEMENT = re.compile(r"^( *)E: ([A-Za-z_][A-Za-z0-9_.:-]*) \(line=\d+\)$")
XMLTREE_NAMESPACE = re.compile(r"^( *)N: [^=\s]*=[^\s]+ \(line=\d+\)$")
XMLTREE_ATTR = re.compile(r"^( *)A: ([^=\s]+)=(.*)$")
ANDROID_NAME = re.compile(r"^(?:android|http://schemas\.android\.com/apk/res/android):name\(0x01010003\)$")
XMLTREE_LITERAL = re.compile(r'^"([A-Za-z0-9_.$:+/-]+)"(?: \(Raw: "\1"\))?$')


def verify_no_boot(manifest):
    frames, targets = [], []
    roots = 0
    if not manifest or len(manifest) > 16 * 1024 * 1024:
        raise Refusal("unreadable binary manifest tree for boot verification")
    for line in manifest.splitlines():
        if XMLTREE_NAMESPACE.fullmatch(line):
            continue
        element = XMLTREE_ELEMENT.fullmatch(line)
        if element:
            indent, tag = len(element[1]), element[2]
            while frames and frames[-1][0] >= indent:
                frames.pop()
            if not frames:
                roots += 1
                if roots != 1 or tag != "manifest":
                    raise Refusal("unreadable binary manifest tree for boot verification")
            elif indent - frames[-1][0] < 4 or (indent - frames[-1][0]) % 2:
                raise Refusal("unreadable binary manifest tree for boot verification")
            parents = tuple(frame[1] for frame in frames)
            name = [] if ((tag in PERMISSION_ELEMENTS and parents == ("manifest",)) or
                          (tag == "action" and parents == ("manifest", "application", "receiver", "intent-filter"))) else None
            if name is not None:
                targets.append((tag, name))
            frames.append((indent, tag, name))
            continue
        attr = XMLTREE_ATTR.fullmatch(line)
        if not attr or not frames or len(attr[1]) != frames[-1][0] + 2:
            raise Refusal("unreadable binary manifest tree for boot verification")
        field = frames[-1][2]
        if field is not None and ANDROID_NAME.fullmatch(attr[2]):
            value = XMLTREE_LITERAL.fullmatch(attr[3])
            if value is None:
                raise Refusal("binary manifest boot-relevant name is not a literal")
            field.append(value[1])
    if roots != 1:
        raise Refusal("unreadable binary manifest tree for boot verification")
    for tag, names in targets:
        if len(names) != 1:
            raise Refusal("binary manifest boot-relevant name is missing or duplicated")
        if tag in PERMISSION_ELEMENTS and names[0] == BOOT_PERMISSION:
            raise Refusal("APK declares boot receive permission")
        if tag == "action" and names[0].rsplit(".", 1)[-1] in BOOT_RECEIVER_ACTION_SUFFIXES:
            raise Refusal("APK declares a boot receiver action")


class Sdk:
    def __init__(self, tools, java):
        self.tools = tools.resolve(strict=True)
        self.java = java.resolve(strict=True)
        self.environment = safe_environment()
        for relative, pin in SDK_PINS.items():
            path = self.tools / relative
            if path.is_symlink() or not path.is_file() or file_hash(path) != pin:
                raise Refusal("not the pinned official Build Tools: " + relative)

    def call(self, label, *args):
        try:
            outcome = subprocess.run([str(a) for a in args], env=self.environment, capture_output=True,
                                     text=True, encoding="utf-8", errors="replace", timeout=90, check=False)
        except (OSError, subprocess.TimeoutExpired) as fault:
            raise Refusal(f"{label} did not run to completion") from fault
        if outcome.returncode != 0:
            raise Refusal(f"{label} failed")
        return outcome.stdout

    def verify_signature(self, file, cert):
        def verify_range(low, high=None):
            params = ["--min-sdk-version", low]
            if high is not None:
                params.extend(("--max-sdk-version", high))
            out = self.call("APK signature verification", self.java, "-Xmx512m", "-jar",
                            self.tools / "lib/apksigner.jar", "verify", *params, "--verbose", "--print-certs", file)
            schemes = set(re.findall(r"^Verified using (v[1-4](?:\.[0-9]+)?) scheme \([^\n]+\): true$", out, re.M))
            counts = re.findall(r"^Number of signers: (\d+)$", out, re.M)
            found = re.findall(r"^(V[1-4](?:\.[0-9]+)?) Signer[^:\n]*: certificate SHA-256 digest: ([0-9a-fA-F]{64})$",
                               out, re.M)
            # SDK 37 labels v3 as V3.0 in the cert output. The result for a
            # broad SDK range prints only the latest verifying signer.
            tags = [tag.lower().removesuffix(".0") for tag, _ in found]
            if schemes & {"v3.1", "v3.2", "v4"}:
                raise Refusal("rotated signing or detached v4 proof is not admitted by the 593 profile")
            if (counts != ["1"] or len(tags) != 1 or tags[0] not in schemes & {"v2", "v3"} or
                    any(digest.lower() != cert for _, digest in found)):
                raise Refusal("APK signer differs from the one approved certificate")
            return schemes, tags[0]

        schemes, _ = verify_range(MIN_SDK)
        if "v2" not in schemes:
            raise Refusal("expected verified v2 APK signature")
        if "v3" in schemes:
            # The summary's v3 identity cannot stand in for v2 on API 24–27,
            # or for another v3 signer selected for a narrower Android API range.
            if verify_range(24, 27)[1] != "v2":
                raise Refusal("expected verified v2 signer on Android API 24–27")
            for api in range(28, 37):
                verify_range(api, api)
            verify_range(37)

    def verify_alignment(self, file):
        self.call("16 KiB ZIP alignment", self.tools / "zipalign", "-c", "-P", 16, 4, file)

    def read_manifest(self, file, expected_package, abi, code, version, is_host):
        result = self.call("Android manifest verification", self.tools / "aapt2", "dump", "badging", file)
        header = next((line for line in result.splitlines() if line.startswith("package: ")), "")
        props = dict(re.findall(r"(\w+)='([^']*)'", header))
        if (props.get("name"), props.get("versionCode"), props.get("versionName")) != (expected_package, str(code), version):
            raise Refusal("unexpected manifest package or version")
        if "split" in props:
            raise Refusal("expected a stand-alone single-ABI APK, not a split")
        if re.findall(r"^(?:minSdkVersion|sdkVersion):'(\d+)'$", result, re.M) != [str(MIN_SDK)]:
            raise Refusal("unexpected APK minimum SDK")
        if re.findall(r"^native-code:\s*'([^']*)'\s*$", result, re.M) != [abi]:
            raise Refusal("manifest native ABI mismatch")
        if is_host and re.search(r"^leanback-launchable-activity: ", result, re.M) is None:
            raise Refusal("host is not a Leanback launcher APK")
        manifest = self.call("Binary Android manifest inspection", self.tools / "aapt2", "dump", "xmltree",
                             file, "--file", "AndroidManifest.xml")
        verify_no_boot(manifest)
        if not is_host:
            if not re.search(r"^\s*A: (?:android|http://schemas.android.com/apk/res/android):hasCode"
                             r"\(0x[0-9a-f]+\)=false$", manifest, re.M):
                raise Refusal("MPV sidecar must declare no Java code")


def no_duplicate_fields(pairs):
    result = {}
    for field, value in pairs:
        if field in result:
            raise Refusal("duplicate JSON field")
        result[field] = value
    return result


def checked_json(data, bound, description):
    if not 0 < len(data) <= bound:
        raise Refusal("invalid " + description + " length")
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=no_duplicate_fields)
    except (UnicodeError, json.JSONDecodeError) as fault:
        raise Refusal("malformed " + description) from fault
    if not isinstance(value, dict):
        raise Refusal("invalid " + description + " shape")
    return value


def read_handoff(pair, approved_media):
    if pair.handoff.is_symlink() or not pair.handoff.is_file():
        raise Refusal("missing approved native handoff")
    with pair.handoff.open("rb") as source:
        data = source.read(128 * 1024 + 1)
    actual_sha = hashlib.sha256(data).hexdigest()
    if actual_sha != checked_hash(pair.handoff_sha256, "approved handoff SHA-256"):
        raise Refusal("native handoff digest mismatch")
    value = checked_json(data, 128 * 1024, "native handoff")
    if set(value) != {"mediaReceiptSha256", "abi", "sidecarLibraries", "hostLibraries", "androidApi24Libraries"}:
        raise Refusal("unexpected native handoff fields")
    if value["mediaReceiptSha256"] != approved_media or value["abi"] != pair.abi:
        raise Refusal("handoff belongs to a different media receipt or ABI")
    host, sidecar, platform = [value[k] for k in ("hostLibraries", "sidecarLibraries", "androidApi24Libraries")]
    if (not isinstance(host, dict) or not HOST_BASE <= host.keys() or len(host) > 30
            or not isinstance(sidecar, dict) or set(sidecar) != SIDECAR_LIBRARIES
            or host.keys() & sidecar.keys() or not isinstance(platform, list) or len(platform) > 32
            or not all(isinstance(n, str) and LIB_NAME.fullmatch(n) for n in platform)
            or set(platform) & (host.keys() | sidecar.keys()) or len(platform) != len(set(platform))):
        raise Refusal("invalid native host/sidecar/platform ownership")
    for image in (host, sidecar):
        for name, sha in image.items():
            if LIB_NAME.fullmatch(name) is None:
                raise Refusal("invalid library name in native handoff")
            image[name] = checked_hash(sha, "handoff library digest")
    return value, actual_sha


def snapshot(src, dest):
    if src.is_symlink() or not src.is_file():
        raise Refusal("APK must be a regular file")
    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    digest = hashlib.sha256()
    with os.fdopen(fd, "rb") as read, dest.open("xb") as write:
        start = os.fstat(read.fileno())
        if not stat.S_ISREG(start.st_mode) or not 0 < start.st_size <= MAX_APK:
            raise Refusal("invalid APK size")
        total = 0
        for block in iter(lambda: read.read(1024 * 1024), b""):
            total += len(block)
            if total > start.st_size or total > MAX_APK:
                raise Refusal("APK grew while snapshotting")
            digest.update(block)
            write.write(block)
        end = os.fstat(read.fileno())
        if total != start.st_size or (start.st_size, start.st_mtime_ns, start.st_ctime_ns) != (
                end.st_size, end.st_mtime_ns, end.st_ctime_ns):
            raise Refusal("APK changed while snapshotting")
    return digest.hexdigest()


def path_index(apk):
    entries = apk.infolist()
    if not 0 < len(entries) <= 16384:
        raise Refusal("unexpected APK entry count")
    indexed = {}
    for entry in entries:
        name = entry.filename
        if (entry.orig_filename != name or name in indexed or "\\" in name or entry.flag_bits & 1
                or stat.S_ISLNK(entry.external_attr >> 16) or
                any(part in {"", ".", ".."} for part in name.rstrip("/").split("/"))):
            raise Refusal("duplicate or invalid APK entry")
        indexed[name] = entry
    return indexed


def inspect_elf(stream, size, abi):
    head = stream.read(64)
    wide = abi == "arm64-v8a"
    if (len(head) != 64 or head[:7] != b"\x7fELF" + bytes((2 if wide else 1, 1, 1))
            or struct.unpack_from("<HH", head, 16) != (3, 183 if wide else 40)):
        raise Refusal("packaged ELF ABI or shared-object type mismatch")
    pos, length, width = ((32, 54, 56) if wide else (28, 42, 32))
    start = struct.unpack_from("<Q" if wide else "<I", head, pos)[0]
    stride, segments = struct.unpack_from("<HH", head, length)
    if stride != width or not 1 <= segments <= 256 or start > size or segments * width > size - start:
        raise Refusal("invalid packaged ELF segment table")
    stream.seek(start)
    loads = 0
    for _ in range(segments):
        raw = stream.read(width)
        if len(raw) != width:
            raise Refusal("truncated packaged ELF segment")
        kind = struct.unpack_from("<I", raw)[0]
        if kind == 1:
            if wide:
                offset, va, _, n, _, alignment = struct.unpack_from("<QQQQQQ", raw, 8)
            else:
                offset, va, _, n, _, _, alignment = struct.unpack_from("<IIIIIII", raw, 4)
            if offset > size or n > size - offset:
                raise Refusal("invalid packaged ELF load bytes")
            if wide and (alignment < 16384 or alignment & (alignment - 1) or offset % 16384 != va % 16384):
                raise Refusal("ARM64 ELF load segment is not 16 KiB compatible")
            loads += 1
    if not loads:
        raise Refusal("packaged ELF has no load segment")


def verify_native_zip(apk, indexed, abi, expected, host):
    libraries = {}
    prefix = f"lib/{abi}/"
    for name, entry in indexed.items():
        if entry.is_dir() or not (name.startswith("lib/") or name.endswith(".so")):
            continue
        lib = name[len(prefix):]
        if not name.startswith(prefix) or LIB_NAME.fullmatch(lib) is None:
            raise Refusal("unexpected APK native path, library name or ABI")
        if entry.compress_type != ZIP_STORED or not 0 < entry.file_size <= MAX_NATIVE:
            raise Refusal("packaged native library is compressed or has invalid size")
        with apk.open(entry) as stream:
            inspect_elf(stream, entry.file_size, abi)
            if lib in expected:
                stream.seek(0)
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected[lib]:
                    raise Refusal(("host" if host else "sidecar") + " native bytes differ from handoff: " + lib)
        libraries[lib] = entry.file_size
    if ((host and (not expected.keys() <= libraries.keys() or SIDECAR_LIBRARIES & libraries.keys()))
            or (not host and expected.keys() != libraries.keys())):
        raise Refusal("packaged host/sidecar native library split differs from handoff")
    return libraries


def verify_runtime_metadata(apk, indexed, expected, sizes, host_cpp, abi, profile):
    member = indexed.get("assets/runtime.json")
    if member is None or not 0 < member.file_size <= 64 * 1024:
        raise Refusal("missing or invalid signed runtime metadata")
    value = checked_json(apk.read(member), 64 * 1024, "runtime metadata")
    expected_keys = {"module", "packageName", "compatibilityId", "abi", "versionCode", "versionName",
                     "library", "sha256", "size", "hostLibraries", "files"}
    if (set(value) != expected_keys or (value["module"], value["packageName"], value["compatibilityId"], value["abi"])
            != ("mpv", profile.sidecar, MPV_COMPAT, abi) or value["hostLibraries"] != {"libc++_shared.so": host_cpp}):
        raise Refusal("incompatible signed runtime metadata")
    code, version = value["versionCode"], value["versionName"]
    if (type(code) is not int or code <= 0 or not isinstance(version, str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}", version) is None or ".." in version):
        raise Refusal("invalid signed runtime version")
    prefix = f"lib/{abi}/"
    expected_files = [
        {"path": prefix + name, "size": sizes[name], "sha256": expected[name]} for name in sorted(expected)
    ]
    rows = value["files"]
    if (not isinstance(rows, list) or len(rows) != len(expected_files) or
            not all(isinstance(row, dict) and set(row) == {"path", "size", "sha256"} and type(row["size"]) is int
                    and isinstance(row["path"], str) for row in rows)
            or sorted(rows, key=lambda row: row["path"]) != expected_files or
            value["library"] != prefix + "libplayer.so" or type(value["size"]) is not int
            or value["size"] != sizes["libplayer.so"] or value["sha256"] != expected["libplayer.so"]):
        raise Refusal("signed runtime metadata does not match the actual sidecar payload")
    return code, version


def inspect_pair(pair, sdk, approved_media, signer, workspace, profile):
    handoff, handoff_sha = read_handoff(pair, approved_media)
    host, sidecar = (workspace / (pair.abi + "-" + n + ".apk") for n in ("host", "runtime"))
    app_sha, sidecar_sha = snapshot(pair.host, host), snapshot(pair.sidecar, sidecar)
    for file in (host, sidecar):
        with ZipFile(file) as apk:
            manifest = path_index(apk).get("AndroidManifest.xml")
            if manifest is None or not 0 < manifest.file_size <= 2 * 1024 * 1024:
                raise Refusal("missing or oversized binary Android manifest")
        sdk.verify_signature(file, signer)
        sdk.verify_alignment(file)
    with ZipFile(host) as apk:
        indexed = path_index(apk)
        if "classes.dex" not in indexed:
            raise Refusal("host App DEX is missing")
        verify_native_zip(apk, indexed, pair.abi, handoff["hostLibraries"], True)
    sdk.read_manifest(host, profile.host, pair.abi, profile.host_code, profile.host_version, True)
    with ZipFile(sidecar) as apk:
        indexed = path_index(apk)
        if any(name.endswith(".dex") for name in indexed):
            raise Refusal("MPV runtime is not a native-only sidecar")
        sizes = verify_native_zip(apk, indexed, pair.abi, handoff["sidecarLibraries"], False)
        version = verify_runtime_metadata(apk, indexed, handoff["sidecarLibraries"], sizes,
                                          handoff["hostLibraries"]["libc++_shared.so"], pair.abi, profile)
    sdk.read_manifest(sidecar, profile.sidecar, pair.abi, *version, False)
    host.unlink()
    sidecar.unlink()
    return version, {"abi": pair.abi, "hostSha256": app_sha, "sidecarSha256": sidecar_sha, "handoffSha256": handoff_sha}


def verify(pairs, sdk, approved_media, signer, profile=PRODUCTION, scratch=None):
    approved_media = checked_hash(approved_media, "approved media receipt SHA-256")
    signer = checked_hash(signer, "approved same-app signer SHA-256")
    if len(pairs) != 2 or {pair.abi for pair in pairs} != set(ABIS):
        raise Refusal("require exactly one host/runtime pair for both ARM ABIs")
    result = []
    paired_version = None
    with tempfile.TemporaryDirectory(prefix="fingmi593-admission-", dir=scratch) as tmp:
        for pair in sorted(pairs, key=lambda pair: pair.abi):
            try:
                version, record = inspect_pair(pair, sdk, approved_media, signer, Path(tmp), profile)
            except (OSError, ValueError, RuntimeError, KeyError, BadZipFile, struct.error) as fault:
                reason = str(fault) if isinstance(fault, Refusal) else "unreadable or malformed input"
                raise Refusal(pair.abi + ": " + reason) from None
            if paired_version is not None and paired_version != version:
                raise Refusal("sidecar versions differ between ARM ABIs")
            paired_version = version
            result.append(record)
    return {"mediaReceiptSha256": approved_media, "signerSha256": signer,
            "runtimeVersionCode": paired_version[0], "runtimeVersionName": paired_version[1], "pairs": result}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--build-tools", type=Path, required=True, help="pinned official Linux x64 Build Tools 37.0.0")
    java_home = os.environ.get("JAVA_HOME")
    java_default = Path(java_home) / "bin/java" if java_home else shutil.which("java")
    cli.add_argument("--java", type=Path, default=java_default, required=not java_default)
    cli.add_argument("--scratch-dir", type=Path, help="optional directory for private short-lived APK snapshots")
    cli.add_argument("--approved-media-sha256", required=True)
    cli.add_argument("--approved-signer-sha256", required=True, help="public certificate SHA-256, not a key or password")
    cli.add_argument("--pair", action="append", nargs=5, required=True,
                     metavar=("ABI", "HOST_APK", "SIDECAR_APK", "HANDOFF_JSON", "APPROVED_HANDOFF_SHA256"))
    cfg = cli.parse_args()
    try:
        pairs = [Pair(abi, Path(host), Path(sidecar), Path(handoff), sha) for abi, host, sidecar, handoff, sha in cfg.pair]
        result = verify(pairs, Sdk(cfg.build_tools, cfg.java), cfg.approved_media_sha256, cfg.approved_signer_sha256,
                        scratch=cfg.scratch_dir)
    except (OSError, Refusal) as fault:
        reason = str(fault) if isinstance(fault, Refusal) else "unavailable official SDK tools"
        cli.exit(1, "BLOCKED_593_APK_PAIR: " + reason + "\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
