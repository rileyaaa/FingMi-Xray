"""Normal Leanback home-function lifecycle, exact product presenter/dispatch with UI doubles."""
import hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]/"app/src/leanback/java/com/fongmi/android/tv/ui"
extract=runpy.run_path(str(HERE/"subtitle-search-owner/check.py"))["extract"]
def oid(p):
    data=p.read_bytes();return hashlib.sha1(f"blob {len(data)}\0".encode()+data,usedforsecurity=False).hexdigest()
def run(mode,base=None):
    home=ROOT/"activity/HomeActivity.java" if base is None else base/"HomeActivity.java"
    presenter=ROOT/"presenter/FuncPresenter.java" if base is None else base/"FuncPresenter.java"
    if mode=="baseline":
        assert oid(home)=="a9d48efab33069839461c8d932c18d700409217d"
        assert oid(presenter)=="22dcdc77d491383ff22ad340400b7f1f20ef552b"
    methods=[extract(home.read_text(),"public void onItemClick(Func item) {")]
    if mode=="candidate":methods.append(extract(home.read_text(),"private boolean isCurrentFunction(Func item) {"))
    p=presenter.read_text()
    p=p[p.index("public class FuncPresenter"):].replace("public class FuncPresenter","static class FuncPresenter",1)
    template=(HERE/"home-function-owner/Harness.java.in").read_text().replace("@@PRESENTER@@",p).replace("@@HOME@@","\n".join(methods))
    with TemporaryDirectory(prefix="tv593-normal-home-function-") as td:
        out=Path(td)/"HomeFunctionCheck.java";out.write_text(template)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(out)],check=True,timeout=30)
        r=subprocess.run(["java","-cp",td,"HomeFunctionCheck"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":
            return 0 if r.returncode==2 and "HOME_FUNCTION_OWNER 3/12 FAILURES removed_live_card,source_removed_before_row_refresh,finishing_home,retired_presenter,old_rebound_presenter,old_same_item_rebound,hidden_or_detached_presenter,wrong_view_callback,no_current_adapter" in r.stdout else 3
        return 0 if r.returncode==0 and "HOME_FUNCTION_OWNER 12/12 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate"))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
