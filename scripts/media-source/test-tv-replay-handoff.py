"""Project the real MPV natural loop event and Surface handoff; no media, JNI or wall-clock race."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re
import subprocess
import sys

here = Path(__file__).resolve().parent
worker = (here / "MpvPlaybackWorker.java").read_text()
item = (here / "MpvItemPlayer.java").read_text()
player = (here / "MpvTvSession.java").read_text()


def method(src, name):
    body, = re.findall(r"(?ms)^    [A-Za-z][\w ]+ " + name + r"\(.*?^    \}", src)
    return body


types, = re.findall(r"(?ms)^    enum Phase .*?(?=^    private record Rate)", worker)
event, = re.findall(r"(?ms)^            if \(event == SEEK && !seeking .*?^            \}", worker)
src = """
package com.fingmi593.tv;
import androidx.media3.common.C;
import androidx.media3.common.text.SubtitleOffsets;
import com.fongmi.android.tv.probe.MpvTrackSnapshot;
final class Handoff {
    // Types.
    static class Changes { long seekMs, sequence; }
    final Changes pending = new Changes();
    long endingMs, requested, requestedSeekMs, requestedSeekSequence;
    boolean current = true;
    boolean current() { return current; }
    Snapshot state;
    // Worker.
    static class Loop {
        boolean reset;
        long start = -1;
        void resetAudio(Object ignored) { reset = true; }
        void seekStart(long ms) { start = ms; }
    }
    void rewind(boolean looping) {
        final int SEEK = 20, event = SEEK;
        boolean seeking = false, restarted = true;
        Object capture = null, text = new Object(), ticket = new Object();
        long since, seekReceipt = 1;
        var session = new Loop();
        // Loop event.
        if (looping != (seeking && !restarted && seekReceipt == 0 && session.reset &&
                session.start == 0 && text == null)) throw new AssertionError("not a native loop seek");
    }
    static class Item {
        final Handoff worker = new Handoff();
        boolean closing;
        long firstSubtitleOffsetSequence;
        void verifyApplicationThread() {}
        void release() { closing = true; worker.current = false; }
        long getAudioOffsetMs() { return 37; }
        // Item.
    }
    static class Screen {
        final Screen slot = this;
        Item item = new Item();
        boolean initialized = true, opening;
        Object captions = new Object();
        long position = 1200, audioOffsetMs;
        SubtitleOffsets offsets=SubtitleOffsets.ZERO;
        void retire() {}
        boolean draining() { return false; }
        void schedule() { throw new AssertionError(); }
        // Detach.
    }
    static void timingHandoff() {
        int pass=0,total=0;
        for (String mode : new String[]{"confirmed","nextPending","restoring","rejected","retired"}) {
            var screen=new Screen();
            var item=screen.item;
            var worker=item.worker;
            var previous=new SubtitleOffsets(50,-70);
            var applied=new SubtitleOffsets(131,-55);
            screen.offsets=previous;
            item.firstSubtitleOffsetSequence=3;
            worker.requested=mode.equals("nextPending")?4:3;
            long confirmed=mode.equals("restoring")?2:3;
            SubtitleOffsets real=mode.equals("restoring")?SubtitleOffsets.ZERO:mode.equals("rejected")?previous:applied;
            worker.state=new Snapshot(Phase.READY,new MpvOwnedBridge.Clock(200,4000,false,true,1,1),real,null,confirmed);
            worker.current=!mode.equals("retired");
            screen.detach(true);
            total++;
            SubtitleOffsets expected=mode.equals("confirmed")||mode.equals("nextPending")?applied:previous;
            if(screen.offsets.equals(expected)) pass++; else System.out.println("FAIL subtitle surface " + mode);
        }
        System.out.println("TV_SUBTITLE_SURFACE_RECEIPT " + pass + "/" + total + " projected host");
        if(pass!=total)throw new AssertionError("subtitle surface receipt");
    }

    public static void main(String[] args) {
        int total = 0, failed = 0;
        for (long last : new long[]{3500, 3999, 4000}) for (String mode : new String[]{
                "loop", "disabled", "prior", "later", "old", "restarted", "closed", "discard"}) {
            var screen = new Screen();
            var item = screen.item;
            var w = item.worker;
            var clock = new MpvOwnedBridge.Clock(last, 4000, false, true, 1, 1);
            w.state = new Snapshot(Phase.READY, clock, SubtitleOffsets.ZERO, null, 0);
            if (mode.equals("prior") || mode.equals("old")) {
                if (w.seek(2345) != 1) throw new AssertionError();
                if (mode.equals("old")) w.state = new Snapshot(Phase.READY, clock, SubtitleOffsets.ZERO, null, 1);
            }
            w.rewind(!mode.equals("disabled"));
            if (w.state.clock() != clock || w.state.confirmed() != (mode.equals("old") ? 1 : 0))
                throw new AssertionError("loop must not manufacture a decoded clock or seek receipt");
            if (mode.equals("later") && w.seek(2345) != 1) throw new AssertionError();
            if (mode.equals("closed")) item.closing = true;
            if (mode.equals("restarted")) w.state = new Snapshot(Phase.READY,
                    new MpvOwnedBridge.Clock(23, 4000, false, true, 1, 1), SubtitleOffsets.ZERO, null, 0);
            screen.detach(!mode.equals("discard"));
            long expected = switch (mode) {
                case "disabled" -> Math.min(last, 3999);
                case "prior", "later" -> 2345;
                case "closed", "discard" -> 1200;
                case "restarted" -> 23;
                default -> 0;
            };
            if (screen.position != expected || screen.audioOffsetMs != 37 || !item.closing ||
                    w.resumePositionMs() != C.TIME_UNSET) failed++;
            total++;
        }
        System.out.println("TV_REPLAY_HANDOFF " + (total - failed) + "/" + total + " projected host");
        if (failed != 0) throw new AssertionError("wrong loop handoff: " + failed);
        timingHandoff();
    }
}
"""
src = src.replace("// Types.", types).replace("// Loop event.", event)
src = src.replace("// Worker.", "\n".join(method(worker, n) for n in
        ("snapshot", "window", "playerTarget", "controllable", "seek", "resumePositionMs")))
owns_offset_receipt = "confirmedSubtitleOffsets()" in item
src = src.replace("// Item.", method(item, "resumePositionMs")
                  + (method(item, "confirmedSubtitleOffsets") if owns_offset_receipt else ""))
src = src.replace("// Detach.", method(player, "detach")
                  + (method(player, "rememberConfirmedSubtitleOffsets").replace("MpvItemPlayer current", "Item current")
                     if owns_offset_receipt else ""))
with TemporaryDirectory() as temp:
    path = Path(temp, "Handoff.java")
    path.write_text(src)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-source", "17", "-target", "17", "-Xlint:-options", "-cp", sys.argv[1], "-d", temp, str(path)], check=True)
    subprocess.run(["java", "-cp", temp + os.pathsep + sys.argv[1], "com.fingmi593.tv.Handoff"], check=True)
