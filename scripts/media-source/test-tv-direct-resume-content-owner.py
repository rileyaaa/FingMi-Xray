"""Ordinary direct playback resume ownership, real product-method Java projections.
No emulator, media clock, device observer or protected route is executed.
"""
import ast,hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
APP=ROOT/"app/src/main/java/com/fongmi/android/tv"
LEAN=ROOT/"app/src/leanback/java/com/fongmi/android/tv"
extract=runpy.run_path(str(HERE/"subtitle-search-owner/check.py"))["extract"]
def get(path,oid):
    b=path.read_bytes()
    assert hashlib.sha1(f"blob {len(b)}\0".encode()+b,usedforsecurity=False).hexdigest()==oid,path
    return b.decode()
def run(mode):
    activity=get(APP/"ui/activity/PlaybackActivity.java","8980425c49f798607c542856335241257662ca01")
    manager=get(APP/"player/PlayerManager.java","c065730c39f697fc361bcc96d8919ae82594ad94")
    factory=get(APP/"player/media/MediaItemFactory.java","f1b4c0eb3f18173d2abbc743466b5e5f2c231fda")
    vod=get(LEAN/"ui/activity/VideoActivity.java","215f254a1b8c4d5890f414d509ba04612341677a")
    assert ".setMediaId(spec.getKey())" in factory
    assert "PlaySpec.from(result, getHistoryKey(), metadata)" in extract(vod,"public boolean preloadPlayback(Result result, long startPositionMs, MediaMetadata metadata, VodPlayRequest request) {")
    gen=runpy.run_path(str(HERE/"tv-source.py"))
    activity=gen["tv_background_explicit_pause_activity"](gen["background_resume_owner"](activity))
    manager=gen["tv_playback_control_ownership"](gen["vod_catalogue_manager"](gen["manager"](manager)))
    assert "beginPlaybackAttempt(true)" in extract(manager,"private void applyPreloadTransition(PendingPreload preload, PlaySpec next, long oldPositionMs, long duration) {")
    if mode=="candidate":
        activity=gen["tv_direct_resume_content_owner"](activity)
        src=(HERE/"tv-source.py").read_text();stage=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=="stage")
        assert "tv_direct_resume_content_owner(tv_background_explicit_pause_activity(comments(s)))" in ast.get_source_segment(src,stage)
    else:assert mode=="baseline"
    ac="\n".join(extract(activity,s) for s in (
        "private PlaybackResume takePendingPlaybackResume() {",
        "private void onBackgroundPlaybackRestarted(PlaybackResume resume) {",
        "private record PlaybackResume(Player player, MediaItem item, okhttp3.Call.Factory calls,",
        "private boolean shouldReclaim() {","private void resumePlayback() {","private void pausePlayback() {","private boolean canResume(Player player) {"))
    pm="\n".join(extract(manager,s) for s in ("public String getPlaybackId() {","public long getPlaybackAttempt() {",
        "private void beginPlaybackAttempt(boolean newMedia) {","private void resetPlaybackAttempt() {","public void play() {","public void pause() {"))
    code=(HERE/"direct-resume-content-owner/Harness.java.in").read_text().replace("@@ACTIVITY@@",ac).replace("@@MANAGER@@",pm)
    with TemporaryDirectory(prefix="tv593-normal-direct-resume-") as td:
        out=Path(td)/"DirectResumeOwner.java";out.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(out)],check=True,timeout=30)
        for compiled in Path(td).glob("*.class"):
            assert int.from_bytes(compiled.read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",td,"DirectResumeOwner"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if mode=="baseline":return 0 if r.returncode==2 and "DIRECT_RESUME_CONTENT_OWNER 11/12 FAILURES same_uri_new_episode_not_resumed" in r.stdout else 3
        return 0 if r.returncode==0 and "DIRECT_RESUME_CONTENT_OWNER 12/12 FAILURES " in r.stdout else 4
if __name__=="__main__":raise SystemExit(run(sys.argv[1] if len(sys.argv)>1 else "candidate"))
