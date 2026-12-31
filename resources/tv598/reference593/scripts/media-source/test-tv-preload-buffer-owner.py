"""Actual TV preference activities and dialog callbacks, with ordinary synthetic UI doubles.
No device, protected player code, network or package/signing operation."""
from pathlib import Path
import re, subprocess, sys
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
TV=Path("app/src/leanback/java/com/fongmi/android/tv/ui")
SET=Path("app/src/main/java/com/fongmi/android/tv/setting")
def whole(root, path, cls):
    s=(root/path).read_text()
    m=re.search(r"(?m)^(?:public )?(?:final )?class "+cls+r"\b",s)
    assert m,cls
    return "static "+s[m.start():]
def member(s, sig):
    i=s.index(sig)
    j=s.index("{",i)
    depth=1
    k=j+1
    while depth:
        if s[k]=="{": depth+=1
        if s[k]=="}": depth-=1
        k+=1
    return s[i:k]
def build(root):
    text=(HERE/"preload-buffer-owner/Journey.java.in").read_text()
    for cls in ("SettingPreloadActivity","BufferDialog","PreloadDialog","TvPlaybackSheetLaunch","TvPreferenceDialogOwner","PreloadSetting","PlayerSetting"):
        path=(SET if cls.endswith("Setting") else TV/("activity" if cls.endswith("Activity") else "dialog"))/(cls+".java")
        text=text.replace("@@"+cls+"@@",whole(root,path,cls))
    p=(root/TV/"activity/SettingPlayerActivity.java").read_text()
    methods=["private void setEngine(","private void onBuffer(","public void setBuffer(","private void setVisible(","private void updateOptionColumn(","private void rememberOptionColumn(","protected void onResume(","private void refresh(","private void updateEngine("]
    if "private boolean canEditBuffer(" in p:methods.append("private boolean canEditBuffer(")
    for sig in ("private void retireEngineInput(", "protected void onPause(", "public void onWindowFocusChanged("):
        if sig in p: methods.append(sig)
    text=text.replace("@@PLAYER_METHODS@@","\n".join(member(p,s) for s in methods))
    assert "@@" not in text
    with TemporaryDirectory(prefix="tv-preload-buffer-local-") as d:
        src=Path(d)/"Journey.java";src.write_text(text)
        # Product settings use JDK 21 Math.clamp as in the locked toolchain.
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","21","-target","21","-d",d,str(src)],check=True,timeout=30)
        r=subprocess.run(["java","-cp",d,"Journey"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="");print(r.stderr,end="",file=sys.stderr)
        return r.returncode
if __name__=="__main__":
    assert len(sys.argv)<=2
    raise SystemExit(build(Path(sys.argv[1]).resolve() if len(sys.argv)==2 else ROOT))
