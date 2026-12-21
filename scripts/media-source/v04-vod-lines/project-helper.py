"""Add only two bounded read-only line observations to the existing test helper."""
from pathlib import Path
import argparse, hashlib, runpy

HERE=Path(__file__).resolve().parent
SCOPE="tv-vod-line-fallback"
SCHEMA=("V04_LINE_FLAGS","V04_LINE_PICTURE")
FILES=("FlagStrip.java","FlagStripRead.java","LinePixels.java","LineRead.java","V04FullscreenOwner.java")
PROJECT="711f0f2c3b99db4e716ed7919a9ff49113030135"
OWNER_SOURCE="ae346010f28094b2ac3307fcf7552815c3a98220"
BUILDER="7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"

def check(c,reason):
    if not c:raise ValueError(reason)

def get(p):
    check(p.is_file() and not p.is_symlink() and p.stat().st_size<96000,"V04_SOURCE_SCOPE")
    return p.read_bytes()

def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()

def unique(s,a,b,label):
    check(s.count(a)==1,label)
    return s.replace(a,b,1)

def source_scope(leaf):
    raw=get(leaf)
    check(blob(raw)==OWNER_SOURCE,"V04_PUBLIC_OWNER_PIN")
    code=raw.decode()
    head=code[:code.index("/** Normal, bounded")].splitlines()
    # Scope and hidden window validation only. The original D-pad actuator
    # imports/methods do not participate in these two read-only modes.
    head=[x for x in head if not any(y in x for y in ("android.graphics.Bitmap","android.os.SystemClock",
                                                       "android.view.InputDevice","android.view.KeyEvent","java.util.Set"))]
    methods=[]
    for s in ("static Rect bounds","private static boolean owner","private static boolean within",
              "private static List<AccessibilityNodeInfo> ids","private static AccessibilityNodeInfo one",
              "private static boolean fills","static Scope scope","static Hidden hidden"):
        start=code.index("\n  "+s)
        end=code.index("\n  }\n",start)+4
        methods.append(code[start:end])
    rec=code[code.index("  record Scope"):code.index("  record Strip")]
    rec+="  record Hidden(Scope scope,AccessibilityNodeInfo focused) {}\n"
    values=("\n".join(head)+"\nfinal class V04FullscreenOwner {\n"+
           '  private static final String PACKAGE="com.fongmi.android.tv";\n'+
           '  private static final String PREFIX=PACKAGE+":id/";\n'+
           '  private static final int LIMIT=1200;\n'+rec+"\n".join(methods)+"\n}\n")
    check(not any(x in values for x in ("injectInputEvent","takeScreenshot","navigate(","KeyEvent")),
          "V04_PUBLIC_OWNER_SCOPE")
    return values.encode()

def project(base,out):
    base,out=Path(base),Path(out)
    check(base.is_dir() and not base.is_symlink() and not out.exists(),"V04_HELPER_PROJECTION")
    scale=base/"p05-tv-aspect/project-scale.py"
    check(blob(get(scale))==PROJECT,"V04_HELPER_BASE_PROJECTION_PIN")
    seals=runpy.run_path(str(scale))["BASE"]
    original=base/"media-proof-helper"
    files={name:get(original/name) for name in seals}
    check(all(blob(files[name])==sig for name,sig in seals.items()),"V04_HELPER_BASE_PIN")
    whole=files["WholeProof.java"].decode()
    whole=unique(whole,'"ENGINE_SWITCH_MPV",','"V04_LINE_FLAGS","V04_LINE_PICTURE","ENGINE_SWITCH_MPV",',
                 "V04_HELPER_ALLOWED_MODE")
    whole=unique(whole,"            else if(gridPhase)done=readFrameGrid(ui);",
                 '''            else if("V04_LINE_FLAGS".equals(mode)||"V04_LINE_PICTURE".equals(mode)){
                boolean flags="V04_LINE_FLAGS".equals(mode);
                String reply=flags?FlagStripRead.stable(ui):org.fingmi593.wholeproof.LineRead.observe(ui);
                if(reply!=null){mark(reply);done=!flags||reply.startsWith("V04_LINE_STRIP_READY;");}
                else mark("V04_LINE_UNWITNESSED");
            }
            else if(gridPhase)done=readFrameGrid(ui);''',"V04_HELPER_DISPATCH")
    files["WholeProof.java"]=whole.encode()
    files["V04FullscreenOwner.java"]=source_scope(base/"p05-tv-aspect/ScaleReader.java")
    for name in FILES[:-1]:files[name]=get(HERE/"ui"/name)
    check(files["LineRead.java"].count(b"ScaleReader.hidden")==4,"V04_READ_ONLY_GENERATION")
    files["LineRead.java"]=files["LineRead.java"].replace(b"ScaleReader.hidden",b"V04FullscreenOwner.hidden")
    check(files["LineRead.java"].count(b"V04FullscreenOwner.hidden")==4 and b"ScaleReader.hidden" not in files["LineRead.java"],
          "V04_OWNER_REPLACEMENT")
    out.mkdir(mode=0o700)
    for n,v in files.items():(out/n).write_bytes(v)
    return len(files)

def build(gate,sdk,work,*,base,scope):
    check(scope==SCOPE,"V04_HELPER_BUILD_SCOPE")
    base,work=Path(base),Path(work)
    check(work.is_dir() and not work.is_symlink(),"V04_HELPER_BUILD_WORK")
    builder=base/"tv-ci-media-helper.py";raw=get(builder)
    check(blob(raw)==BUILDER,"V04_HELPER_BUILDER_PIN")
    src=work/"v04-line-helper-source";project(base,src)
    text=unique(raw.decode(),'"RepeatAndroid.java","RedrawRows.java"',
            '"RepeatAndroid.java","RedrawRows.java",'+",".join('"'+n+'"' for n in FILES),"V04_HELPER_NAMES")
    isolated={"__name__":"v04_normal_readonly_helper","__file__":str(builder)}
    exec(compile(text,str(builder),"exec"),isolated)
    check(isolated["MAX_HELPER"]==128*1024,"V04_HELPER_SIZE_CAP")
    isolated["SOURCE"]=src
    before=isolated["verify_code"]
    def verify(code,compiled):
        before(code,compiled)
        for token in (*SCHEMA,"V04_LINE_PICTURE_PRIVATE;","V04_LINE_STRIP_READY;"):
            check(token.encode() in code,"V04_HELPER_DEX_WITNESS")
    isolated["verify_code"]=verify
    return isolated["build"](gate,sdk,work)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("base",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    print("V04_READ_ONLY_HELPER_PROJECTION",project(a.base,a.output),"sources; no manifest, signing, APK or Android")
