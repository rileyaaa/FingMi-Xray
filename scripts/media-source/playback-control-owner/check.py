"""Run real generated Java methods + original TV transfer against offline public-API doubles."""
from pathlib import Path
import argparse, re, shutil, subprocess, tempfile

H=Path(__file__).resolve().parent

def extract(src, sig):
    i=src.index(sig)
    first=src.index("{",i); depth=0
    for j in range(first,len(src)):
        if src[j]=="{":depth+=1
        elif src[j]=="}":
            depth-=1
            if depth==0:return src[i:j+1]
    raise AssertionError(sig)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("generated",type=Path)
    p.add_argument("--expect-baseline-defect",action="store_true")
    a=p.parse_args()
    m=(a.generated/"com/fongmi/android/tv/player/PlayerManager.java").read_text()
    s=(a.generated/"com/fongmi/android/tv/service/PlaybackService.java").read_text()
    base=a.root/"open-media/src/main/java/androidx/media3/common"
    transfer=(base/"TvPlayerTransferState.java").read_text()
    handoff=(base/"HandoffWindow.java").read_text()
    gain=""
    if not a.expect_baseline_defect:
        start=m.index("    private record TvGain(");end=m.index("    private long playbackAttempt;",start)
        gain=m[start:end]
    methods="\n".join(extract(m,x) for x in (
        "private void startMediaItem(", "private void prepareMediaStart(", "private void loadMediaItem(",
        "private void prepareMediaItem(", "private void applyPreloadTransition(",
        "public SubtitleOffsets getSubtitleOffsets(", "public void setSubtitleOffsets(",
        "public boolean supportsSubtitleOffsets(", "private void beginPlaybackAttempt(",
        "private void resetPlaybackAttempt("))
    snap=extract(m,"private record PlaybackSnapshot(")
    event=extract(m[m.index("private final Player.Listener listener ="):],"public void onEvents(")
    session=extract(s[s.index("private final class SessionPlayer"):],"protected State getState(")
    if not a.expect_baseline_defect:
        session=extract(s[s.index("private final class SessionPlayer"):],"protected ListenableFuture<?> handleSetVolume(")+"\n"+session
    source=(H/"Harness.java.in").read_text()
    plan={
        "TRANSFER":extract(transfer,"public static final class PlaybackSettings"),
        "HANDOFF":extract(handoff,"final class HandoffWindow").replace("final class HandoffWindow","static final class HandoffWindow",1),
        "GAIN":gain,"METHODS":methods,"SNAPSHOT":snap,"EVENTS":event,"SESSION":session}
    for k,v in plan.items():
        needle="@@"+k+"@@"
        assert source.count(needle)==1,needle
        source=source.replace(needle,v)
    assert "@@" not in source
    old="EXO_new_episode_resets,MPV_same_retry_retains,EXO_preload_new_resets,browse_replace_sets_zero,browse_retry_preserves,different_key_not_same_retry,EXO_to_MPV_muted_gain,MPV_to_EXO_muted_gain,old_owner_event_cannot_win"
    with tempfile.TemporaryDirectory(prefix="tv-control-owner-") as d:
        d=Path(d)
        (d/"Harness.java").write_text(source)
        javac=shutil.which("javac")
        compiler=[javac] if javac else ["java","-m","jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run(compiler+["-source","17","-target","17","-Xlint:-options","-d",str(d),str(d/"Harness.java")],check=True)
        subprocess.run(["java","-cp",str(d),"Harness",old if a.expect_baseline_defect else ""],check=True)

if __name__=="__main__":main()
