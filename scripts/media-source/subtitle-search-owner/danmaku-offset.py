"""Real per-content danmaku offset methods and normal settings callbacks with Java doubles."""
import hashlib,re,runpy,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
helpers=runpy.run_path(str(HERE/"check.py"));extract,oid=helpers["extract"],helpers["oid"]
def run(mode,projection=None):
    base=HERE.parents[2]/"app/src/main/java/com/fongmi/android/tv"
    panel=base/"ui/dialog/DanmakuSettingPanel.java"
    assert oid(panel)=="d7ab1ebde11e04e2382054a475ab718ff7213eee"
    source=panel.read_text()
    manager=base/"player/PlayerManager.java" if projection is None else Path(projection)
    if projection is None:assert oid(manager)=="c065730c39f697fc361bcc96d8919ae82594ad94"
    manager=manager.read_text()
    if mode=="candidate":source=runpy.run_path(str(HERE.parent/"tv-source.py"))["tv_danmaku_offset_owner"](source)
    constructor=extract(source,"DanmakuSettingPanel(DialogDanmakuSettingBinding binding, PlayerManager player, ExternalFontSelector fontSelector) {").replace("DanmakuSettingPanel(","Panel(",1)
    fields=source[source.index("    private final DialogDanmakuSettingBinding binding;"):source.index("    DanmakuSettingPanel(")]
    signatures=["void release() {","private void bindTiming() {","private void applyConfig() {","private void resetTiming() {","private void resetAll() {"]
    if mode=="candidate":signatures+=["private void selectTimeOffset(long value) {"]
    methods="\n".join(extract(source,s) for s in signatures)
    player="\n".join(extract(manager,s) for s in ("public DanmakuConfig getDanmakuConfig() {","public void setDanmakuConfig(DanmakuConfig config) {"))
    prep=extract(manager,"private void prepareMediaStart(boolean newMedia, boolean newContent) {")
    projected=(player+"\n"+prep+"\n").encode()
    assert hashlib.sha256(projected).hexdigest()=="343626b0855b727412240d53d3b0a7fe46b6ee69a311cd45b94721c66a204086"
    reset=re.findall(r"if \(newContent\) setDanmakuConfig\(DanmakuSetting.getConfig\(\)\);",prep)
    assert len(reset)==1
    template=(HERE/"DanmakuOffsetHarness.java.in").read_text()
    output=template.replace("@@FIELDS@@",fields).replace("@@CONSTRUCTOR@@",constructor).replace("@@PANEL@@",methods).replace("@@MANAGER@@",player).replace("@@RESET@@",reset[0])
    assert "@@" not in output
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp)/"DanmakuOffsetCase.java";p.write_text(output)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",temp,str(p)],check=True)
        r=subprocess.run(["java","-cp",temp,"DanmakuOffsetCase"],capture_output=True,text=True)
        print(r.stdout,end="")
        if mode=="baseline":return 0 if r.returncode==2 and "DANMAKU_OFFSET_OWNER 6/10 FAILURES global_change_after_new_episode_preserves_reset,global_change_preserves_current_external_offset,stale_timing_slider_after_auto_next_reloads,stale_callback_after_panel_release" in r.stdout else 4
        return 0 if r.returncode==0 and "DANMAKU_OFFSET_OWNER 10/10 FAILURES " in r.stdout else 5
if __name__=="__main__":
    mode=sys.argv[1] if len(sys.argv)>1 else "candidate"
    assert mode in ("baseline","candidate") and len(sys.argv)<=3
    raise SystemExit(run(mode,sys.argv[2] if len(sys.argv)>2 else None))
