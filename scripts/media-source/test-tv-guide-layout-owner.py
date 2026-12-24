"""Normal TV programme-grid position and time-label sizing; actual Leanback methods, UI doubles."""
import hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REL=Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java")
extract=runpy.run_path(str(HERE/"subtitle-search-owner/check.py"))["extract"]
def run(mode, baseline=None):
    path=ROOT/REL if baseline is None else baseline
    text=path.read_text()
    if mode=="baseline":
        data=text.encode()
        assert hashlib.sha1(f"blob {len(data)}\0".encode()+data,usedforsecurity=False).hexdigest()=="f30f15e945dfa38ecb7fb295fa450fa6e1c68825"
    real="\n".join(extract(text,x) for x in ("private void onEpgLoaded(Epg epg) {","private void setWidth(Epg epg) {","private void setWidth(View view, int width) {"))
    template=(HERE/"l06-guide/ordinary-layout.java.in").read_text().replace("@@METHODS@@",real)
    with TemporaryDirectory(prefix="tv593-normal-guide-layout-") as td:
        p=Path(td)/"OrdinaryGuideLayout.java";p.write_text(template)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-d",td,str(p)],check=True,timeout=30)
        for compiled in Path(td).glob("*.class"):
            assert int.from_bytes(compiled.read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",td,"OrdinaryGuideLayout"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":return 0 if r.returncode==2 and "ORDINARY_GUIDE_LAYOUT 8/14 FAILURES visible_no_position_recovers_live,visible_removed_position_recovers_live,visible_no_current_recovers_first,hidden_parent_never_repositions_child,no_position_restores_active_replay,blank_titles_preserve_time_width" in r.stdout else 3
        return 0 if r.returncode==0 and "ORDINARY_GUIDE_LAYOUT 14/14 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate"))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
