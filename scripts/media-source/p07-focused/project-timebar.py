"""Private same stock QA helper projection. Only explicit ordinary focused TimeBar operations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,runpy,subprocess

HOME=Path(__file__).resolve().parent
ROOT=HOME.parent
STOCK_SCOPE="tv-focused-timebar"
SCOPE=STOCK_SCOPE
PINNED_LAYOUT="9190119141978fb1e1e302af761b7c3a478c90b7"
BUILDER="7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"
ENTRY='"RepeatAndroid.java","RedrawRows.java"'
MODES=("P07_TIMEBAR_FOCUS","P07_CANCEL_FOCUSED_PREVIEW","P07_COMMIT_FOCUSED_PREVIEW")
EXTRA=("SeekPreviewCore.java","SeekPreviewAndroid.java")
def gate(ok,why):
    if not ok:raise ValueError(why)
def sha(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def pin(path,expected):
    gate(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=180_000,"P07_UNSIGNED_FILE_SCOPE")
    clip=path.read_bytes()
    gate(sha(clip)==expected,"P07_UNSIGNED_PIN_CHANGED")
    return clip

def stock():
    project=ROOT/"p08-dual"/"project-dual-optical.py"
    code=pin(project,PINNED_LAYOUT)
    bound={"__name__":"tv_p07_reference_helper_layout","__file__":str(project)}
    exec(compile(code,str(project),"exec"),bound)
    gate(set(bound["HELPER_TREE"])>=set(("WholeProof.java","OffsetUi.java","AndroidManifest.xml")),"P07_LAYOUT_INVALID")
    return bound["HELPER_TREE"]
def edit(raw,whole):
    gate(sha(raw)==whole,"P07_STOCK_WHOLE_PIN")
    s=raw.decode("utf-8")
    a='"ENGINE_SWITCH_MPV",'
    b='            if(closing)done=closeTrack(ui);'
    gate(s.count(a)==s.count(b)==1,"P07_STOCK_CONTEXT")
    s=s.replace(a,",".join('"'+x+'"' for x in MODES)+","+a)
    s=s.replace(b,'''            if("P07_TIMEBAR_FOCUS".equals(mode)) {
                var focus=SeekPreviewAndroid.focus(ui);
                done=focus==SeekPreviewAndroid.FocusResult.FOCUSED;
                mark(done?"P07_FOCUSED_BAR_WITNESSED":"P07_FOCUS_"+focus.name()+"_UNWITNESSED");
            }
            else if("P07_CANCEL_FOCUSED_PREVIEW".equals(mode)||"P07_COMMIT_FOCUSED_PREVIEW".equals(mode)) {
                boolean cancel="P07_CANCEL_FOCUSED_PREVIEW".equals(mode);
                var outcome=SeekPreviewAndroid.run(ui,cancel ? SeekPreviewCore.Action.CANCEL_BACK :
                                                      SeekPreviewCore.Action.COMMIT_OK);
                done=outcome==(cancel ? SeekPreviewCore.Result.CANCEL_KEY_ACK : SeekPreviewCore.Result.COMMIT_KEY_ACK);
                mark("P07_"+outcome.name());
            }
            else if(closing)done=closeTrack(ui);''')
    return s.encode()
def stage(source,out,scope):
    source,out=Path(source),Path(out)
    gate(scope==SCOPE and source.is_dir() and not source.is_symlink() and
         out.parent.is_dir() and not out.parent.is_symlink() and not out.exists() and not out.is_symlink(),
         "P07_SCOPE_NOT_RUN")
    pins=stock()
    edges={name:pin(source/name,s) for name,s in pins.items()}
    for n in EXTRA:
        x=HOME/n
        gate(n not in edges and x.is_file() and not x.is_symlink() and 0<x.stat().st_size<17_000,"P07_HELPER_EXTRA_SCOPE")
        body=x.read_bytes()
        gate(body.startswith(b"package org.fingmi593.wholeproof;\n") and b"public static void main(" not in body,
             "P07_HELPER_EXTRA_SCOPE")
        edges[n]=body
    edges["WholeProof.java"]=edit(edges["WholeProof.java"],pins["WholeProof.java"])
    out.mkdir(mode=0o700)
    for n,b in sorted(edges.items()):
        with (out/n).open("xb") as f:f.write(b)
    return edges


def build(gate0,sdk,work,*,builder,source,scope):
    work,builder=Path(work),Path(builder)
    gate(scope==STOCK_SCOPE and work.is_dir() and not work.is_symlink(),"P07_UNSIGNED_BUILD_SCOPE")
    recipe=pin(builder,BUILDER).decode("utf-8")
    gate(recipe.count(ENTRY)==1,"P07_UNSIGNED_BUILDER_SCOPE")
    recipe=recipe.replace(ENTRY,ENTRY+","+",".join('"'+n+'"' for n in EXTRA),1)
    output=work/"p07-owned-synthetic-helper"
    stage(source,output,scope)
    runtime={"__name__":"p07_unsigned_builder","__file__":str(builder)}
    exec(compile(recipe,str(builder),"exec"),runtime)
    runtime["SOURCE"]=output
    gate(runtime["MAX_HELPER"]==128*1024,"P07_EXISTING_HELPER_SIZE_CAP")
    before=runtime["verify_code"]
    def checked(code,generated):
        before(code,generated)
        gate(all(name.encode("ascii") in code for name in MODES),"P07_MISSING_EXACT_D8_ROUTES")
    runtime["verify_code"]=checked
    return runtime["build"](gate0,sdk,work)

if __name__=="__main__":
    import sys
    assert len(sys.argv)==2
    ref=Path(sys.argv[1]).resolve()
    assert ref.is_file() and not ref.is_symlink()
    with TemporaryDirectory(prefix="p07-platform-reference-") as tmp:
        work=Path(tmp); projection=work/"src"
        copies=stage(ROOT/"media-proof-helper",projection,SCOPE)
        assert copies["AndroidManifest.xml"]==(ROOT/"media-proof-helper/AndroidManifest.xml").read_bytes()
        classes=work/"classes";classes.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                        "-Xlint:-options","-cp",str(ref),"-d",str(classes),*map(str,sorted(projection.glob("*.java")))],
                       check=True,timeout=45)
        for bad in ("full","tv-navigation","tv-dual-subtitles"):
            try:stage(ROOT/"media-proof-helper",work/"denied",bad)
            except ValueError:pass
            else:raise AssertionError("generic scope")
            assert not (work/"denied").exists()
        print("P07_PRIVATE_PROJECT",len(tuple(classes.rglob("*.class"))),"exact stock compiled classes against platform reference; no device, DEX or signing")
