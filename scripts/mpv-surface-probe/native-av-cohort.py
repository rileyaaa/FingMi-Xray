#!/usr/bin/env python3
"""Fail-closed local MPV/FFmpeg producer handoff; not an AAR, APK or trust signature."""
import hashlib
import json
import re
import sys
from pathlib import Path

ABIS = {"armeabi-v7a": (1, 40), "arm64-v8a": (2, 183)}
MODES = {**ABIS, "linux-host": (2, 62)}
FF_LIBS = ("libffmpeg.so", "libffmpegJNI.so")
MPV_LIBS = ("libass.so", "libmpv.so", "libplacebo.so")
PROFILES = {(0, 0): "default", (1, 0): "mpegts", (0, 1): "spdif", (1, 1): "mpegts+spdif"}
FLAGS = ("MPEGTS_DEMUXER", "SPDIF_MUXER")
FP = "FCF986EA15E6E293A5644F10B4322F04D67658D8"
FF_SOURCE = "8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac"
MPV_SOURCE = "ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209"
RECEIPT = "AV-COHORT.json"

class Refused(ValueError):
    pass

def need(condition, reason):
    if not condition:
        raise Refused(reason)

def child(root, rel):
    p = (root / rel).resolve(strict=True)
    need(p.is_relative_to(root) and p.is_file(), "producer path escaped: " + rel)
    return p

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def manifest(root, rel, paths):
    result = {}
    wanted = set(paths)
    for line in child(root, rel).read_text().splitlines():
        cols = line.split()
        need(len(cols) == 2 and re.fullmatch("[0-9a-f]{64}", cols[0]), "invalid manifest row: " + rel)
        h, name = cols
        need(name not in result and name in wanted, "unexpected path in " + rel + ": " + name)
        result[name] = h
    need(set(result) == wanted, "incomplete manifest: " + rel)
    return result

def elf(root, rel, abi):
    p = child(root, rel)
    width, machine = MODES[abi]
    with p.open("rb") as src:
        h = src.read(64)
    need(len(h) >= 52 and h[:7] == b"\x7fELF" + bytes((width, 1, 1)) and
        int.from_bytes(h[16:18], "little") == 3 and
        int.from_bytes(h[18:20], "little") == machine, "wrong ELF architecture: " + rel)
    return digest(p)

def flags(root, abi):
    s = child(root, abi + "/config_components.h").read_text()
    out = []
    for name in FLAGS:
        m = re.findall(r"^#define CONFIG_" + name + r" ([01])$", s, re.MULTILINE)
        need(len(m) == 1, "missing or duplicate FFmpeg option " + abi + "/" + name)
        out.append(int(m[0]))
    return tuple(out)

def receipt(ff, mpv, ndk):
    a = manifest(ff, "SHA256SUMS", [abi+"/"+lib for abi in ABIS for lib in FF_LIBS])
    b = manifest(mpv, "SHA256SUMS", [abi+"/prefix/lib/"+lib for abi in ABIS for lib in MPV_LIBS])
    snapshots = manifest(mpv, "ffmpeg-input-SHA256SUMS", [abi+"/libffmpeg.so" for abi in MODES])
    initial = flags(ff, "armeabi-v7a")
    need(all(flags(ff, abi) == initial for abi in MODES), "mismatched actual FFmpeg profiles across targets")
    for name, bit in zip(("FFMPEG_MPEGTS", "FFMPEG_SPDIF"), initial):
        if (ff / name).exists() or bit:
            need(child(ff, name).read_text().strip() == str(bit), "FFmpeg mode receipt mismatch: " + name)
    sig = child(ff, "source.receipt")
    need(re.search(r"^\[GNUPG:\] VALIDSIG "+FP+" ", sig.read_text(), re.MULTILINE) is not None,
         "missing upstream FFmpeg signing fingerprint")
    need(digest(child(ff,"sources/ffmpeg-8.1.4.tar.xz"))==FF_SOURCE and
         digest(child(mpv,"ffmpeg/ffmpeg-8.1.4.tar.xz"))==FF_SOURCE and
         digest(child(mpv,"source-inputs/mpv-0.41.0.tar.gz"))==MPV_SOURCE, "unapproved source tar")
    need("Pkg.Revision = 30.0.16248370" in child(ndk,"source.properties").read_text().splitlines(), "unapproved NDK revision")
    result = {"schema":"fingmi593-native-av-cohort-v1","profile":PROFILES[initial],
        "components":{"ffmpeg":{"version":"8.1.4","sourceSHA256":FF_SOURCE,"signedReceiptSHA256":digest(sig)},
                      "mpv":{"version":"0.41.0","sourceSHA256":MPV_SOURCE,
                             "sourcePatchReceiptSHA256":digest(child(mpv,"MPV_SOURCE_PATCH_SHA256SUMS"))},
                      "ndk":{"revision":"30.0.16248370","sourcePropertiesSHA256":digest(child(ndk,"source.properties"))}},
        "activeOptions":dict(zip(FLAGS,initial)), "bindings":{}}
    for abi in MODES:
        rel=abi+"/libffmpeg.so"
        h=elf(ff,rel,abi)
        need(h==snapshots[rel]==elf(mpv,"ffmpeg/"+rel,abi),"mixed FFmpeg/libmpv producer at "+abi)
        if abi not in ABIS:
            result["hostFFmpegSHA256"]=h
            continue
        items = {}
        for name in FF_LIBS:
            src=abi+"/"+name
            items[name]=elf(ff,src,abi)
            need(items[name]==a[src],"FFmpeg producer manifest mismatch: "+src)
        for name in MPV_LIBS:
            src=abi+"/prefix/lib/"+name
            items[name]=elf(mpv,src,abi)
            need(items[name]==b[src],"MPV producer manifest mismatch: "+src)
        rt=manifest(mpv,abi+"/cxx-runtime-SHA256SUMS",["libc++_shared.so"])
        triple="aarch64-linux-android" if abi=="arm64-v8a" else "arm-linux-androideabi"
        crt="toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/"+triple+"/libc++_shared.so"
        items["libc++_shared.so"]=elf(ndk,crt,abi)
        need(items["libc++_shared.so"]==rt["libc++_shared.so"],"mixed Android C++ runtime at "+abi)
        result["bindings"][abi]={"libraries":items,
            "ffmpegConfigSHA256":digest(child(ff,abi+"/config_components.h")),
            "compiledMpvConfigSHA256":digest(child(mpv,abi+"/mpv/config.h")),
            "libassStaticInputsSHA256":digest(child(mpv,abi+"/libass-input-SHA256SUMS"))}
    req=("ANDROID_AUDIOTRACK_MODE","POSTCLIP_PCM_MODE","OWNED_SEGMENT_MODE","FRAME_TAG_MODE")
    marker = {k:child(mpv,k).read_text().strip() if (mpv/k).exists() else "0" for k in req}
    need(all(v in ("0","1") for v in marker.values()), "malformed MPV capability marker")
    if initial!=(0,0):
        need(all(v=="1" for v in marker.values()), "opt-in needs existing AudioTrack, PCM, segment and frame guards")
    result["mpvCapabilities"]=marker
    return result

def canonical(payload):
    return (json.dumps(payload, sort_keys=True, separators=(",",":"))+"\n").encode()

def main(argv):
    cmd, *args=argv[1:]
    if cmd in ("seal","admit"):
        need(len(args)==(3 if cmd=="seal" else 5),"invalid seal/admit parameters")
        ff,mpv,ndk=(Path(a).resolve(strict=True) for a in args[:3])
        value=receipt(ff,mpv,ndk)
        data=canonical(value)
        if cmd=="seal":
            (mpv/RECEIPT).write_bytes(data)
        else:
            profile,approved=args[3:]
            need(profile==value["profile"],"selected native profile does not match the producer")
            legacy=profile=="default" and not (mpv/RECEIPT).exists() and not approved
            if not legacy:
                need(child(mpv,RECEIPT).read_bytes()==data,"native cohort receipt mismatches actual inputs")
                if profile!="default" or approved:
                    need(re.fullmatch("[0-9a-f]{64}",approved) is not None and
                         hashlib.sha256(data).hexdigest()==approved,"explicit opt-in cohort approval required")
        print(hashlib.sha256(data).hexdigest())
    elif cmd=="stage":
        need(len(args)==4,"invalid staging parameters")
        p,approved,abi,out=args
        payload=Path(p).read_bytes()
        need(hashlib.sha256(payload).hexdigest()==approved,"approved receipt changed after admission")
        value=json.loads(payload)
        need(value.get("schema")=="fingmi593-native-av-cohort-v1" and abi in ABIS,"invalid stage receipt")
        paths=value["bindings"][abi]["libraries"]
        out=Path(out).resolve(strict=True)
        expected=set(FF_LIBS+MPV_LIBS+("libc++_shared.so",))
        needed = {n:elf(out,n,abi) for n in sorted(expected)}
        need(paths==needed, "staged native cohort differs from the approved bytes at "+abi)
    else:
        raise Refused("unknown native cohort command")

if __name__=="__main__":
    try:
        main(sys.argv)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        sys.exit("BLOCKED_593_NATIVE_COHORT: "+str(exc))
