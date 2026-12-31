"""Ordinary Leanback favorites/history View click lifetime, synthetic records only.
Real product adapters and owner callbacks; Android View event queue is a documented double.
"""
import hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]/"app/src/leanback/java/com/fongmi/android/tv/ui"
extract=runpy.run_path(str(HERE/"subtitle-search-owner/check.py"))["extract"]
def oid(p):
    b=p.read_bytes();return hashlib.sha1(f"blob {len(b)}\0".encode()+b,usedforsecurity=False).hexdigest()
def run(mode,before=None):
    sources=(("adapter/KeepAdapter.java","9a6b2afe84f04e61db524700830a29025aa6ad03"),
             ("presenter/HistoryPresenter.java","5bd07a1c2186ba4adfa9447077fe5ac5deaf87b4"),
             ("activity/KeepActivity.java","39e416f9d82274da7be14afadf4736073c7e82fd"),
             ("activity/HomeActivity.java","49dc439654154b2fe3bb647ed96a5ca4a3b9dbc3"),
             ("adapter/WordAdapter.java","5e0954e476813cfb614d0b7e9b72f8f6ff4eb7f4"),
             ("activity/SearchActivity.java","709833ea7db429ac4f5c2ec0c761c4a5f1655be2"))
    paths=[ROOT/rel if before is None else before/Path(rel).name for rel,_ in sources]
    if mode=="baseline":assert tuple(oid(p) for p in paths)==tuple(pin for _,pin in sources)
    keep,history,keep_activity,home,word,search=[p.read_text() for p in paths]
    keep=keep[keep.index("public class KeepAdapter"):].replace("public class KeepAdapter","static class KeepAdapter",1)
    history=history[history.index("public class HistoryPresenter"):].replace("public class HistoryPresenter","static class HistoryPresenter",1)
    km="\n".join(extract(keep_activity,x) for x in ("public void onItemDelete(Keep item) {","public boolean onLongClick() {"))
    if "public boolean canAcceptFavoriteDelete(Keep item) {" in keep_activity:
        km+="\n"+extract(keep_activity,"public boolean canAcceptFavoriteDelete(Keep item) {")
    if "private Keep exactFavorite(Keep displayed) {" in keep_activity:
        km+="\n"+"\n".join(extract(keep_activity,x) for x in ("private void getKeep() {","private Keep exactFavorite(Keep displayed) {"))
    hm="\n".join(extract(home,x) for x in ("public boolean isCurrentHistory(HistoryPresenter source, History item) {","public boolean onLongClick(History item) {"))
    if "public boolean canAcceptHistoryDeleteGesture() {" in home:
        hm+="\n"+extract(home,"public boolean canAcceptHistoryDeleteGesture() {")
    if "private boolean historyClearPending(History item) {" in home:
        hm+="\n"+extract(home,"private boolean historyClearPending(History item) {")
    wm=word[word.index("public class WordAdapter"):].replace("public class WordAdapter","static class WordAdapter",1)
    sm="\n".join(extract(search,x) for x in ("public void onItemClick(String text) {","public void onSearch() {","private void setKeyword(String text) {","private boolean empty() {"))
    guarded="private boolean mOpeningCollect;" in search
    if guarded:
        sm+="\n"+"\n".join(extract(search,x) for x in ("protected void onPause() {","protected void onResume() {"))
    code=(HERE/"library-card-input-owner/Harness.java.in").read_text()
    for token,s in (("KEEP",keep),("HISTORY",history),("KEEP_ACTIONS",km),("HISTORY_ACTIONS",hm),("WORD",wm),("SEARCH",sm)):code=code.replace("@@"+token+"@@",s)
    code=code.replace("@@GUARDED@@",str(guarded).lower())
    assert "@@" not in code
    with TemporaryDirectory(prefix="tv593-normal-library-input-") as td:
        p=Path(td)/"LibraryCardInput.java";p.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
        for compiled in Path(td).glob("*.class"):
            assert int.from_bytes(compiled.read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",td,"LibraryCardInput"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        expected="LIBRARY_CARD_INPUT_OWNER 10/30 FAILURES history_queued_browse_to_delete,keep_queued_browse_to_delete,history_held_ok_mode_switch,keep_held_ok_mode_switch,history_queued_long_mode_switch,history_unbind_reuse_old_press,keep_recycle_reuse_old_press,history_finishing_home,keep_finishing_activity,history_hidden_row,keep_hidden_row,keep_delete_without_mode,queued_word_before_rebind_not_retargeted,held_word_before_rebind_not_retargeted,recycled_word_queued_click_not_retargeted,same_title_rebind_old_callback_rejected,hidden_word_does_not_search,closed_record_does_not_replace_keyword,closed_submit_not_restarted,null_record_does_not_crash"
        if mode=="baseline":return 0 if r.returncode==2 and expected in r.stdout else 3
        assert guarded
        return 0 if r.returncode==0 and "LIBRARY_CARD_INPUT_OWNER 32/32 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate"))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
