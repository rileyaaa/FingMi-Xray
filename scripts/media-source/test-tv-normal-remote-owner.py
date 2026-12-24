"""Normal TV remote key lifecycle checks, using actual Leanback classes and exact ordinary activity methods. Local framework/event doubles only, no device, protected route or media target."""
import hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
extract=runpy.run_path(str(HERE/"subtitle-search-owner/check.py"))["extract"]
TV="app/src/leanback/java/com/fongmi/android/tv/"
COMMON="app/src/main/java/com/fongmi/android/tv/"
SOURCES=((TV+"ui/custom/LiveInput.java","23bafe2807510e8f5a3759326f3b0ddfb9c3e684"),
         (TV+"ui/custom/VodInput.java","0a9685219bb086d335d0fb9d2263b0be42c93736"),
         (TV+"ui/custom/SeekInput.java","aef44f62bb3e33af427d31442b1dd65ca1440167"),
         (TV+"ui/activity/VideoActivity.java","2c42fcaacc911be20cc3f9a51fc25916ae4b8988"),
         (COMMON+"ui/custom/BaseInput.java","285e098089fecf68d3209687c9659699c26737d7"),
         (COMMON+"utils/KeyUtil.java","19674aa57e6acc58d93f6486b7a4c69661b2a08b"))
def load(base,rel,pin,verify):
    b=(base/rel).read_bytes()
    if verify:assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()==pin
    return b.decode()
def run(mode,base):
    src=ROOT if mode=="candidate" else base
    live,vod,seek,activity,parent,keys=(load(src,rel,pin,mode=="baseline" or rel.startswith(COMMON) or rel.endswith("SeekInput.java")) for rel,pin in SOURCES)
    code=(HERE/"remote-owner/Harness.java.in").read_text()
    for tag,raw,old,new in (("BASE_INPUT",parent,"public abstract class BaseInput","static abstract class BaseInput"),("SEEK_INPUT",seek,"public abstract class SeekInput","static abstract class SeekInput"),("LIVE_INPUT",live,"public final class LiveInput","static final class LiveInput"),("VOD_INPUT",vod,"public final class VodInput","static final class VodInput")):
        code=code.replace("@@"+tag+"@@",raw[raw.index(old):].replace(old,new,1))
    key_methods="\n".join(extract(keys,"public static boolean "+n+"(KeyEvent event) {") for n in ("isActionDown","isActionUp","isEnterKey","isUpKey","isDownKey","isLeftKey","isRightKey","isDigitKey","isMenuKey"))
    code=code.replace("@@KEY_UTIL@@",key_methods)
    methods="\n".join(extract(activity,anchor) for anchor in (
        "private void onToggle() {","private void showControl(View view) {","private void hideControl() {",
        "public boolean dispatchKeyEvent(KeyEvent event) {","private void cancelInputForPlaybackChange() {",
        "public void onWindowFocusChanged(boolean hasFocus) {","protected void onBackInvoked() {"))
    code=code.replace("@@VOD_ACTIVITY@@",methods)
    assert "@@" not in code
    with TemporaryDirectory(prefix="tv593-normal-remote-owner-") as td:
        p=Path(td)/"NormalRemoteOwner.java";p.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
        for cls in Path(td).glob("*.class"):assert int.from_bytes(cls.read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",td,"NormalRemoteOwner"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":return 0 if r.returncode==2 and "TV_REMOTE_OWNER 14/33 FAILURES live_menu_one_owned_key,live_menu_orphan_release,live_menu_after_back_cancel,live_menu_after_channel_change,live_menu_other_remote_release,live_menu_older_down_time,live_menu_unadmitted_down,live_menu_cancels_pending_seek,vod_menu_one_owned_consumed_key,vod_menu_orphan_release,vod_menu_after_source_change,vod_menu_after_focus_loss,vod_menu_back_does_not_reopen_panel,vod_menu_other_remote_release,vod_menu_older_down_time,vod_menu_not_binding_owner,vod_center_after_focus_loss,vod_down_after_focus_loss,vod_seek_commit_canceled_on_focus_loss" in r.stdout else 3
        return 0 if r.returncode==0 and "TV_REMOTE_OWNER 33/33 FAILURES " in r.stdout else 4
if __name__=="__main__":
    if len(sys.argv)==1:raise SystemExit(run("candidate",ROOT))
    assert len(sys.argv)==3 and sys.argv[1]=="baseline"
    raise SystemExit(run("baseline",Path(sys.argv[2])))
