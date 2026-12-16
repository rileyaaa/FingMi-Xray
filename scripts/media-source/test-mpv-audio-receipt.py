# SPDX-License-Identifier: GPL-3.0-only
"""Exercise real MPV offset queue/receipt methods with a synthetic worker clock; no JNI or I/O."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
item = (here / "MpvItemPlayer.java").read_text(encoding="utf-8")
session = (here / "MpvTvSession.java").read_text(encoding="utf-8")
worker = (here / "MpvPlaybackWorker.java").read_text(encoding="utf-8")


def methods(source, name):
    hits = re.findall(r"(?ms)^    (?:private |public |final |synchronized )*[\w<>.]+ " + name +
                      r"\([^{}]*\) \{.*?^    \}", source)
    if not hits:
        raise ValueError(name)
    return "\n".join(hits)


observed = "settleAudioOffset(" in item
source = r"""
import java.util.*;
import java.util.function.BooleanSupplier;
class AudioReceipt {
    static class Worker {
        enum Phase { READY, SEEKING, RETIRED }
        record Snapshot(Phase phase,long confirmed) {}
        static class Change { Long audioDelayMs; long sequence; }
        Snapshot state=new Snapshot(Phase.READY,0);
        Change pending=new Change();
        long requested,requestedAudioMs,audioReceipt,appliedAudioMs=37;
        boolean retiring;
        BooleanSupplier owner=()->true;
""" + "\n".join(methods(worker,n) for n in ("current","controllable","setAudioOffsetMs","audioOffsetMs")) + r"""
        void confirm(long sequence, Long accepted) {
            if(accepted!=null)appliedAudioMs=accepted;
            state=new Snapshot(state.phase(),sequence);
        }
        void retire(){
            retiring=true;
            state=new Snapshot(Phase.RETIRED,state.confirmed());
        }
    }
    static class MpvItemPlayer {
        record AudioOffsetCompletion(long sequence, Runnable changed) {}
        final Worker worker=new Worker();
        AudioOffsetCompletion audioOffsetCompletion;
        boolean closing;
        void verifyApplicationThread(){}
        void applyInitial(long value){setAudioOffsetMs(value);}
"""
source += "\n".join(methods(item,n) if n!="settleAudioOffset" or observed else
                    "        void settleAudioOffset(long confirmed,boolean terminal){}" for n in
                    ("setAudioOffsetMs","getAudioOffsetMs","settleAudioOffset"))
source += r"""
        void refresh(){settleAudioOffset(worker.state.confirmed(),worker.state.phase()==Worker.Phase.RETIRED);}
    }
    static class Session {
        record OffsetObserver(Runnable changed){}
        OffsetObserver offsetObserver;
        MpvItemPlayer item=new MpvItemPlayer();
        boolean released,initialized=true;
        long audioOffsetMs;
        void verifyApplicationThread(){}
"""
source += "\n".join(methods(session,n) for n in ("getAudioOffsetMs","setAudioOffsetMs"))
source += (methods(session,"observeAudioOffset")+methods(session,"applyAudioOffset")+"""
        void finishOpening(){initialized=true;applyAudioOffset(item,audioOffsetMs);}
""" if observed else """
        Runnable observeAudioOffset(Runnable changed){return ()->{};}
        void finishOpening(){initialized=true;item.applyInitial(audioOffsetMs);}
""")
source += r"""
    }
    static int passed,total;
    static void check(String label,boolean yes){total++;if(yes)passed++;else System.out.println("FAIL "+label);}
    static Runnable witness(Session s,List<Long> values){return ()->values.add(s.getAudioOffsetMs());}
    public static void main(String[] args){
        var s=new Session();
        var seen=new ArrayList<Long>();
        s.observeAudioOffset(witness(s,seen));
        var i=s.item;
        s.setAudioOffsetMs(200);
        i.refresh();
        check("queued only",seen.isEmpty() && s.getAudioOffsetMs()==200 && i.worker.state.confirmed()==0);
        i.worker.confirm(1L,200L); i.refresh(); i.refresh();
        check("accepted completion once",seen.equals(List.of(200L)));
        seen.clear();s.setAudioOffsetMs(500);i.refresh();
        check("optimistic read stays for normal relative controls",s.getAudioOffsetMs()==500 && seen.isEmpty());
        i.worker.confirm(2L,null);i.refresh();
        check("native rejection publishes applied prior value without a new player state",seen.equals(List.of(200L)) && s.getAudioOffsetMs()==200);
        seen.clear();s.setAudioOffsetMs(300);s.setAudioOffsetMs(400);
        i.worker.confirm(3L,300L);i.refresh();
        check("superseded receipt quiet",seen.isEmpty() && s.getAudioOffsetMs()==400);
        i.worker.confirm(4L,400L);i.refresh();
        check("rapid changes settle latest once",seen.equals(List.of(400L)));
        seen.clear();s.setAudioOffsetMs(600);i.worker.retire();i.refresh();i.refresh();
        check("terminal current item refreshes once with actual value",seen.equals(List.of(400L)) && s.getAudioOffsetMs()==400);
        seen.clear();s.setAudioOffsetMs(700);i.refresh();
        check("zero receipt neither writes nor notifies",i.worker.requested==5 && seen.isEmpty());

        var itemChange=new Session();var replacementSeen=new ArrayList<Long>();itemChange.observeAudioOffset(witness(itemChange,replacementSeen));
        var previous=itemChange.item;itemChange.setAudioOffsetMs(200);itemChange.item=new MpvItemPlayer();
        previous.worker.confirm(1L,200L); previous.refresh();
        check("late previous item cannot update UI",replacementSeen.isEmpty());
        itemChange.setAudioOffsetMs(700);itemChange.item.worker.confirm(1L,700L);itemChange.item.refresh();
        check("new item retains live observer",replacementSeen.equals(List.of(700L)));

        var lifecycle=new Session();var currentSeen=new ArrayList<Long>();var callback=witness(lifecycle,currentSeen);
        var first=lifecycle.observeAudioOffset(callback);lifecycle.setAudioOffsetMs(200);
        var second=lifecycle.observeAudioOffset(callback);first.run();lifecycle.item.worker.confirm(1L,200L);lifecycle.item.refresh();
        check("replacement observer sees same item settle after old unregister",currentSeen.equals(List.of(200L)));
        currentSeen.clear();
        lifecycle.setAudioOffsetMs(600);lifecycle.item.worker.confirm(2L,600L);lifecycle.item.refresh();
        check("old unregister cannot detach new registration",currentSeen.equals(List.of(600L)));
        currentSeen.clear();lifecycle.setAudioOffsetMs(800);second.run();
        lifecycle.item.worker.confirm(3L,800L);lifecycle.item.refresh();
        check("released observer cannot answer delayed callback",currentSeen.isEmpty());
        lifecycle.observeAudioOffset(callback);lifecycle.setAudioOffsetMs(900);lifecycle.item.closing=true;
        lifecycle.item.worker.confirm(4L,900L);lifecycle.item.refresh();
        check("released item cannot answer delayed callback",currentSeen.isEmpty());

        var beforeOpening=new Session();var initialSeen=new ArrayList<Long>();
        beforeOpening.initialized=false;beforeOpening.observeAudioOffset(witness(beforeOpening,initialSeen));
        beforeOpening.setAudioOffsetMs(115);check("before a worker attaches keep remembered value",beforeOpening.getAudioOffsetMs()==115);
        beforeOpening.finishOpening();beforeOpening.item.worker.confirm(1L,null);beforeOpening.item.refresh();
        check("initial worker rejection reconciles saved preference",initialSeen.equals(List.of(37L)) && beforeOpening.getAudioOffsetMs()==37);
        var notObserved=new Session();notObserved.setAudioOffsetMs(115);
        check("no observer still applies existing worker command",notObserved.item.worker.pending.audioDelayMs==115L);
        var reopenedSeen=new ArrayList<Long>();
        notObserved.observeAudioOffset(witness(notObserved,reopenedSeen));
        notObserved.item.worker.confirm(1L,null);notObserved.item.refresh();
        check("a panel reopened while a command is pending sees its eventual rejection",reopenedSeen.equals(List.of(37L)));
        System.out.println("TV_MPV_AUDIO_SETTLEMENT "+passed+"/"+total+" production Java queue and callback; no native player");
        if(passed!=total)System.exit(1);
    }
}
"""
if observed:
    assert "settleAudioOffset(sample.confirmed(), terminal);" in methods(item,"refresh"), "actual worker refresh must deliver"
    assert "applyAudioOffset(item, audioOffsetMs)" in methods(session,"refresh"), "initial delay must be tracked"
with TemporaryDirectory() as temp:
    output = Path(temp) / "AudioReceipt.java"
    output.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-Dfile.encoding=UTF-8", str(output)], check=True)
