"""Host regression. Production command, timing and session methods; no Android, JNI or media I/O."""
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
app = here.parents[1] / "app/src/main/java/com/fongmi/android/tv"
media = here.parents[1] / "open-media/src/main/java/androidx/media3"
# Use the real TV projection; the unprojected command uses different Media3 APIs.
command = runpy.run_path(str(here / "tv-source.py"))["command"]((app / "player/exo/ExoCommand.java").read_text())
libass = (media / "exoplayer/libass/LibassPlaybackSession.java").read_text()
session = (here / "MpvTvSession.java").read_text()
worker = (here / "MpvPlaybackWorker.java").read_text()


def method(src, name):
    body, = re.findall(r"(?ms)^    [A-Za-z][\w ]+ " + name + r"\(.*?^    \}", src)
    return body


test = """
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.VideoTransform;
import androidx.media3.exoplayer.audio.TvAudioOutput;
import java.util.*;
class Offsets {
    enum Result { APPLIED, UNAVAILABLE, UNSUPPORTED }
    interface Player {}
    static class SpeedSetting { // Speed fields.
    }
    // Offset command.
    static class PlayerManager {
        final TvAudioOutput audio=new TvAudioOutput();
        SubtitleOffsets delay=new SubtitleOffsets(37,-115);
        boolean supportsSubtitleOffsets(){return true;}
        boolean supportsAudioOffset(){return true;}
        long getAudioOffsetMs(){return audio.getAudioOffsetMs();}
        void setAudioOffsetMs(long ms){audio.setAudioOffsetMs(ms);}
        SubtitleOffsets getSubtitleOffsets(){return delay;}
        int refreshes;
        void refresh(){refreshes++;}
        // Actual Libass setter.
    }
    static class MpvPlaybackWorker {
        enum Phase { READY, SEEKING, RETIRED }
        record Snapshot(Phase phase, SubtitleOffsets offsets, long confirmed) {}
        static class Changes { long sequence; SubtitleOffsets offsets; }
        final Changes pending=new Changes();
        long requested,subtitleReceipt;
        SubtitleOffsets requestedOffsets;
        Snapshot state=new Snapshot(Phase.READY, SubtitleOffsets.ZERO, 0);
        Snapshot snapshot(){return state;}
        boolean controllable(){return state.phase!=Phase.RETIRED;}
        SubtitleOffsets getSubtitleOffsets(){return subtitleOffsets();}
        // Worker methods.
    }
    static class Session {
        final MpvPlaybackWorker item=new MpvPlaybackWorker();
        boolean initialized, released;
        SubtitleOffsets offsets=SubtitleOffsets.ZERO;
        void verifyApplicationThread(){}
        // This older projection models an immediately accepted worker. The async suite uses the real receipt.
        void applySubtitleOffsets(MpvPlaybackWorker current,SubtitleOffsets value){
            current.setSubtitleOffsets(value);
            current.state=new MpvPlaybackWorker.Snapshot(current.state.phase(),value,current.pending.sequence);
            offsets=current.getSubtitleOffsets();
        }
        // Session methods.
    }
    static int errors, tests;
    static void check(boolean ok){tests++;if(!ok)errors++;}
    static void dispatch(boolean sub, String text, long current, long expected, boolean applied){
        var m=new PlayerManager();
        if(sub)m.delay=new SubtitleOffsets(current,-115);
        else m.setAudioOffsetMs(current);
        Result result;
        try {result=executeOffset(m,null,Objects.requireNonNull(parse(text)));}
        catch (IllegalArgumentException e){check(false);return;}
        check(result==(applied?Result.APPLIED:Result.UNAVAILABLE) && m.refreshes==(sub&&applied?1:0)
                && m.delay.secondaryMs==-115 && m.delay.primaryMs==(sub?expected:37)
                && m.getAudioOffsetMs()==(sub?0:expected));
    }
    public static void main(String[] args){
        for(boolean sub:new boolean[]{true,false}){
            int seconds=sub?300:10;
            String key=sub?"sub-delay":"audio-delay";
            for(int sign:new int[]{-1,1}){
                long ms=seconds*sign*1000;
                dispatch(sub,"set "+key+" "+(sign*seconds),0,ms,true);
                dispatch(sub,"add "+key+" "+(sign*0.001),ms-sign,ms,true);
                dispatch(sub,"set "+key+" "+(sign*(seconds+1)),37,37,false);
                dispatch(sub,"add "+key+" "+(sign*0.001),ms,ms,false);
                dispatch(sub,"cycle-values "+key+" 0 "+(sign*(seconds+1)),0,0,false);
                dispatch(sub,"cycle-values !reverse "+key+" 0 "+(sign*(seconds+1)),0,0,false);
                dispatch(sub,"set "+key+" 1e13",-115,-115,false);
            }
        }
        System.out.println("TV_DELAY_COMMANDS "+(tests-errors)+"/"+tests+" host, projected parser and output setters");
        int prior=tests,priorErrors=errors;
        for(boolean active:new boolean[]{true,false}){
            var s=new Session();s.initialized=active;
            var first=new SubtitleOffsets(37,-115);
            var last=new SubtitleOffsets(100,-200);
            s.setSubtitleOffsets(first);
            check(first.equals(s.getSubtitleOffsets()));
            s.setSubtitleOffsets(last);
            check(last.equals(s.getSubtitleOffsets()));
            for(long bad:new long[]{Long.MIN_VALUE,-300001,300001,Long.MAX_VALUE}){
                s.setSubtitleOffsets(new SubtitleOffsets(100,bad));
                check(last.equals(s.getSubtitleOffsets())&&last.equals(s.offsets));
                s.setSubtitleOffsets(new SubtitleOffsets(bad,-200));
                check(last.equals(s.getSubtitleOffsets())&&last.equals(s.offsets));
            }
            check(s.item.requested==(active?2:0));
            s.initialized=false;
            check(last.equals(s.getSubtitleOffsets()));
            s.setSubtitleOffsets(new SubtitleOffsets(-300000,300000));
            check(new SubtitleOffsets(-300000,300000).equals(s.getSubtitleOffsets()));
            s.released=true;
            s.setSubtitleOffsets(SubtitleOffsets.ZERO);
            check(new SubtitleOffsets(-300000,300000).equals(s.getSubtitleOffsets()));
        }
        System.out.println("TV_DELAY_MPV "+(tests-prior-errors+priorErrors)+"/"+(tests-prior)+" host, pending pair and session fallback");
        if(errors!=0) throw new AssertionError("offset ownership failures: "+errors);
    }
}
"""
speed = (app / "setting/SpeedSetting.java").read_text()
test = test.replace("// Speed fields.", "\n".join(re.findall(r"public static final float (?:MIN|MAX) = .*?;", speed)))
test = test.replace("// Offset command.", method(command, "executeOffset") + method(command, "isMillis")
                    + command[command.index("    private static double propertyValue(Parsed"):command.rindex("}")])
test = test.replace("// Actual Libass setter.", method(libass, "setSubtitleOffsets"))
# Keep the same probe runnable against the earlier worker with its inline range check.
guard = method(worker, "validOffsets") if "static boolean validOffsets(" in worker else ""
test = test.replace("// Worker methods.", guard + method(worker, "setSubtitleOffsets")
                    + method(worker, "subtitleOffsets"))
test = test.replace("// Session methods.", method(session, "getSubtitleOffsets") + method(session, "setSubtitleOffsets"))
with TemporaryDirectory() as d:
    source = Path(d) / "Offsets.java"
    source.write_text(test)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-cp", sys.argv[1], "-d", d, source], check=True)
    subprocess.run(["java", "-cp", d + os.pathsep + sys.argv[1], "Offsets"], check=True)
