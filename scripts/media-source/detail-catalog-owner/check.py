"""Ordinary catalog detail launch/rebuild, existing singleTop navigation and UI ownership.
Exact TV source methods plus public lifecycle/loader/DB API doubles. No Android,
native executables, actual services, credentials or external network.
"""
from pathlib import Path
import re, runpy, subprocess, tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
VIDEO=ROOT/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java"
BASE=ROOT/"app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java"


def method(source, signature, optional=False):
    match=re.search(r"^    (?:private|public|protected)(?: static)? [\w<>]+ "+signature+r"\(",source,re.M)
    if optional and match is None:return ""
    assert match,signature
    begin=source.index("{",match.start());i=begin+1;depth=1
    while depth:
        depth+=(source[i]=="{")-(source[i]=="}"); i+=1
    return source[match.start():i]


def no_suffix(source, name, until):
    text=method(source,name)
    assert text.count(until)==1
    return text[:text.index(until)]+"\n    }"


def main():
    src=VIDEO.read_text()
    generator=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
    base=BASE.read_text()
    lifecycle=generator.get("tv_catalog_playback_lifecycle")
    out=lifecycle(base) if lifecycle else base
    # Ordinary ownership hooks only. The other foreground, transport and
    # renderer calls in the product's onStart/onResume are not part of this test.
    fields="\n".join(line for line in src.splitlines() if re.match(r"    private (?:static final String (?:EXTRA_DETAIL_CATALOG|STATE_DETAIL_CATALOG_BOUND|STATE_EXTERNAL_DOCUMENT)|Integer detailCatalogId)",line))
    methods="\n".join(method(src,name,name in {"catalogForIntent","restoreDetailCatalog","saveDetailCatalog","ownsDetailCatalog","closeIfCatalogRetired","mayActivatePlayback"})
        for name in ("createIntent","putPic","getName","getKey","getId","isSameVideo",
            "catalogForIntent","restoreDetailCatalog","saveDetailCatalog","ownsDetailCatalog","closeIfCatalogRetired","mayActivatePlayback",
            "getHistoryKey","initView","onNewIntent","onSaveInstanceState","saveHistory","canKeep","prepareSource","usePushId","isHostFinishing","onRefreshEvent"))
    # createIntent is overloaded; project the exact 5-argument form.
    actual=re.search(r"^    private static Intent createIntent\(Activity activity, String key, String id, String name, String pic\)",src,re.M)
    assert actual
    begin=src.index("{",actual.start());i=begin+1;depth=1
    while depth:
        depth+=(src[i]=="{")-(src[i]=="}");i+=1
    methods=methods.replace(method(src,"createIntent"),src[actual.start():i],1)
    methods+="\n"+no_suffix(src,"onStart","        fingmiPipe.restoreParked(isBindingOwner());")
    methods+="\n"+no_suffix(src,"onResume","        if (trafficRequiresBinding")
    basemethods="\n".join(method(out,name,name=="mayActivatePlayback") for name in ("mayActivatePlayback","canActivate","activateService","initView","onStart","onResume"))
    template=(HERE/"Harness.java.in").read_text().replace("@@BASE@@",basemethods).replace("@@FIELDS@@",fields).replace("@@VIDEO@@",methods)
    assert "@@" not in template
    with tempfile.TemporaryDirectory(prefix="tv-detail-catalog-") as tmp:
        f=Path(tmp)/"CatalogHarness.java";f.write_text(template)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-encoding","UTF-8","-d",tmp,str(f)],check=True,cwd=tmp)
        subprocess.run(["java","-cp",tmp,"CatalogHarness"],check=True,cwd=tmp)


if __name__=="__main__":main()
