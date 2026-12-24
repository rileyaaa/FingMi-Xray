"""Run exact TV resolver selection and Settings label methods with stored synthetic bean values only.
No actual resolver transport, persistent setting writes, or Android execution.
"""
import hashlib
from pathlib import Path
import subprocess, sys
from tempfile import TemporaryDirectory
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UI = Path("app/src/leanback/java/com/fongmi/android/tv/ui")
BEAN = Path("catvod/src/main/java/com/github/catvod/bean/Doh.java")
PINS = {UI / "activity/SettingActivity.java":"6fba3bfbd1564fdd2da3dbee04e1c39cc891e6b7",
        UI / "adapter/DohAdapter.java":"962fb018f77215ae9c9285d1f3c96196bc5a6657"}
def digest(body):
    return hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body,usedforsecurity=False).hexdigest()
def method(code, signature, optional=False):
    pos=code.find(signature)
    if pos<0 and optional:return ""
    assert pos>=0,signature
    end=code.index("{",pos)
    depth=1
    while depth:
        end+=1
        depth += (code[end]=="{")-(code[end]=="}")
    return code[pos:end+1]
def run(base, baseline):
    files={}
    for path,pin in PINS.items():
        raw=(base/path).read_bytes()
        if baseline:assert digest(raw)==pin
        files[path.name]=raw.decode()
    bean=(ROOT/BEAN).read_bytes()
    assert digest(bean)=="bca36dc98a611b219fd46a5089520751cc14afa0"
    code=bean.decode()
    bmethods="\n".join(method(code,s) for s in ("public String getName()", "public String getUrl()", "public List<String> getIps()", "public boolean equals(", "public int hashCode()"))
    adapter=files["DohAdapter.java"]
    amethods="\n".join(method(adapter,s,optional=s.startswith("public static")) for s in ("public void setSelect(", "public int getSelect()", "public static int findEffectiveSelection("))
    sample=(HERE/"choice-dialog-owner/ResolverDisplay.java.in").read_text().replace("@@BEAN@@",bmethods).replace("@@ADAPTER@@",amethods).replace("@@SETTING@@",method(files["SettingActivity.java"],"private String getDohName()"))
    assert "@@" not in sample
    with TemporaryDirectory(prefix="tv593-resolver-display-") as scratch:
        p=Path(scratch)/"ResolverDisplay.java";p.write_text(sample)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(p)],check=True,timeout=30)
        assert int.from_bytes((Path(scratch)/"ResolverDisplay.class").read_bytes()[6:8],"big")==61
        res=subprocess.run(["java","-cp",scratch,"ResolverDisplay"],capture_output=True,text=True,timeout=10)
        print(res.stdout,end="")
        if res.stderr:print(res.stderr);return 5
        expected="TV_RESOLVER_DISPLAY 7/10 FAILURES changed_bootstrap,changed_label_and_bootstrap,duplicate_same_effective_saved_label" if baseline else "TV_RESOLVER_DISPLAY 10/10 FAILURES "
        return 0 if expected in res.stdout and res.returncode==(2 if baseline else 0) else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run(ROOT,False))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run(Path(sys.argv[2]),True))
