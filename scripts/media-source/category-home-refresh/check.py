#!/usr/bin/env python3
"""TV category refresh and preserved ordinary browse state, exact Java methods.
JDK fixture models only Android view/fragment scheduling and authored category data.
No Android, HTTP, playback engine or external source is executed.
"""
from pathlib import Path
import argparse, re, subprocess, tempfile

HERE=Path(__file__).resolve().parent

def method(s,name,optional=False,signature=None):
    pat=r"(?m)^    (?:(?:private|public|protected|static|final) )*[\w<>, ?\[\].]+? "+name+(signature or r"\([^\n]*\)")+r" \{"
    matches=list(re.finditer(pat,s))
    if not matches and optional:return ""
    if len(matches)!=1:raise AssertionError((name,len(matches)))
    m=matches[0];d=0
    for i in range(m.end()-1,len(s)):
        d+=(s[i]=="{")-(s[i]=="}")
        if d==0:return s[m.start():i+1]
    raise AssertionError(name)

def run(root, baseline=False):
    if (root/"VodActivity.java").exists():
        activity=(root/"VodActivity.java").read_text()
        models=root.parent/"model"
        pager=models/"CategoryPagerAdapter.java"
    else:
        activity=(root/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/VodActivity.java").read_text()
        models=root/"app/src/main/java/com/fongmi/android/tv/bean"
        pager=root/"app/src/main/java/com/fongmi/android/tv/ui/adapter/CategoryPagerAdapter.java"
    constants="\n".join(re.findall(r'(?m)^    private static final String CATEGORY_(?:FILTERS|PROFILE) = "[^"]+";',activity))
    methods=("setContent","copyFilters","getCategoryFilters","hasCurrentCategoryProfile","getKey","getResult",
        "getType","hasCategories","getFragment","initView","setTypes","setPager","rememberHomeCatalog","sameHomeCatalog",
        "sameFilterDefinitions","sameCategoryLayout","categoryIndex","currentCategoryId","applyHomeContent",
        "selectCategory","clearCategorySelection","selectPage","onRefreshEvent","currentHomeEvent","onHomeContentLoaded",
        "scheduleHomeUpdate","applyPendingHomeContent","onPostResume","onPause","onDestroy")
    projected=constants+"\n"+"\n".join(method(activity,n,True) for n in methods)
    model_methods={
        "CLASS":("Class",("getTypeId","getTypeName","getTypeFlag","getFilters","getLand","getCircle","getRatio","copyForCategory","getFilter","setFilter","setSelected","isSelected")),
        "FILTER":("Filter",("getKey","getName","getInit","getValue","copy")),
        "VALUE":("Value",("getN","getV","copy","setSelected","isSelected")),
    }
    source=(HERE/"Harness.java.in").read_text().replace("@@ACTIVITY@@",projected).replace("@@CLEAR@@",method(pager.read_text(),"clearPages"))
    for token,(name,names) in model_methods.items():
        original=(models/(name+".java")).read_text()
        body="\n".join(method(original,n,signature=(r"\(boolean selected\)" if name=="Value" and n=="setSelected" else None)) for n in names)
        source=source.replace("@@"+token+"@@",body)
    if baseline: source=source.replace("final Runnable mApplyHomeUpdate=this::applyPendingHomeContent;","final Runnable mApplyHomeUpdate=()->{};")
    assert "@@" not in source
    with tempfile.TemporaryDirectory(prefix="tv593-category-refresh-") as tmp:
        d=Path(tmp);p=d/"CategoryJourney.java";p.write_text(source)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-encoding","UTF-8","-d",d,p],check=True,timeout=40)
        out=subprocess.run(["java","-cp",d,"CategoryJourney"],capture_output=True,text=True,timeout=15)
        print(out.stdout,end="")
        if out.stderr: print(out.stderr,end="")
        if baseline:return 0 if out.returncode==2 else 1
        return out.returncode

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=HERE.parents[2]);p.add_argument("--baseline",action="store_true");a=p.parse_args()
    raise SystemExit(run(a.root,a.baseline))
