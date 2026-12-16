# SPDX-License-Identifier: GPL-3.0-only
"""Exercise real MPV subtitle timing ownership/settlement with controlled Java backends; no JNI."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
worker = (here / "MpvPlaybackWorker.java").read_text(encoding="utf-8")
item = (here / "MpvItemPlayer.java").read_text(encoding="utf-8")
session = (here / "MpvTvSession.java").read_text(encoding="utf-8")


def methods(source, name):
    hits = re.findall(r"(?ms)^    (?:private |public |static |final |synchronized )*[\w<>.?]+ " + name +
                      r"\([^{}]*\) \{.*?^    \}", source)
    if not hits:
        raise ValueError(name)
    return "\n".join(hits)


updated = "settleSubtitleOffsets(" in item
source = r"""
import java.util.*;
import java.util.function.BooleanSupplier;
class CaptionReceipt {
    static final class SubtitleOffsets {
        final long primaryMs,secondaryMs;
        SubtitleOffsets(long a,long b){primaryMs=a;secondaryMs=b;}
        @Override public boolean equals(Object o){return o instanceof SubtitleOffsets p && primaryMs==p.primaryMs && secondaryMs==p.secondaryMs;}
    }
    static SubtitleOffsets offset(long a,long b){return new SubtitleOffsets(a,b);}
    static class MpvOwnedBridge {
        static class RenderTicket {}
        boolean active=true;
        int calls;
        boolean current(RenderTicket ignored){calls++;return active;}
    }
    static class MpvOpenSession {
        final MpvOwnedBridge owner=new MpvOwnedBridge();
        int writes,reads;
        boolean reject,loseAfterRead,unreadable;
        SubtitleOffsets current=offset(50,-70);
        MpvOwnedBridge player(){return owner;}
        boolean setSubtitleOffsets(MpvOwnedBridge.RenderTicket ticket,SubtitleOffsets wanted){
            if(!owner.current(ticket))return false;
            writes++;
            if(reject)return false;
            current=wanted;
            return true;
        }
        SubtitleOffsets getSubtitleOffsets(MpvOwnedBridge.RenderTicket ticket){
            if(!owner.current(ticket))return null;
            reads++;if(loseAfterRead)owner.active=false;
            return unreadable?null:current;
        }
    }
    interface ListenableFuture<T> {}
    static final class Receipt implements ListenableFuture<Void> {}
    static class MpvPlaybackWorker {
        enum Phase { READY, SEEKING, RETIRED }
        record Snapshot(Phase phase,long confirmed,SubtitleOffsets offsets){}
        static class Changes {SubtitleOffsets offsets;Long audioDelayMs;long sequence;}
        Snapshot state=new Snapshot(Phase.READY,0,offset(50,-70));
        Changes pending=new Changes();
        long requested,subtitleReceipt,audioReceipt,requestedAudioMs;
        long appliedAudioMs=37;
        SubtitleOffsets requestedOffsets;
        boolean retiring;
        BooleanSupplier owner=()->true;
        Snapshot snapshot(){return current()?state:new Snapshot(Phase.RETIRED,0,null);}
        void confirm(long sequence,SubtitleOffsets applied){state=new Snapshot(state.phase(),sequence,applied);}
""" + "\n".join(methods(worker,n) for n in ("current","controllable","validOffsets","setSubtitleOffsets","subtitleOffsets","setAudioOffsetMs","audioOffsetMs")) + r"""
    }
    static class MpvItemPlayer {
        record OffsetCompletion(long sequence,Runnable changed){}
        record AudioOffsetCompletion(long sequence,Runnable changed){}
        final MpvPlaybackWorker worker=new MpvPlaybackWorker();
        AudioOffsetCompletion audioOffsetCompletion;
        OffsetCompletion subtitleOffsetCompletion;
        long firstSubtitleOffsetSequence;
        boolean closing;
        void verifyApplicationThread(){}
        ListenableFuture<?> queued(long sequence){return new Receipt();}
"""
source += methods(item,"setAudioOffsetMs")+methods(item,"settleAudioOffset")+methods(item,"getAudioOffsetMs")
if updated:
    source += methods(item,"settleSubtitleOffsets")+methods(item,"confirmedSubtitleOffsets") + r"""
        void refresh(){
            settleAudioOffset(worker.state.confirmed(),worker.state.phase()==MpvPlaybackWorker.Phase.RETIRED);
            settleSubtitleOffsets(worker.state.confirmed(),worker.state.phase()==MpvPlaybackWorker.Phase.RETIRED);
        }
"""
else:
    source += """
        void refresh(){settleAudioOffset(worker.state.confirmed(),worker.state.phase()==MpvPlaybackWorker.Phase.RETIRED);}
"""
source += methods(item,"setSubtitleOffsets")+methods(item,"getSubtitleOffsets")+r"""
    }
    static class Session {
        record OffsetObserver(Runnable changed){}
        OffsetObserver subtitleOffsetObserver;
        MpvItemPlayer item=new MpvItemPlayer();
        boolean initialized=true,released;
        SubtitleOffsets offsets=offset(50,-70);
        void verifyApplicationThread(){}
"""
source += methods(session,"getSubtitleOffsets")+methods(session,"setSubtitleOffsets")
if updated:
    source += methods(session,"observeSubtitleOffsets")+methods(session,"rememberConfirmedSubtitleOffsets")+methods(session,"applySubtitleOffsets")+"""
        void finishOpening(){initialized=true;applySubtitleOffsets(item,offsets);}
"""
    source += "    }\n"+methods(worker,"applySubtitleOffsetChange")
    assert "applySubtitleOffsetChange(session, ticket, change.offsets)" in methods(worker,"play")
    assert "settleSubtitleOffsets(sample.confirmed(), terminal);" in methods(item,"refresh")
    assert "applySubtitleOffsets(item, offsets)" in methods(session,"refresh")
else:
    source += r"""
        Runnable observeSubtitleOffsets(Runnable changed){return ()->{};}
        void finishOpening(){initialized=true;item.setSubtitleOffsets(offsets);}
    }
    // Project the actual previous branch that decided whether to fail the item.
    private static boolean applySubtitleOffsetChange(MpvOpenSession session,MpvOwnedBridge.RenderTicket ticket,SubtitleOffsets value){
        OLD_WORKER_BRANCH
        return true;
    }
"""
    original = re.search(r"(?m)^            if \(change\.offsets != null && !session\.setSubtitleOffsets\(ticket, change\.offsets\)\) return Phase\.FAILED;",worker)[0]
    source = source.replace("OLD_WORKER_BRANCH", original.strip().replace("change.offsets", "value").replace("return Phase.FAILED", "return false"))
source += r"""
    static int passed,total;
    static void check(String label,boolean yes){total++;if(yes)passed++;else System.out.println("FAIL "+label);}
    static void workerPolicy(){
        var ticket=new MpvOwnedBridge.RenderTicket();
        var healthy=new MpvOpenSession();var pair=offset(137,-82);
        check("accepted valid pair",applySubtitleOffsetChange(healthy,ticket,pair) && healthy.current.equals(pair));
        var refused=new MpvOpenSession();refused.reject=true;
        check("valid timing refused keeps the readable current movie",applySubtitleOffsetChange(refused,ticket,pair) &&
            refused.current.equals(offset(50,-70)) && refused.reads==1);
        var old=new MpvOpenSession();old.owner.active=false;
        check("lost ticket never continues or reads timing",!applySubtitleOffsetChange(old,ticket,pair) && old.reads==0 && old.writes==0);
        refused.loseAfterRead=true;
        check("lost ticket during readback does not count as recoverable",!applySubtitleOffsetChange(refused,ticket,pair));
        var unreadable=new MpvOpenSession();unreadable.reject=true;unreadable.unreadable=true;
        check("unreadable state is not treated as success",!applySubtitleOffsetChange(unreadable,ticket,pair));
    }
    public static void main(String[] args){
        workerPolicy();
        var prior=offset(50,-70);
        var s=new Session();var played=s.item;
        var values=new ArrayList<SubtitleOffsets>();
        s.observeSubtitleOffsets(()->values.add(s.getSubtitleOffsets()));
        s.setSubtitleOffsets(offset(100,0));played.refresh();
        check("queued pair visible while setting remains pending",values.isEmpty() && s.getSubtitleOffsets().equals(offset(100,0)));
        played.worker.confirm(1,prior);played.refresh();played.refresh();
        check("refused pair reconciles both sliders without terminating",values.equals(List.of(prior)) && s.getSubtitleOffsets().equals(prior) && s.offsets.equals(prior));

        values.clear();
        s.setSubtitleOffsets(offset(125,75));s.setSubtitleOffsets(offset(151,75));
        played.worker.confirm(2,offset(125,75));played.refresh();
        check("superseded pair does not replace latest edit",values.isEmpty() && s.getSubtitleOffsets().equals(offset(151,75)));
        played.worker.confirm(3,offset(151,75));played.refresh();
        check("linked offsets settle as one pair",values.equals(List.of(offset(151,75))) && s.offsets.equals(offset(151,75)));
        values.clear();s.setSubtitleOffsets(offset(400001,0));played.refresh();
        check("invalid pair is never enqueued",values.isEmpty() && played.worker.requested==3 && s.getSubtitleOffsets().equals(offset(151,75)));

        var other=new MpvItemPlayer();values.clear();
        s.setSubtitleOffsets(offset(100,-110));s.item=other;
        played.worker.confirm(4,offset(100,-110));played.refresh();
        check("late outgoing subtitle completion cannot update incoming panel",values.isEmpty());
        s.setSubtitleOffsets(offset(10,-11));other.worker.confirm(1,offset(10,-11));other.refresh();
        check("incoming item keeps current observer",values.equals(List.of(offset(10,-11))));

        values.clear();s.setSubtitleOffsets(offset(501,502));
        other.worker.state=new MpvPlaybackWorker.Snapshot(MpvPlaybackWorker.Phase.RETIRED,1,null);other.refresh();
        check("terminal item retains last accepted fallback instead of requested values",values.equals(List.of(offset(10,-11))) && s.offsets.equals(offset(10,-11)));

        var reopening=new Session();reopening.setSubtitleOffsets(offset(800,900));
        var oldValues=new ArrayList<SubtitleOffsets>();var newValues=new ArrayList<SubtitleOffsets>();
        Runnable previous=reopening.observeSubtitleOffsets(()->oldValues.add(reopening.getSubtitleOffsets()));
        Runnable current=reopening.observeSubtitleOffsets(()->newValues.add(reopening.getSubtitleOffsets()));
        previous.run();reopening.item.worker.confirm(1,prior);reopening.item.refresh();
        check("old observer cancellation leaves reopened current panel",oldValues.isEmpty() && newValues.equals(List.of(prior)));
        newValues.clear();reopening.setSubtitleOffsets(offset(91,7));current.run();
        reopening.item.worker.confirm(2,offset(91,7));reopening.item.refresh();
        check("closed panel gets no completion",newValues.isEmpty() && reopening.offsets.equals(offset(91,7)));

        var opening=new Session();opening.initialized=false;var opened=new ArrayList<SubtitleOffsets>();
        opening.observeSubtitleOffsets(()->opened.add(opening.getSubtitleOffsets()));
        opening.setSubtitleOffsets(offset(300,0));opening.finishOpening();opening.item.worker.confirm(1,prior);opening.item.refresh();
        check("opening-time fallback reconciles to actual timing",opened.equals(List.of(prior)) && opening.offsets.equals(prior));
        var dual=new Session();var captionEvents=new ArrayList<SubtitleOffsets>();var audioEvents=new ArrayList<Long>();
        dual.observeSubtitleOffsets(()->captionEvents.add(dual.getSubtitleOffsets()));
        dual.setSubtitleOffsets(offset(91,-9));
        dual.item.setAudioOffsetMs(400,()->audioEvents.add(dual.item.getAudioOffsetMs()));
        dual.item.worker.confirm(1,offset(91,-9));dual.item.refresh();
        check("subtitle settlement does not consume a pending audio receipt",captionEvents.equals(List.of(offset(91,-9))) && audioEvents.isEmpty());
        dual.item.worker.appliedAudioMs=400;
        dual.item.worker.confirm(2,offset(91,-9));dual.item.refresh();
        check("audio arrives independently without duplicate subtitle callback",audioEvents.equals(List.of(400L)) && captionEvents.size()==1);
        System.out.println("TV_MPV_SUBTITLE_SETTLEMENT "+passed+"/"+total+" actual Java offset methods and synthetic worker clock; no native");
        if(passed!=total)System.exit(1);
    }
}
"""
with TemporaryDirectory() as d:
    file = Path(d) / "CaptionReceipt.java"
    file.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-Dfile.encoding=UTF-8", str(file)], check=True)
