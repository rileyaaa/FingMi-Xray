"""Test complete stock Leanback EPG adapter with normal Java UI doubles, not a device observer."""
import hashlib,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REL=Path("app/src/leanback/java/com/fongmi/android/tv/ui/adapter/EpgDataAdapter.java")
def run(mode,baseline=None):
    path=ROOT/REL if baseline is None else baseline
    src=path.read_text()
    if mode=="baseline":
        data=path.read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode()+data,usedforsecurity=False).hexdigest()=="e7e4bbf7f4f57e951c2b6fd9cddef55c7defbc8c"
    adapter=src[src.index("public class EpgDataAdapter"):].replace("public class EpgDataAdapter","static class EpgDataAdapter",1)
    text=(HERE/"l06-guide/ordinary-row-owner.java.in").read_text().replace("@@ADAPTER@@",adapter)
    with TemporaryDirectory(prefix="tv593-ordinary-guide-row-") as td:
        p=Path(td)/"OrdinaryGuideRow.java";p.write_text(text)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
        r=subprocess.run(["java","-cp",td,"OrdinaryGuideRow"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":
            expected="ORDINARY_GUIDE_ROW_OWNER 4/13 FAILURES same_identity_old_generation_ok_refused,same_identity_old_generation_left_refused,same_identity_after_rebind_old_ok_refused,same_identity_after_rebind_old_left_refused,clear_reopen_same_cached_row_rejects_old,payload_after_refresh_rebinds_and_cancels_held_key,recycled_left_no_hidden_new_window,hidden_or_detached_rows_cannot_close_guide,alien_view_from_old_callback_does_not_activate"
            return 0 if r.returncode==2 and expected in r.stdout else 3
        return 0 if r.returncode==0 and "ORDINARY_GUIDE_ROW_OWNER 13/13 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate"))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
