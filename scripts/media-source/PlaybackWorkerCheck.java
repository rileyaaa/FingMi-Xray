package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.video.MpvVideoEqualizer;

import androidx.media3.common.C;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.util.TrackChoiceCheck;
import androidx.media3.mpvplayer.EdlFormatCheck;
import java.io.IOException;
import com.fongmi.android.tv.probe.MpvTrackSnapshot;
import com.fongmi.android.tv.utils.SubtitleOffsetUtil;
import java.nio.channels.FileChannel;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import java.util.function.Predicate;

public final class PlaybackWorkerCheck {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static MpvPlaybackWorker.Snapshot until(MpvPlaybackWorker worker,
                                                     Predicate<MpvPlaybackWorker.Snapshot> match)
            throws InterruptedException {
        long start = System.nanoTime();
        while (System.nanoTime() - start < 8_000_000_000L) {
            var s = worker.snapshot();
            if (match.test(s)) return s;
            if (s.phase() == MpvPlaybackWorker.Phase.FAILED || s.phase() == MpvPlaybackWorker.Phase.ENDED)
                throw new AssertionError("Unexpected terminal: " + s);
            Thread.sleep(5);
        }
        throw new AssertionError("Not ready: " + worker.snapshot());
    }

    private static MpvOwnedBridge.Edl parts(FileChannel channel, long first, long second,
                                            BooleanSupplier owner) throws Exception {
        return MpvPlaybackWorker.bindTimeline(EdlFormatCheck.timeline(5), owner, uri -> {
            if (uri.equals(EdlFormatCheck.source(0)))
                return MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
            if (uri.equals(EdlFormatCheck.source(1)))
                return MpvProgressiveInput.borrowLocal(channel, 7 + first + 13, second, owner);
            throw new AssertionError("Changed item URI");
        });
    }

    private static void timelineFailures(FileChannel channel, long first, BooleanSupplier owner) throws Exception {
        var saved = MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
        for (var bad : new String[]{"local:a", "a|||1***b|||0", "a|||1***b|||4398046511103",
                "a|||1***b", EdlFormatCheck.timeline(33)}) {
            try {
                MpvPlaybackWorker.bindTimeline(bad, owner, key -> { throw new AssertionError("Premature bind"); });
                throw new AssertionError("Invalid timeline accepted");
            } catch (IllegalArgumentException expected) {
                check(saved.maySubmitToNative());
            }
        }
        var item = EdlFormatCheck.timeline(2);
        try {
            MpvPlaybackWorker.bindTimeline(item, owner, uri -> saved);
            throw new AssertionError("One input accepted for two parts");
        } catch (IllegalArgumentException expected) {
            check(saved.maySubmitToNative());
        }
        try {
            MpvPlaybackWorker.bindTimeline(item, () -> true, uri -> saved);
            throw new AssertionError("Unrelated input accepted");
        } catch (IOException expected) {
            check(saved.maySubmitToNative());
        }
        var live = new AtomicBoolean(true);
        BooleanSupplier transientOwner = live::get;
        var revoked = MpvProgressiveInput.borrowLocal(channel, 7, first, transientOwner);
        try {
            MpvPlaybackWorker.bindTimeline(item, transientOwner, uri -> {
                check(live.compareAndSet(true, false));
                return revoked;
            });
            throw new AssertionError("Revoked part accepted");
        } catch (IOException expected) {
            check(!revoked.maySubmitToNative() && saved.maySubmitToNative());
        }
        check(MpvPlaybackWorker.bindTimeline(EdlFormatCheck.timeline(32), owner,
                uri -> MpvProgressiveInput.borrowLocal(channel, 7, first, owner)).ownerCurrent());
        System.out.println("OPEN_TV_TIMELINE real app parser; max 32 leases, invalid group/owner/expiry rejected");
    }

    private static int selected(MpvTrackSnapshot snapshot, int type, int mask) {
        return snapshot.tracks.stream().filter(x -> x.type == type && (x.flags & mask) != 0)
                .mapToInt(x -> x.id).findFirst().orElse(0);
    }

    private static void selectChapters(BooleanSupplier owner) throws Exception {
        try (var channel = FileChannel.open(Path.of("dual.mkv"))) {
            androidx.media3.common.MediaChapter old = null;
            for (int session = 0; session < 2; session++) {
                var input = MpvProgressiveInput.borrowLocal(channel, 0, channel.size(), owner);
                try (var worker = MpvPlaybackWorker.prepare(new Object(), input, C.TIME_UNSET, false)) {
                    until(worker, x -> x.phase() == MpvPlaybackWorker.Phase.READY);
                    var initial = worker.chapters();
                    check(initial.size() == 3 && initial.get(0).selected && !initial.get(1).selected);
                    check(initial.get(0).label.equals("開始 🎬") && initial.get(1).label.equals("第二章"));
                    check(initial.get(1).timeUs == 1250000 && initial.get(2).timeUs == 3000000);
                    check(worker.selectChapter(old) == 0);
                    old = initial.get(1);
                    check(worker.selectChapter(old) == 1);
                    var moved = until(worker, x -> x.confirmed() == 1);
                    check(moved.clock().paused() && moved.clock().positionMs() == 1250);
                    check(worker.chapters().get(1).selected && !worker.chapters().get(0).selected);
                    check(worker.selectChapter(initial.get(2)) == 2);
                    until(worker, x -> x.confirmed() == 2);
                    check(worker.chapters().get(2).selected && !worker.chapters().get(1).selected);
                    check(worker.seek(100) == 3);
                    until(worker, x -> x.confirmed() == 3);
                    check(worker.chapters().get(0).selected);
                    check(initial.get(0).selected && !initial.get(1).selected);
                }
            }
        }
        System.out.println("OPEN_MPV_CHAPTERS real Matroska: UTF-8 + emoji, 2 owners, stale rows, 1.25s / 3s seeks and rewind");
    }

    private static void selectTracks(BooleanSupplier owner) throws Exception {
        try (var channel = FileChannel.open(Path.of("dual.mkv"))) {
            var input = MpvProgressiveInput.borrowLocal(channel, 0, channel.size(), owner);
            try (var worker = MpvPlaybackWorker.prepare(new Object(), input, C.TIME_UNSET, false)) {
                var initial = until(worker, x -> x.phase() == MpvPlaybackWorker.Phase.READY).tracks();
                check(initial != null && initial.tracks.size() == 4);
                check(selected(initial, MpvTrackSnapshot.AUDIO, 1) == 1);
                check(initial.tracks.stream().anyMatch(x -> x.type == MpvTrackSnapshot.AUDIO && x.id == 2 &&
                        x.title.equals("音軌二") && x.sampleRate == 48000 && x.channels == 1));
                check(worker.select(initial, 0, 1, 2) == 0 && worker.select(initial, 3, 0, 0) == 0 &&
                        worker.select(initial, 2, 1, 1) == 0 && worker.select(initial, 1, 2, 3) == 0);
                int restoredAudio = TrackChoiceCheck.restoredAudio(initial);
                check(worker.select(initial, restoredAudio, 1, 2) == 1);
                var both = until(worker, x -> x.confirmed() == 1).tracks();
                check(selected(both, MpvTrackSnapshot.AUDIO, 1) == 2);
                check(selected(both, MpvTrackSnapshot.SUBTITLE, 1) == 1);
                check(selected(both, MpvTrackSnapshot.SUBTITLE, 8) == 2);
                check(worker.select(initial, 1, 2, 1) == 0);
                check(worker.select(both, 2, 2, 1) == 2);
                var swap = until(worker, x -> x.confirmed() == 2).tracks();
                check(selected(swap, MpvTrackSnapshot.SUBTITLE, 1) == 2);
                check(selected(swap, MpvTrackSnapshot.SUBTITLE, 8) == 1);
                check(worker.selectPrimary(swap, 2, 0, false) == 3);
                var promoted = until(worker, x -> x.confirmed() == 3).tracks();
                check(selected(promoted, MpvTrackSnapshot.SUBTITLE, 1) == 1);
                check(selected(promoted, MpvTrackSnapshot.SUBTITLE, 8) == 0);
                check(worker.select(promoted, 2, 1, 2) == 4);
                var restored = until(worker, x -> x.confirmed() == 4).tracks();
                check(selected(restored, MpvTrackSnapshot.SUBTITLE, 8) == 2);
                check(worker.selectPrimary(restored, 2, 1, true) == 5);
                var muted = until(worker, x -> x.confirmed() == 5).tracks();
                check(selected(muted, MpvTrackSnapshot.SUBTITLE, 1) == 0);
                check(selected(muted, MpvTrackSnapshot.SUBTITLE, 8) == 0);
                check(worker.seek(0) == 6);
                var ready = until(worker, x -> x.confirmed() == 6);
                check(ready.clock().paused() && selected(ready.tracks(), MpvTrackSnapshot.AUDIO, 1) == 2);
                check(worker.pause(false) == 7 && worker.awaitRelease(8, TimeUnit.SECONDS));
                check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.ENDED);
                check(worker.select(muted, 1, 1, 2) == 0 && worker.snapshot().tracks() == null);
                java.nio.file.Files.move(Path.of("edl-output.wav"), Path.of("selected.wav"));
                System.out.println("OPEN_MPV_TRACKS 2 audio + 2 ASS; select, swap, promote, restore, disable, stale list, seek, EOF");
            }
        }
    }

    private static void sidecarPlayback(BooleanSupplier owner) throws Exception {
        var cue = new androidx.media3.common.text.SubtitleContent.Entry(0, 2_000_000, "譯文 👋 & text", false);
        var content = new androidx.media3.common.text.SubtitleContent(java.util.List.of(cue),
                androidx.media3.common.text.SubtitleContent.State.COMPLETE);
        var request = new MpvPlaybackWorker.Sidecar(1, content);
        for (var unsuitable : java.util.List.of(androidx.media3.common.text.SubtitleContent.UNSUPPORTED,
                androidx.media3.common.text.SubtitleContent.LOADING,
                new androidx.media3.common.text.SubtitleContent(java.util.List.of(cue),
                        androidx.media3.common.text.SubtitleContent.State.TRUNCATED))) {
            try {
                new MpvPlaybackWorker.Sidecar(2, unsuitable);
                throw new AssertionError("Unfinished sidecar was accepted");
            } catch (IOException ok) { }
        }
        try (var channel = FileChannel.open(Path.of("dual.mkv"))) {
            var input = MpvProgressiveInput.borrowLocal(channel, 0, channel.size(), owner);
            try (var worker = MpvPlaybackWorker.prepare(new Object(), input, C.TIME_UNSET, false)) {
                var initial = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY).tracks();
                int primary = selected(initial, MpvTrackSnapshot.SUBTITLE, 1);
                check(primary == 1);
                check(worker.origin(initial, 1) == 3 && worker.origin(initial, 2) == 4 &&
                        worker.origin(initial, -1) == -1);
                check(worker.addSidecar(request) == 1 && worker.addSidecar(request) == 0);
                var list = until(worker, s -> s.confirmed() == 1).tracks();
                check(request.installed() && list.tracks.size() == 5 && list != initial);
                var row = list.tracks.stream().filter(r -> r.title.equals(request.tag())).findFirst().orElseThrow();
                check(row.id == 3 && row.codec.equals("fm593-vtt") && row.flags == 0);
                check(selected(list, MpvTrackSnapshot.SUBTITLE, 1) == primary);
                check(worker.origin(initial, 1) == -1 && worker.origin(list, row.id) == -1 &&
                        worker.origin(list, 2) == 4);
                check(worker.select(initial, 1, 1, row.id) == 0);
                worker.sampleText(true);
                check(worker.select(list, 1, primary, row.id) == 2);
                var both = until(worker, s -> s.confirmed() == 2 && worker.text() != null &&
                        worker.text().secondary() != null).tracks();
                check(selected(both, MpvTrackSnapshot.SUBTITLE, 8) == row.id);
                var line = worker.text().secondary();
                check(line.track() == row.id && line.startUs() == 0 && line.endUs() == 2_000_000 &&
                        line.text().equals(cue.text));
                check(worker.seek(400) == 3);
                var moved = until(worker, s -> s.confirmed() == 3 && worker.text() != null &&
                        worker.text().primary() != null && worker.text().secondary() != null).tracks();
                check(worker.text().primary().text().equals("synthetic embedded ASS"));
                check(worker.select(moved, 1, row.id, 0) == 4);
                until(worker, s -> s.confirmed() == 4 && worker.text() != null &&
                        worker.text().primary() != null && worker.text().primary().track() == row.id);
                check(worker.text().secondary() == null);
                check(worker.seek(2400) == 5);
                until(worker, s -> s.confirmed() == 5 && worker.text() != null && worker.text().primary() == null);
                worker.sampleText(false);
                check(worker.text() == null);
            }
        }
        System.out.println("OPEN_MPV_SIDECAR auto insert, 2 live decoded texts, promote, expire after seek; stale owner rejected");
    }

    private static void repeatOne(BooleanSupplier owner) throws Exception {
        try (var channel = FileChannel.open(Path.of("long.wav"))) {
            for (boolean trim : new boolean[]{false, true}) {
                var input = MpvProgressiveInput.borrowLocal(channel, 0, channel.size(), owner);
                try (var worker = MpvPlaybackWorker.prepare(new Object(), input, trim ? 0 : 3000, false)) {
                    var first = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
                    check(first.clock().paused() && first.clock().durationMs() == 4000);
                    if (trim) worker.ending(3200);
                    long start;
                    synchronized (worker) {
                        check(worker.loop(false) > 0 && worker.loop(true) > 0);
                        check(worker.setAudioOffsetMs(-37) > 0 && worker.gain(0.45f) > 0);
                        start = worker.pause(false);
                    }
                    check(start > 0);
                    until(worker, s -> s.confirmed() >= start && !s.clock().paused() &&
                            s.clock().positionMs() >= (trim ? 350 : 3300));
                    var restart = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY &&
                            s.clock().positionMs() < 330 && !s.clock().paused());
                    check(restart.clock().durationMs() == 4000 && worker.audioOffsetMs() == -37 &&
                            worker.appliedGain() == 0.45f);
                    // Turning repeat off must let this occurrence terminate, even
                    // when the switch and a user seek are delivered together.
                    synchronized (worker) {
                        check(worker.loop(false) > 0);
                        if (!trim) check(worker.seek(3200) > 0);
                    }
                    check(worker.awaitRelease(6, TimeUnit.SECONDS));
                    check(worker.snapshot().phase() == (trim ? MpvPlaybackWorker.Phase.TRIMMED :
                            MpvPlaybackWorker.Phase.ENDED));
                    check(worker.loop(true) == 0 && channel.isOpen());
                    check(worker.replayFromEnd(first.clock(), C.TIME_UNSET) == 0);
                    check(worker.replayFromEnd(first.clock(), 4000) == (trim ? 799 : 3999));
                    check(worker.replayFromEnd(first.clock(), 310) == 310);
                    check(worker.replayFromEnd(first.clock(), -1) == C.TIME_UNSET);
                    check(worker.replayFromEnd(first.clock(), Long.MAX_VALUE) == C.TIME_UNSET);
                    check(worker.replayFromEnd(null, 0) == C.TIME_UNSET);
                    check(worker.replayFromEnd(new MpvOwnedBridge.Clock(0, 4000, false, false, 1, 1), 0)
                            == C.TIME_UNSET);
                    System.out.println("OPEN_MPV_REPEAT " + (trim ? "ending" : "natural")
                            + " resumed at " + restart.clock().positionMs() + " ms, disabled -> " + worker.snapshot().phase());
                }
            }
        }
    }

    private static void endingAndVisibility(BooleanSupplier owner) throws Exception {
        try (var channel = FileChannel.open(Path.of("dual.mkv"))) {
            var input = MpvProgressiveInput.borrowLocal(channel, 0, channel.size(), owner);
            try (var worker = MpvPlaybackWorker.prepare(new Object(), input, C.TIME_UNSET, false)) {
                var opened = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
                long original = opened.clock().durationMs();
                check(opened.clock().seekable() && original >= 3500);
                check(worker.gain(-1) == 0 && worker.gain(Float.NaN) == 0 && worker.gain(1.01f) == 0);
                check(worker.audioOffsetMs() == 0 && worker.setAudioOffsetMs(10001) == 0 &&
                        worker.setAudioOffsetMs(-10001) == 0);
                synchronized (worker) {
                    check(worker.gain(0.35f) > 0 && worker.gain(0) > 0);
                    check(worker.setAudioOffsetMs(-100) > 0 && worker.audioOffsetMs() == -100);
                    check(worker.setAudioOffsetMs(worker.audioOffsetMs() + 300) > 0 && worker.audioOffsetMs() == 200);
                    check(worker.pause(true) > 0);
                }
                var shifts = new SubtitleOffsets(37, -115);
                long seq = worker.setSubtitleOffsets(shifts);
                check(seq > 0);
                until(worker, s -> s.confirmed() == seq);
                // Hold the consumer between two TV slider updates. Changing secondary
                // must retain the just-edited primary even before the first receipt.
                long pair;
                synchronized (worker) {
                    var prev = worker.subtitleOffsets();
                    check(shifts.equals(prev));
                    check(worker.setSubtitleOffsets(SubtitleOffsetUtil.shift(prev, 100 - prev.primaryMs, true, false)) > seq);
                    var first = worker.subtitleOffsets();
                    check(new SubtitleOffsets(100, -115).equals(first));
                    pair = worker.setSubtitleOffsets(SubtitleOffsetUtil.shift(first, -200 - first.secondaryMs, false, true));
                    check(pair > seq && new SubtitleOffsets(100, -200).equals(worker.subtitleOffsets()));
                    check(worker.setSubtitleOffsets(new SubtitleOffsets(0, 300001)) == 0);
                    check(new SubtitleOffsets(100, -200).equals(worker.subtitleOffsets()));
                    check(shifts.equals(worker.snapshot().offsets()) && worker.snapshot().confirmed() < pair);
                }
                var confirmed = until(worker, s -> s.confirmed() == pair);
                check(new SubtitleOffsets(100, -200).equals(confirmed.offsets()));
                check(confirmed.offsets().equals(worker.subtitleOffsets()));
                long restore = worker.setSubtitleOffsets(shifts);
                check(restore > pair && shifts.equals(until(worker, s -> s.confirmed() == restore).offsets()));
                System.out.println("OPEN_MPV_SUBTITLE_PAIR pending 100/-115 -> 100/-200, confirmed, restored 37/-115");
                for (int n = 0; n < 4; n++) {
                    var display = new MpvPlaybackWorker.Visible((n & 1) != 0, (n & 2) != 0);
                    worker.visibility(display.main(), display.second());
                    var actual = until(worker, s -> display.equals(worker.appliedVisibility()));
                    check(actual.clock().paused() && shifts.equals(actual.offsets()) && worker.audioOffsetMs() == 200);
                    check(worker.appliedGain() == 0);
                }
                for (int fps : new int[]{60, 120, 0}) {
                    var motion = new MpvPlaybackWorker.Filter(true, new int[]{fps});
                    long receipt = worker.filter(motion);
                    check(receipt > 0);
                    until(worker, s -> s.confirmed() >= receipt);
                    check(motion.accepted());
                }
                for (int gain : new int[]{-200, 0}) {
                    var sound = new MpvPlaybackWorker.Filter(false, new int[]{1, 48000, 0, gain, 0, 0, 0, 0});
                    long receipt = worker.filter(sound);
                    check(receipt > 0);
                    until(worker, s -> s.confirmed() >= receipt);
                    check(sound.accepted());
                }
                var invalid = new MpvPlaybackWorker.Filter(true, new int[]{70});
                long refused = worker.filter(invalid);
                check(refused > 0);
                until(worker, s -> s.confirmed() >= refused);
                check(!invalid.accepted() && worker.snapshot().clock().paused());
                System.out.println("OPEN_MPV_CONFIRMED 5 worker filters and rejected graph preserve playback");
                worker.ending(Long.MAX_VALUE);
                check(worker.window(original) == original && worker.window(C.TIME_UNSET) == C.TIME_UNSET);
                worker.ending(original);
                check(worker.window(original) == original);
                worker.ending(original - 600);
                check(worker.window(original) == 600 && worker.seek(600) == 0);
                long moved;
                synchronized (worker) {
                    check(worker.audioOffsetMs() == 200 && worker.setAudioOffsetMs(-115) > 0 && worker.gain(.35f) > 0);
                    moved = worker.seek(200);
                }
                check(moved > 0);
                check(until(worker, s -> s.confirmed() == moved).clock().paused());
                check(worker.audioOffsetMs() == -115 && worker.appliedGain() == .35f);
                long reset = worker.setAudioOffsetMs(0);
                check(reset > 0 && until(worker, s -> s.confirmed() == reset).clock().paused());
                check(worker.audioOffsetMs() == 0);
                worker.ending(0);
                check(worker.window(original) == original);
                worker.ending(original - 600);
                long unpause;
                synchronized (worker) {
                    check(worker.gain(0) > 0);
                    unpause = worker.pause(false);
                }
                check(unpause > 0 && !until(worker, s -> s.confirmed() == unpause).clock().paused());
                check(worker.appliedGain() == 0 && worker.awaitRelease(5, TimeUnit.SECONDS));
                check(worker.gain(1) == 0);
                System.out.println("OPEN_MPV_LEVEL muted restart, coalesced seek 35%, gain before play, retired gain rejected");
                check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.TRIMMED);
                check(worker.seek(0) == 0 && channel.isOpen() && worker.setAudioOffsetMs(100) == 0);
                System.out.println("OPEN_MPV_CLOCK coalesced remote steps +200ms, captions/filters retained, seek -115ms, reset, retired");
            }
        }
        System.out.println("OPEN_MPV_ENDING actual paced render, trim 600ms, independent visibility 4/4, +37/-115ms retained");
    }

    private static void readWindows() throws Exception {
        var pool = java.util.concurrent.Executors.newSingleThreadExecutor();
        try {
            for (int i = 0; i < 60; i++) {
                var entered = new java.util.concurrent.CountDownLatch(1);
                var window = new MpvReadWindow();
                var running = pool.submit(() -> {
                    try {
                        window.run(() -> {
                            entered.countDown();
                            try {
                                Thread.sleep(5000);
                                throw new AssertionError("Did not retire read");
                            } catch (InterruptedException e) {
                                Thread.currentThread().interrupt();
                                throw new java.io.InterruptedIOException();
                            }
                        });
                        return false;
                    } catch (java.io.InterruptedIOException expected) {
                        check(!Thread.currentThread().isInterrupted());
                        var successor = new MpvReadWindow();
                        return successor.run(() -> { window.abort(); return 100; }) == 100;
                    }
                });
                check(entered.await(5, TimeUnit.SECONDS));
                try { window.run(() -> 0); throw new AssertionError("Overlapping read"); }
                catch (IOException expected) { }
                window.abort();
                check(running.get(5, TimeUnit.SECONDS));
                try { window.run(() -> 0); throw new AssertionError("Reused retired window"); }
                catch (java.io.InterruptedIOException expected) { }
            }
            var obsolete = new MpvReadWindow();
            check(obsolete.run(() -> 7) == 7);
            obsolete.abort();
            check(!Thread.currentThread().isInterrupted());
            Thread.currentThread().interrupt();
            try {
                new MpvReadWindow().run(() -> 0);
                throw new AssertionError("Accepted already interrupted reader");
            } catch (java.io.InterruptedIOException expected) { check(Thread.interrupted()); }
        } finally { pool.shutdownNow(); }
        System.out.println("OPEN_MPV_READ 60 blocked reads, overlap/reuse, successor on same thread and pre-interruption");
    }

    private static MpvPlaybackWorker started(MpvPlaybackSlot slot) throws Exception {
        long begin = System.nanoTime();
        while (System.nanoTime() - begin < 8_000_000_000L) {
            var w = slot.poll();
            if (w != null) return w;
            Thread.sleep(5);
        }
        throw new AssertionError("Slot did not drain");
    }

    private static void retune(FileChannel media, long first, long second) throws Exception {
        var output = new Object();
        var next = new Object();
        var decoder = androidx.media3.mpvplayer.MpvDecoderMode.AUTO;
        var options = androidx.media3.mpvplayer.MpvAndroidOptions.DEFAULT;
        var binds = new java.util.ArrayList<String>();
        try (var slot = new MpvPlaybackSlot(); var longClip = FileChannel.open(Path.of("long.wav"))) {
            MpvPlaybackSlot.Input input = (uri, owner) -> {
                binds.add(uri);
                if (uri.equals("local:long"))
                    return MpvProgressiveInput.borrowLocal(longClip, 0, longClip.size(), owner);
                if (uri.equals(EdlFormatCheck.source(0)))
                    return MpvProgressiveInput.borrowLocal(media, 7, first, owner);
                if (uri.equals(EdlFormatCheck.source(1)))
                    return MpvProgressiveInput.borrowLocal(media, 7 + first + 13, second, owner);
                throw new AssertionError("Opened stale request");
            };
            slot.tune(output, "local:cancelled", input, 0, false, decoder, options);
            slot.retire();
            check(slot.poll() == null && binds.isEmpty());
            slot.tune(output, "local:long", input, 0, false, decoder, options);
            var original = started(slot);
            var initial = until(original, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
            check(initial.clock().paused() && initial.clock().durationMs() == 4000);
            check(slot.retaining(output) && !slot.retaining(next));
            check(slot.poll() == original && original.capture() == slot.capture());
            try {
                slot.tune(output, "local:cancelled", input, -2, false, decoder, options);
                throw new AssertionError("Invalid tune accepted");
            } catch (IllegalArgumentException expected) {
                check(original == slot.poll());
            }
            for (int i = 0; i < 150; ++i)
                slot.tune(next, "local:superseded", input, 0, false, decoder, options);
            check(original.pause(false) == 0 && original.seek(500) == 0 && binds.size() == 1);
            slot.tune(next, EdlFormatCheck.timeline(2), input, 0, false, decoder, options);
            var edl = started(slot);
            check(original.released() && edl != original && !slot.retaining(output));
            check(edl.capture() == original.capture() && slot.poll() == edl && binds.size() == 3);
            check(until(edl, s -> s.phase() == MpvPlaybackWorker.Phase.READY).clock().paused());
            check(slot.retaining(next));
            slot.tune(next, "local:long", input, 1000, false, decoder, options);
            var last = started(slot);
            check(edl.released() && last != edl && slot.capture() == last.capture());
            var ready = until(last, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
            check(ready.clock().durationMs() == 4000 && ready.clock().paused() && binds.size() == 4);
            check(last.replayFromEnd(ready.clock(), 0) == C.TIME_UNSET);
            check(last.seekFromPlayer(-1) == 0 && last.seekFromPlayer(Long.MAX_VALUE) == 0);
            long toDefault;
            synchronized (last) {
                toDefault = last.seekFromPlayer(C.TIME_UNSET);
                check(last.resumePositionMs() == 0);
            }
            check(toDefault > 0 && until(last, s -> s.confirmed() == toDefault).clock().positionMs() <= 10);
            last.ending(3400);
            long forward;
            synchronized (last) {
                forward = last.seekFromPlayer(600);
                check(last.resumePositionMs() == 599);
            }
            check(forward > 0 && until(last, s -> s.confirmed() == forward).clock().positionMs() >= 580);
            long back = last.seekFromPlayer(100);
            check(back > 0 && Math.abs(until(last, s -> s.confirmed() == back).clock().positionMs() - 100) < 20);
            check(last.pause(false) > 0 && last.awaitRelease(4, TimeUnit.SECONDS));
            check(last.snapshot().phase() == MpvPlaybackWorker.Phase.TRIMMED);
            check(last.resumePositionMs() == C.TIME_UNSET);
            long reopen = last.replayFromEnd(ready.clock(), 250);
            check(reopen == 250 && last.seekFromPlayer(reopen) == 0);
            slot.tune(next, "local:long", input, reopen, false, decoder, options);
            var replay = started(slot);
            var clock = until(replay, s -> s.phase() == MpvPlaybackWorker.Phase.READY).clock();
            check(clock.paused() && Math.abs(clock.positionMs() - reopen) < 20 && binds.size() == 5);
            check(last.replayFromEnd(ready.clock(), 0) == C.TIME_UNSET && replay != last);
            System.out.println("OPEN_MPV_REPLAY default seek, end-boundary forward, back, trim, explicit replay at "
                    + clock.positionMs() + " ms, stale worker refused");
            synchronized (replay) {
                // Replace a surface before the worker can consume either remote key.
                check(replay.seekFromPlayer(900) > 0 && replay.seekFromPlayer(1700) > 0);
                check(replay.seekFromPlayer(-1) == 0 && replay.gain(0.5f) > 0);
                long resume = replay.resumePositionMs();
                check(resume == 1700 && replay.snapshot().clock().positionMs() == clock.positionMs());
                slot.tune(output, "local:long", input, resume, false, decoder, options);
                check(replay.resumePositionMs() == C.TIME_UNSET);
            }
            var replacement = started(slot);
            check(replay.released() && slot.poll() == replacement);
            var decoded = until(replacement, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
            check(decoded.clock().paused() && Math.abs(decoded.clock().positionMs() - 1700) < 20);
            check(replacement.resumePositionMs() == decoded.clock().positionMs() && binds.size() == 6);
            System.out.println("OPEN_MPV_SEEK_HANDOFF pending 900 -> 1700, rejected -1, new output decoded "
                    + decoded.clock().positionMs() + " ms; no stale position");
            slot.close();
            check(replacement.awaitRelease(8, TimeUnit.SECONDS) && replacement.resumePositionMs() == C.TIME_UNSET);
            check(replay.pause(false) == 0 && replay.awaitRelease(8, TimeUnit.SECONDS));
            check(!slot.retaining(next) && slot.poll() == null);
            try {
                slot.tune(output, "local:cancelled", input, 0, false, decoder, options);
                throw new AssertionError("Reopened released slot");
            } catch (IllegalStateException expected) { check(slot.poll() == null); }
            check(longClip.isOpen() && media.isOpen());
        }
        System.out.println("OPEN_MPV_RETUNE progressive -> EDL -> same-output progressive, 150 superseded, 6 binds, one PCM capture");
    }

    public static void main(String[] args) throws Exception {
        long first = Long.parseLong(args[1]), second = Long.parseLong(args[2]);
        var active = new AtomicBoolean(true);
        BooleanSupplier owner = active::get;
        if (args.length == 4 && args[3].equals("chapters")) {
            sidecarPlayback(owner);
            selectChapters(owner);
            repeatOne(owner);
            endingAndVisibility(owner);
            try (var channel = FileChannel.open(Path.of(args[0]))) { retune(channel, first, second); }
            return;
        }
        readWindows();
        selectTracks(owner);
        try (var channel = FileChannel.open(Path.of(args[0]))) {
            timelineFailures(channel, first, owner);
            var source = parts(channel, first, second, owner);
            var shortInput = MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
            try (var worker = MpvPlaybackWorker.prepare(new Object(), shortInput, C.TIME_UNSET, true)) {
                check(worker.awaitRelease(8, TimeUnit.SECONDS) && worker.released());
                check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.ENDED);
                java.nio.file.Files.move(Path.of("edl-output.wav"), Path.of("short.wav"));
            }
            try (var longClip = FileChannel.open(Path.of("long.wav"))) {
                var single = MpvProgressiveInput.borrowLocal(longClip, 0, longClip.size(), owner);
                try (var worker = MpvPlaybackWorker.prepare(new Object(), single, C.TIME_UNSET, false)) {
                    var firstClock = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
                    check(firstClock.clock().paused() && firstClock.clock().durationMs() == 4000);
                    try (var duplicate = MpvPlaybackWorker.prepare(new Object(), single, 0, false)) {
                        check(duplicate.awaitRelease(5, TimeUnit.SECONDS));
                        check(duplicate.snapshot().phase() == MpvPlaybackWorker.Phase.FAILED);
                    }
                    check(worker.pause(false) > 0 && worker.awaitRelease(8, TimeUnit.SECONDS));
                    check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.ENDED);
                }
            }
            for (int pitch : new int[] {1, 2}) {
                try (var longClip = FileChannel.open(Path.of("long.wav"))) {
                    var clip = MpvProgressiveInput.borrowLocal(longClip, 0, longClip.size(), owner);
                    try (var worker = MpvPlaybackWorker.prepare(new Object(), clip, C.TIME_UNSET, false)) {
                        var opened = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
                        check(opened.clock().speed() == 1 && opened.clock().pitch() == 1);
                        check(worker.rate(0.01f, 1) == 0 && worker.rate(Float.NaN, 1) == 0);
                        check(worker.rate(1, 0) == 0 && worker.rate(1, Float.POSITIVE_INFINITY) == 0);
                        for (float value : new float[] {0.1f, 0.5f, 0.8f, 1, 1.2f, 1.5f, 2, 3, 5, 1}) {
                            long seq = worker.rate(value, 1);
                            check(seq > 0);
                            var seen = until(worker, s -> s.confirmed() == seq);
                            check(seen.clock().speed() == value && seen.clock().pitch() == 1 && seen.clock().paused());
                        }
                        check(worker.rate(2, pitch) == 11);
                        check(worker.seek(0) == 12);
                        var ready = until(worker, s -> s.confirmed() == 12);
                        check(ready.clock().speed() == 2 && ready.clock().pitch() == pitch);
                        check(worker.pause(false) == 13 && worker.awaitRelease(8, TimeUnit.SECONDS));
                        check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.ENDED && worker.rate(1, 1) == 0);
                        java.nio.file.Files.move(Path.of("edl-output.wav"), Path.of("rate" + pitch + ".wav"));
                    }
                }
            }
            // Never treat a failed demux as EOF, even when there is a native END_FILE.
            var bad = MpvProgressiveInput.borrowLocal(channel, 0, 7, owner);
            try (var worker = MpvPlaybackWorker.prepare(new Object(), bad, C.TIME_UNSET, true)) {
                check(worker.awaitRelease(8, TimeUnit.SECONDS));
                check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.FAILED && worker.pause(false) == 0);
            }
            try (var current = MpvPlaybackWorker.prepare(new Object(), source, 100, false)) {
                var opened = until(current, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
                check(opened.clock().paused() && Math.abs(opened.clock().positionMs() - 100) <= 20);
                active.set(false);
                check(current.snapshot().clock() == null && current.pause(false) == 0);
                active.set(true); // revocation cannot get undone by a later power/network callback
                check(current.awaitRelease(5, TimeUnit.SECONDS) && current.seek(1) == 0);
                check(current.snapshot().phase() == MpvPlaybackWorker.Phase.RETIRED);
            }
            var closed = MpvPlaybackWorker.prepare(new Object(), parts(channel, first, second, owner), 0, false);
            closed.close();
            closed.close();
            check(closed.awaitRelease(5, TimeUnit.SECONDS));
            check(closed.snapshot().phase() == MpvPlaybackWorker.Phase.RETIRED);
            try (var worker = MpvPlaybackWorker.prepare(new Object(), parts(channel, first, second, owner),
                    C.TIME_UNSET, false)) {
                var opened = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY);
                check(opened.clock().paused() && opened.clock().durationMs() == 3000 && opened.confirmed() == 0);
                check(!worker.released());
                check(worker.seek(-1) == 0 && worker.seek(3000) == 0 && worker.seek(Long.MAX_VALUE) == 0);
                check(worker.setSubtitleOffsets(new SubtitleOffsets(Long.MIN_VALUE, 0)) == 0);
                var values = new SubtitleOffsets(-41, 27);
                check(worker.setSubtitleOffsets(values) == 1);
                for (int i = 0; i < 500; ++i) check(worker.seek(1200 + i) == 2 + i);
                long finalSeek = worker.seek(750);
                check(finalSeek == 502);
                var applied = until(worker, s -> s.phase() == MpvPlaybackWorker.Phase.READY &&
                        s.confirmed() == finalSeek && Math.abs(s.clock().positionMs() - 750) <= 10 && values.equals(s.offsets()));
                check(applied.clock().paused() && worker.videoEqualizer(null) == 0);
                var vivid = MpvVideoEqualizer.fromSdrAdjustments(.01f, 1.12f, 1.26f, 1, 0, .14f);
                check(worker.videoEqualizer(vivid) == 503);
                until(worker, s -> s.confirmed() == 503);
                check(vivid.equals(worker.appliedEqualizer()));
                check(worker.videoEqualizer(MpvVideoEqualizer.DEFAULT) == 504);
                until(worker, s -> s.confirmed() == 504);
                check(MpvVideoEqualizer.DEFAULT.equals(worker.appliedEqualizer()));
                var style = new MpvSubtitleOptions.Builder().setSecondaryVerticalOffset(-100).setScale(.5)
                        .setBitmapSubtitleBrightness(2).setCustomStyle(-1, 0, 2, 0x88000000, 1, 6.25f).build();
                check(worker.subtitleOptions(style) == 505);
                until(worker, s -> s.confirmed() == 505);
                check(worker.appliedCaptions() == style);
                check(worker.subtitleOptions(null) == 0);
                check(worker.pause(false) == 506);
                check(worker.awaitRelease(8, TimeUnit.SECONDS));
                check(worker.snapshot().phase() == MpvPlaybackWorker.Phase.ENDED);
                check(worker.pause(true) == 0 && worker.seek(0) == 0 && worker.setSubtitleOffsets(SubtitleOffsets.ZERO) == 0);
                System.out.println("OPEN_WORKER single EOF + duplicate isolation, failed demux, revocation, immediate close, coalesced 501 seeks, EOF: " + applied);
            }
            check(channel.isOpen() && channel.position() == 0);
        }
    }
}
