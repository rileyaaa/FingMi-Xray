"""Build and attest a test-only UiAutomation helper with the existing one-run signing key."""
from pathlib import Path
import re
import subprocess as sp
import zipfile

SOURCE=Path(__file__).resolve().with_name("media-proof-helper")
PACKAGE="org.fingmi593.wholeproof"
MAX_HELPER=128*1024

def check(ok,label):
    if not ok:raise ValueError(label)

def verify(tree, members):
    check(PACKAGE in tree and not re.search(r"\bE: (activity|service|receiver|provider|uses-permission)\b",tree) and
          re.search(r":testOnly\(0x[0-9a-f]+\)=true\b",tree) and
          re.search(r":allowBackup\(0x[0-9a-f]+\)=false\b",tree) and
          re.search(r":useEmbeddedDex\b",tree) is None and
          'E: instrumentation ' in tree and ".WholeProof" in tree and
          len(members)==len(set(members)) and "classes.dex" in members and
          not any(k.endswith(".so") for k in members),"MEDIA_HELPER_MANIFEST")

def verify_code(code, generated):
    check(code == generated and all(x in code for x in (b"AtlasMKVProof", b"TRACK_CHIP_CLICKED")) and
          all(x not in code for x in (b"vless://", b"trojan://", b"https://", b"ACTION_SET_TEXT")),
          "MEDIA_HELPER_CODE")


def pack_dex(apk, dex):
    # APKs can store compressed bytecode unless the manifest requests
    # embedded DEX. This normal test-only UI helper never does, and has
    # no native payload. Keep the one-run signed APK below the fixed cap.
    with zipfile.ZipFile(apk,"a") as z:
        check("classes.dex" not in z.namelist(),"MEDIA_HELPER_DUPLICATE_DEX")
        z.write(dex,"classes.dex",compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)


def build(gate, sdk, work):
    scratch=work/"helper"
    scratch.mkdir(mode=0o700)
    sdkjar=sdk/"platforms/android-37.0/android.jar"
    def run(*cmd):
        sp.run(cmd,check=True,timeout=40,stdout=sp.PIPE,stderr=sp.PIPE,env={
            "PATH":str(gate.java.parent)+":/usr/bin:/bin","JAVA_HOME":str(gate.java.parents[1])})
    t=gate.tools
    classes,dex=scratch/"classes",scratch/"dex"
    classes.mkdir();dex.mkdir()
    run(gate.java.with_name("javac"),"--release","17","-encoding","UTF-8","-proc:none","-cp",sdkjar,
        "-d",classes,*(SOURCE/p for p in ("WholeProof.java","A04VodFixture.java","ForegroundWindow.java","ChipStrip.java","CuePixels.java", "EngineRemote.java", "GuideRows.java", "BgClock.java", "NumericRemote.java", "VisiblePalette.java", "PagerSurface.java", "FrameGrid.java", "Av1Advertised.java", "GridDiagnostic.java","ReplayGuide.java","LiveLineFacts.java","LiveLineNav.java","CommentTint.java","StorageHint.java", "MpvDecoderPanel.java", "OffsetUi.java", "SkipControlsRead.java",
        "SkipControlAction.java", "SkipRemoteAndroid.java", "ManualV10Mode.java","RepeatAction.java","RepeatAndroid.java","RedrawRows.java")))
    run(gate.java.with_name("jar"),"--create","--file",scratch/"helper.jar","-C",classes,".")
    run(t/"d8","--release","--min-api","30","--lib",sdkjar,"--output",dex,scratch/"helper.jar")
    raw=scratch/"unsigned.apk"
    run(t/"aapt2","link","-I",sdkjar,"-o",raw,"--manifest",SOURCE/"AndroidManifest.xml")
    pack_dex(raw,dex/"classes.dex")
    aligned=scratch/"aligned.apk"
    run(t/"zipalign","-P","16","4",raw,aligned)
    tree=sp.check_output([t/"aapt2","dump","xmltree",aligned,"--file","AndroidManifest.xml"],timeout=15).decode()
    with zipfile.ZipFile(aligned) as z:
        verify(tree,z.namelist())
        code=z.read("classes.dex")
        verify_code(code, (dex/"classes.dex").read_bytes())
    return aligned
