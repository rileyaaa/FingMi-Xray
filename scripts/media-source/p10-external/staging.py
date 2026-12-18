"""Opt-in P10 companion handoff for the existing disposable TV signer; not a CI lane."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
PACKAGE="org.fingmi593.p10atlas"
APK="p10-fixture.apk"
STAMP="p10-fixture.json"
CAP=250000
ABI="arm64-v8a"
MEMBERS={"AndroidManifest.xml","resources.arsc","classes.dex","res/raw/p10_control.mp4"}

def need(ok,code):
    if not ok:raise ValueError(code)

def digest(body):
    return hashlib.sha256(body).hexdigest()

def movie_parts():
    return runpy.run_path(str(HERE/"build.py"))["verify_inputs"]()

def contents(body,movie):
    need(0<len(body)<=CAP and body.startswith(b"PK\x03\x04"),"P10_COMPANION_ARCHIVE")
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            files=z.infolist()
            need(len(files)==len(MEMBERS) and {p.filename for p in files}==MEMBERS and
                 all(0<p.file_size<=CAP and not p.is_dir() and not (p.flag_bits&1) for p in files),
                 "P10_COMPANION_INVENTORY")
            parts={p.filename:z.read(p) for p in files}
    except zipfile.BadZipFile:
        raise ValueError("P10_COMPANION_ARCHIVE") from None
    need(parts["res/raw/p10_control.mp4"]==movie and parts["classes.dex"].startswith(b"dex\n")
         and parts["AndroidManifest.xml"].startswith(b"\x03\x00\x08\x00"),"P10_COMPANION_CONTENT")
    return parts

def identity(ci,who):
    ci["exact_identity"](who)
    need(who["attempt"]=="1","P10_COMPANION_ATTEMPT")

def stock(ci,pair,who):
    if pair.name=="media-pair":
        apk,sha=ci["staged_media"](pair,who)
    else:
        need(pair.name in ("pair","test-pair"),"P10_STOCK_LAYOUT")
        ci["exact_dir"](pair)
        pins=ci["signed_pair"](pair,who,media=False)
        products=set(pins)
        need(products=={"arm64-v8a","armeabi-v7a"},"P10_STOCK_LAYOUT")
        leaves={x+".apk" for x in products}|{"signed-pair.json","media-helper.apk","media-helper.json"}
        observed={child.name for child in pair.iterdir()}
        need(observed in (leaves,leaves|{"p10-companion"}),"P10_STOCK_LAYOUT")
        apk=pair/(ABI+".apk")
        body=ci["read_fixed"](apk,192<<20)
        sha=pins[ABI]
        need(body.startswith(b"PK\x03\x04") and digest(body)==sha,"P10_STOCK_ARM64_EXPECTED")
    need(apk==pair/(ABI+".apk") and re.fullmatch(r"[0-9a-f]{64}",sha) is not None,
         "P10_STOCK_ARM64_EXPECTED")
    return sha

def layout(bundle,pair):
    # The existing full job stages into work/pair, then moves that directory
    # atomically to test-pair. Keep the two APK identities together across it.
    root=pair.parent if pair.name=="media-pair" else pair
    return bundle.name=="p10-companion" and bundle.parent==root and root.resolve()==root

def tag(who,stock_sha,body):
    return {"identity":who,"abi":ABI,"stock":stock_sha,"companion":digest(body),
            "size":len(body),"package":PACKAGE,"min_sdk":30}

def verify(ci,bundle,pair,who):
    """Before emulator launch, admit only a complete private same-run pair."""
    identity(ci,who)
    ci["exact_dir"](bundle)
    need(layout(bundle,pair) and {p.name for p in bundle.iterdir()}=={APK,STAMP},"P10_COMPANION_LAYOUT")
    note=ci["read_fixed"](bundle/STAMP,512)
    body=ci["read_fixed"](bundle/APK,CAP)
    contents(body,movie_parts())
    stock_sha=stock(ci,pair,who)
    need(note==ci["canonical"](tag(who,stock_sha,body)),"P10_COMPANION_RECEIPT")
    return bundle/APK,stock_sha,digest(body)

def _sign(ci,gate,*,bundle,pair,who,unsigned,key,cert):
    """Only inside the current TV signer's temp-key lifetime, after its staged stock checks.

    `unsigned` is solely the output of the sidecar's pinned build.py. This function
    is not a builder, signer entry point, device command, upload, or workflow.
    """
    identity(ci,who)
    need(layout(bundle,pair) and bundle.parent.is_dir() and not os.path.lexists(bundle),
         "P10_COMPANION_LAYOUT")
    stock_sha=stock(ci,pair,who)
    fingerprint=digest(cert.read_bytes())
    gate.verify_signature(pair/(ABI+".apk"),fingerprint)
    need(unsigned.parent.resolve()==unsigned.parent and unsigned.is_file() and not unsigned.is_symlink()
         and 0<unsigned.stat().st_size<=CAP,"P10_COMPANION_UNSIGNED")
    movie=movie_parts()
    before=contents(unsigned.read_bytes(),movie)
    with tempfile.TemporaryDirectory(prefix=".p10-stage-",dir=pair.parent) as outer:
        stage=Path(outer)/"p10-companion"
        stage.mkdir(mode=0o700)
        target=stage/APK
        gate.call("Sign owned synthetic P10 helper with the one-run test key",
                  gate.java,"-jar",gate.tools/"lib/apksigner.jar","sign","--key",key,
                  "--cert",cert,"--v1-signing-enabled","false","--v2-signing-enabled","true",
                  "--v3-signing-enabled","false","--v4-signing-enabled","false","--out",target,unsigned)
        target.chmod(0o600,follow_symlinks=False)
        gate.verify_signature(target,fingerprint)
        gate.verify_alignment(target)
        body=ci["read_fixed"](target,CAP)
        need(contents(body,movie)==before and {p.name for p in stage.iterdir()}=={APK},
             "P10_COMPANION_PAYLOAD_CHANGED")
        raw=ci["canonical"](tag(who,stock_sha,body))
        need(len(raw)<=512 and not os.path.lexists(bundle),"P10_COMPANION_RECEIPT")
        with os.fdopen(os.open(stage/STAMP,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as out:
            out.write(raw)
        stage.rename(bundle)
    return verify(ci,bundle,pair,who)


def prepare(ci,gate,*,bundle,pair,who,key,cert):
    """Build only from this checkout's exact sidecar and existing SDK, then stage."""
    identity(ci,who)
    need(layout(bundle,pair) and not os.path.lexists(bundle),
         "P10_COMPANION_LAYOUT")
    stock(ci,pair,who)
    sdk=gate.tools.parents[1]
    need(gate.tools==sdk/"build-tools/37.0.0","P10_COMPANION_TOOLCHAIN")
    with tempfile.TemporaryDirectory(prefix=".p10-build-",dir=pair.parent) as root:
        unsigned=Path(root)/"p10-unsigned.apk"
        proc=subprocess.run([sys.executable,"-I","-B",str(HERE/"build.py"),
                            "--java",str(gate.java),
                            "--android-jar",str(sdk/"platforms/android-37.0/android.jar"),
                            "--build-tools",str(gate.tools),"--output",str(unsigned)],
                            check=False,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            env={"PATH":str(gate.java.parent)+":/usr/bin:/bin"},timeout=180)
        need(proc.returncode==0 and proc.stdout.strip()==b"P10_UNSIGNED_READY; NO SIGNING OR INSTALL",
             "P10_COMPANION_BUILD_UNAVAILABLE")
        return _sign(ci,gate,bundle=bundle,pair=pair,who=who,unsigned=unsigned,key=key,cert=cert)


def scratch(ci,temp,who):
    identity(ci,who)
    need(temp.is_dir() and temp.resolve()==temp,"P10_PRIVATE_WORKSPACE")
    private=temp/"tv-external-search-work"
    private.mkdir(mode=0o700)
    with os.fdopen(os.open(private/".owner.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as f:
        f.write(ci["canonical"](who))
    return private

def cleanup(ci,temp,who):
    identity(ci,who)
    need(temp.is_dir() and temp.resolve()==temp and shutil.rmtree.avoids_symlink_attacks,
         "P10_PRIVATE_WORKSPACE")
    work=temp/"tv-external-search-work"
    pair=temp/"test-pair"
    victims=[]
    if os.path.lexists(work):
        ci["exact_dir"](work)
        need(ci["read_fixed"](work/".owner.json",512)==ci["canonical"](who),"P10_PRIVATE_CLEANUP_OWNER")
        victims.append(work)
    if os.path.lexists(pair):
        ci["exact_dir"](pair)
        ci["signed_pair"](pair,who,media=False)
        ci["exact_dir"](pair/"p10-companion")
        victims.append(pair)
    for path in victims:shutil.rmtree(path)

if __name__=="__main__":
    lane=runpy.run_path(str(HERE.parent/"tv-ci-lane.py"))
    need(sys.argv==[__file__,"cleanup"] or len(sys.argv)==2 and sys.argv[1]=="cleanup",
         "P10_PRIVATE_CLEANUP_COMMAND")
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_JOB")=="android-test"
         and lane["tv_external_search"](HERE.parents[2]),"P10_PRIVATE_CLEANUP_SCOPE")
    ci=runpy.run_path(str(HERE.parent/"tv-ci-receipt.py"))
    temp=Path(os.environ["RUNNER_TEMP"]).absolute()
    cleanup(ci,temp,ci["identity"](os.environ))
    print("P10_OWNED_TEST_PAIR_AND_KEY_WORKSPACE_CLEAN")
