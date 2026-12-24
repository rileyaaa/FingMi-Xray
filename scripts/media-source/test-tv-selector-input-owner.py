"""Verify actual stock Leanback selector adapters using synthetic records and Android 11 documented View queue semantics. No Android/route, network, or protected operations."""
import hashlib,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]/"app/src/leanback/java/com/fongmi/android/tv/ui"
BASE=HERE.parents[1]/"exact-baseline/app/src/leanback/java/com/fongmi/android/tv/ui"
SOURCES=(("adapter/FlagAdapter.java","241c7440dabaefc82d39fbd6d95c7cdea721765a"),
         ("adapter/QualityAdapter.java","01db22f391e87595fb3f27f88bde4ef13ddcd32a"),
         ("adapter/TypeAdapter.java","ee611b2578d356d8bf1a2c373c3f9d8a4df227ed"),
         ("adapter/KeyboardAdapter.java","fd0c60972bdcb5a39efb90454a33446f9b0c34c8"),
         ("activity/VideoActivity.java","abebe7e0151f71dd6f346e0b366e1a11e2bf47d4"))
def run(mode,base):
    src=ROOT if mode=="candidate" else base
    sources=[]
    for rel,pin in SOURCES:
        raw=(src/rel).read_bytes()
        if mode=="baseline":assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw,usedforsecurity=False).hexdigest()==pin
        sources.append(raw.decode("utf-8"))
    code=(HERE/"selector-input-owner/Harness.java.in").read_text()
    for tag,s in zip(("FLAG","QUALITY","TYPE","KEYBOARD"),sources[:4]):
        anchor="public class "+tag.title()+"Adapter"
        code=code.replace("@@"+tag+"@@",s[s.index(anchor):].replace(anchor,"static class "+tag.title()+"Adapter",1))
    a=sources[-1]
    begin=a.index("mBinding.flag.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {")
    end=a.index("mBinding.episode.addOnChildViewHolderSelectedListener",begin)
    focus=a[begin:end].strip()
    assert focus.count("new OnChildViewHolderSelectedListener()")==1 and focus.endswith("});")
    code=code.replace("@@FLAG_FOCUS@@",focus)
    assert "@@" not in code
    with TemporaryDirectory(prefix="tv593-selector-input-owner-") as td:
        path=Path(td)/"TvSelectorInput.java";path.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(path)],check=True,timeout=30)
        for cls in Path(td).glob("*.class"):assert int.from_bytes(cls.read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",td,"TvSelectorInput"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":return 0 if r.returncode==2 and "TV_SELECTOR_INPUT_OWNER 16/38 FAILURES flag_stale_child_after_refresh,flag_click_rebind,flag_held_rebind,flag_same_row_old_callback,flag_recycle_queued,flag_hidden_focus_refused,flag_detached_click_refused,quality_queued_rebind,quality_held_rebind,quality_same_result_old_callback,quality_hidden_refused,quality_recycle_queued,category_stale_click,category_stale_refresh,category_queued_rebind,category_held_rebind,category_hidden_refresh,keyboard_after_toggle_before_rebind,keyboard_queued_language_switch,keyboard_held_language_switch,keyboard_recycled_text_old_queue,keyboard_hidden_refused" in r.stdout else 3
        return 0 if r.returncode==0 and "TV_SELECTOR_INPUT_OWNER 38/38 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate",None))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
