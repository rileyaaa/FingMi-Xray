#!/usr/bin/env python3
"""Ordinary TV grouped-search ownership, page lifecycle and normal selection.
Executes current CollectActivity/CollectFragment Java methods. Android/UI/HTTP are
doubles, not an Android result. No external service, account, or media.
"""
from pathlib import Path
import argparse, hashlib, re, subprocess, tempfile

HERE=Path(__file__).resolve().parent
def method(source, name, optional=False, signature=None):
    pat=r"(?m)^    (?:(?:private|public|protected|static|final) )*[\w<>, ?\[\].]+ "+name+(signature or r"\([^\n]*\)")+r" \{"
    found=list(re.finditer(pat,source))
    if not found and optional:return ""
    assert len(found)==1,(name,len(found))
    m=found[0];depth=0
    for j in range(m.end()-1,len(source)):
        depth+=(source[j]=="{")-(source[j]=="}")
        if depth==0:return source[m.start():j+1]
    raise AssertionError(name)

def run(root, baseline):
    if (root/"CollectActivity.java").is_file():
        a=(root/"CollectActivity.java").read_text()
        f=(root/"CollectFragment.java").read_text()
    else:
        tv=root/"app/src/leanback/java/com/fongmi/android/tv/ui"
        a=(tv/"activity/CollectActivity.java").read_text()
        f=(tv/"fragment/CollectFragment.java").read_text()
    if baseline:
        def blob(text):
            raw=text.encode("utf-8")
            return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw,usedforsecurity=False).hexdigest()
        assert blob(a)=="a75315ea7e0391c51064fd1f7b0d431791acd39d"
        assert blob(f)=="4477563c5d62416e96f88b31a7290141a3faf7e9"
    actual=a[a.index("    class PageAdapter extends FragmentStatePagerAdapter"):a.rfind("}")]
    activity="\n".join(method(a,n,True) for n in (
        "onNewIntent","publishGroups","searchableSites","setSites","currentCatalog","ownsSearch",
        "ownsSearchSite","restartIfNeeded","onPostResume","onConfigEvent","setPager","search","onChildSelected","onBackInvoked","onDestroy"
    ))
    fragment="\n".join(method(f,n,True) for n in (
        "newInstance","getKeyword","setCollect","ownsSearch","ownsChoice","setViewModel","checkLastSize",
        "createVideoRow","onItemClick","onLongClick","onLoadMore","onDestroyView"
    ))
    fragment+="\n"+method(f,"addVideo",signature=r"\(Collect collect\)")+"\n"+method(f,"addVideo",signature=r"\(List<Vod> items\)")
    runnable=a[a.index("    private final Runnable mRunnable ="):a.index("    @Override\n    protected void onBackInvoked()")].strip()
    refresh=re.search(r"(?ms)^    private final Runnable mRefreshSearchOwner = .*?^    \};",a)
    lifecycle=refresh.group() if refresh else "final Runnable mRefreshSearchOwner=()->{};"
    code=(HERE/"Harness.java.in").read_text().replace("@@ACTIVITY@@",activity).replace("@@PAGER@@",actual).replace("@@FRAGMENT@@",fragment).replace("@@NAV@@",runnable).replace("@@REFRESH@@",lifecycle)
    # The base version lacks a product lifecycle callback, so the platform
    # doubles supply the parent behavior rather than inventing a product path.
    if baseline:
        code=code.replace("h.onConfigEvent(new ConfigEvent(true));","h.platformConfigEvent();")
    else:
        assert "public boolean ownsSearch(Object owner)" in a and "private boolean ownsChoice(Vod item)" in f
    with tempfile.TemporaryDirectory(prefix="tv593-collect-catalog-") as tmp:
        d=Path(tmp); src=d/"SearchJourney.java";src.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8","-source","17","-target","17","-d",d,src],check=True,timeout=35)
        res=subprocess.run(["java","-cp",d,"SearchJourney"],capture_output=True,text=True,timeout=15)
        print(res.stdout,end="")
        if res.stderr:print(res.stderr,end="")
        if baseline:return 0 if res.returncode==2 and "TV_COLLECT_CATALOG_JOURNEY 14/41" in res.stdout else 1
        return res.returncode

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=HERE.parents[2]);p.add_argument("--baseline",action="store_true")
    args=p.parse_args();raise SystemExit(run(args.root,args.baseline))
