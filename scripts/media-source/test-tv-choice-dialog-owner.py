"""Actual TV ordinary Live/Doh selection adapters and dialog, using synthetic lifecycle and event queue doubles. No DNS query, actual boot setting, route or Android."""
import hashlib,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
UI="app/src/leanback/java/com/fongmi/android/tv/ui/"
SOURCES=(("adapter/LiveAdapter.java","b82ed605ee8de09a0de566f165a368783c744504","LiveAdapter","LIVE"),
         ("adapter/DohAdapter.java","e02842961e63d964d376b7c0f3ef0455bfbe0e31","DohAdapter","DOH"),
         ("dialog/DohDialog.java","4174f864e38d5b2aa20afc77abbb4b292f5b2398","DohDialog","DIALOG"))
def run(mode,base):
    code=(HERE/"choice-dialog-owner/Harness.java.in").read_text()
    for name,pin,cls,token in SOURCES:
        b=(base/UI/name).read_bytes()
        if mode=="baseline":assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()==pin
        raw=b.decode()
        anchor="public class "+cls
        code=code.replace("@@"+token+"@@",raw[raw.index(anchor):].replace(anchor,"static class "+cls,1))
    assert "@@" not in code
    with TemporaryDirectory(prefix="tv593-choice-dialog-owner-") as td:
        p=Path(td)/"OrdinaryChoiceOwner.java";p.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
        for cls in Path(td).glob("*.class"):assert int.from_bytes(cls.read_bytes()[6:8],"big")==61
        result=subprocess.run(["java","-cp",td,"OrdinaryChoiceOwner"],capture_output=True,text=True,timeout=10)
        print(result.stdout,end="")
        if result.stderr:print(result.stderr);return 5
        if mode=="baseline":return 0 if result.returncode==2 and "TV_CHOICE_DIALOG_OWNER 8/29 FAILURES live_queued_text_rebind,live_queued_boot_rebind,live_held_pass_rebind,live_queued_long_rebind,live_recycled_same_row_old_listener,live_mode_retires_prior_action,live_hidden_row_no_click,live_hidden_action_no_click,doh_closed_dialog_refused,doh_detached_activity_refused,doh_finishing_activity_refused,doh_saved_fragment_refused,doh_removed_catalog_choice_refused,doh_changed_bootstrap_ips_refused,doh_same_url_changed_label_refused,doh_old_dialog_adapter_refused,doh_old_queued_rebind,doh_old_held_rebind,doh_hidden_row_refused,doh_recycle_queued,doh_duplicate_release_only_once" in result.stdout else 3
        return 0 if result.returncode==0 and "TV_CHOICE_DIALOG_OWNER 29/29 FAILURES " in result.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate",ROOT))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
