#!/usr/bin/env python3
"""Ordinary TV search input and activity-result lifecycle, no device or speech service."""
from pathlib import Path
import argparse, re, subprocess, tempfile, hashlib, runpy
HERE = Path(__file__).resolve().parent
FILES = runpy.run_path(str(HERE/"speech_doubles.py"))["FILES"]
TV = Path("app/src/leanback/java/com/fongmi/android/tv")
def method(source, name, optional=False, signature=None):
    pattern=r"(?m)^    (?:(?:public|private|protected|static|final) )*[\w<>, ?\[\].]+ "+name+(signature or r"\([^\n]*\)")+r" \{"
    found=list(re.finditer(pattern,source))
    if not found and optional: return ""
    assert len(found)==1,(name,len(found))
    first=found[0]; depth=0
    for j in range(first.end()-1,len(source)):
        depth+=(source[j]=="{")-(source[j]=="}")
        if depth==0:return source[first.start():j+1]
    raise AssertionError(name)

def main(root,baseline):
    paths = [TV/"ui/activity/SearchActivity.java",TV/"ui/custom/CustomMic.java",
             TV/"ui/custom/CustomTextListener.java",Path("app/src/main/java/com/fongmi/android/tv/utils/KeyUtil.java")]
    source,mic,listener,key = [(root/p).read_text() for p in paths]
    if baseline:
        for content,expected in zip((source,mic,listener,key),("bba27929cb7da137046a479382c8770b3e275b33","641236ce2bf4d72dd5a30dbc08c9ee33df1dd09b","3beea9a72302f8ef5cbe2e95e43ea6e1611d5159","19674aa57e6acc58d93f6486b7a4c69661b2a08b")):
            raw=content.encode(); assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==expected
    methods="\n".join(method(source,name,name=="onSaveInstanceState") for name in (
          "getKeyword","empty","initView","onRestoreInstanceState","onSaveInstanceState","initEvent","setKeyword",
          "onItemClick","onSearch","onBackInvoked","onPause","onResume","onDestroy"))
    fields="\n".join(m.group() for m in re.finditer(r"(?m)^    private boolean m(?:OpeningCollect|CollectCovered|RestoringEditor);$",source))
    code=(HERE/"Journey.java.in").read_text().replace("@@FIELDS@@",fields).replace("@@METHODS@@",methods)
    with tempfile.TemporaryDirectory(prefix="tv593-search-session-") as tmp:
        d=Path(tmp)
        for name,data in FILES.items():
            p=d/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data)
        for name,data in zip(("CustomMic.java","CustomTextListener.java","KeyUtil.java","SearchJourney.java"),(mic,listener,key,code)):
            (d/name).write_text(data)
        result=subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8","-source","17","-target","17","-d",str(d),*map(str,d.rglob("*.java"))],timeout=45)
        if result.returncode: return result.returncode
        result=subprocess.run(["java","-cp",str(d),"SearchJourney"],timeout=25)
        return result.returncode
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=HERE.parents[2]);p.add_argument("--baseline",action="store_true")
    a=p.parse_args();raise SystemExit(main(a.root,a.baseline))
