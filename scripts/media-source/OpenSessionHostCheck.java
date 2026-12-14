package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.video.MpvVideoEqualizer;

import androidx.media3.common.text.SubtitleOffsets;
import com.fongmi.android.tv.utils.SubtitleOffsetUtil;

import java.io.IOException;
import java.lang.ref.WeakReference;
import java.nio.channels.FileChannel;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

/** Linux lifecycle checks with the real JNI, FFmpeg VM registry and libmpv. Not a display test. */
public final class OpenSessionHostCheck {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }
    private static void denied(Runnable action) {
        try {
            action.run();
            throw new AssertionError("Operation should have failed");
        } catch (IllegalStateException expected) { }
    }
    private static WeakReference<Object> cycle() throws Exception {
        Object output = new Object();
        var retained = new WeakReference<>(output);
        try (var session = MpvOpenSession.open(output)) {
            output = null;
            System.gc();
            check(retained.get() != null);
            var before = session.player();
            check(before.readyEntry(1) == 0 && before.pollOwnedEvent(0) >= 0);
            var failure = new AtomicReference<Throwable>();
            var wrong = new Thread(() -> {
                try {
                    denied(session::close);
                    denied(session::player);
                } catch (Throwable problem) { failure.set(problem); }
            });
            wrong.start();
            wrong.join();
            check(failure.get() == null && session.player() == before);
            try (var second = MpvOpenSession.open(new Object())) {
                check(second.player() != before);
                session.close();
                session.close();
                denied(session::player);
                check(before.pollOwnedEvent(0) < 0);
                check(second.player().pollOwnedEvent(0) >= 0);
            }
        }
        return retained;
    }

    private static void localPlayback(Path file, long first, long second) throws Exception {
        var alive = new AtomicBoolean(true);
        java.util.function.BooleanSupplier owner = alive::get;
        try (var channel = FileChannel.open(file)) {
            channel.position(5);
            for (var bad : new long[][]{{-1, first}, {0, 0}, {0, Long.MAX_VALUE},
                    {Long.MAX_VALUE, 1}, {channel.size() - 4, 5}}) {
                try {
                    MpvProgressiveInput.borrowLocal(channel, bad[0], bad[1], owner);
                    throw new AssertionError("Invalid file range accepted");
                } catch (IOException expected) { }
            }
            try (var other = FileChannel.open(file)) {
                var stale = MpvProgressiveInput.borrowLocal(other, 7, first, owner);
                other.close();
                check(!stale.stillOwned() && !stale.maySubmitToNative());
                try {
                    stale.open();
                    throw new AssertionError("Closed channel reopened");
                } catch (IOException expected) { }
            }
            var cursor = MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
            cursor.open();
            var bytes = new byte[8];
            check(cursor.seek(first - 2) == first - 2);
            check(cursor.read(bytes, 0, bytes.length) == 2 && cursor.read(bytes, 0, bytes.length) == 0);
            check(cursor.seek(0) == 0 && cursor.read(bytes, 0, 4) == 4 && bytes[0] == 'R' && bytes[3] == 'F');
            cursor.cancel();
            try {
                cursor.read(bytes, 0, 4);
                throw new AssertionError("Retired file range read");
            } catch (IOException expected) { }
            cursor.close();
            check(channel.isOpen() && channel.position() == 5);
            var one = MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
            var two = MpvProgressiveInput.borrowLocal(channel, 7 + first + 13, second, owner);
            try (var session = MpvOpenSession.open(new Object())) {
                var bridge = session.player();
                var item = new MpvOwnedBridge.Edl(new MpvProgressiveInput[]{one, two}, new long[]{600, 600}, owner);
                check(bridge.loadEdl(item, 1) >= 0);
                check(bridge.loadEdl(item, 2) < 0);
                boolean loaded = false, output = false, finished = false, ready = false;
                long until = System.nanoTime() + 8_000_000_000L;
                while (!finished && System.nanoTime() < until) {
                    int event = bridge.pollOwnedEvent(50);
                    check(event >= 0);
                    if (bridge.readyEntry(1) > 0) ready = true;
                    check(bridge.readyEntry(2) == 0);
                    if (event == 8) loaded = true;
                    if (event == 18) output = true;
                    if (event == 7) finished = true;
                }
                check(loaded && output && finished && ready && bridge.readyEntry(1) == 0);
            }
            check(channel.isOpen() && channel.position() == 5);
            var retired = MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
            retired.open();
            alive.set(false);
            bytes[0] = 7;
            try {
                retired.read(bytes, 0, bytes.length);
                throw new AssertionError("Read after retirement");
            } catch (IOException expected) { }
            check(bytes[0] == 7 && !retired.maySubmitToNative());
            retired.close();
            try {
                MpvProgressiveInput.borrowLocal(channel, 7, first, owner);
                throw new AssertionError("Stale owner accepted");
            } catch (IOException expected) { }
        }
        var temp = java.nio.file.Files.createTempFile(Path.of("."), "truncated-", ".media");
        try (var cut = FileChannel.open(temp, java.nio.file.StandardOpenOption.READ,
                java.nio.file.StandardOpenOption.WRITE, java.nio.file.StandardOpenOption.DELETE_ON_CLOSE)) {
            check(cut.write(java.nio.ByteBuffer.wrap(new byte[16])) == 16);
            var before = MpvProgressiveInput.borrowLocal(cut, 7, 9, () -> true);
            before.open();
            cut.truncate(7);
            try {
                before.read(new byte[4], 0, 4);
                throw new AssertionError("Truncated asset became clean EOF");
            } catch (IOException expected) {
                check(expected.getCause() == null && "Media input unavailable".equals(expected.getMessage()));
            }
            check(!before.stillOwned() && cut.isOpen());
        }
        System.out.println("APP_LOCAL_EDL shared descriptor, bounded seek, owner revocation, loaded, audio and EOF");
    }

    private static void seekPlayback(Path file, long first, long second) throws Exception {
        var alive = new AtomicBoolean(true);
        java.util.function.BooleanSupplier owner = alive::get;
        try (var channel = FileChannel.open(file);
             var session = MpvOpenSession.open(new Object(), true);
             var unrelated = MpvOpenSession.open(new Object())) {
            var bridge = session.player();
            // PCM's untimed sink buffers up to 65536 samples before output. Keep
            // both sides of the seek long enough that EOF cannot preempt pause.
            var parts = new MpvProgressiveInput[5];
            for (int i = 0; i < parts.length; ++i) {
                parts[i] = i % 2 == 0 ? MpvProgressiveInput.borrowLocal(channel, 7, first, owner)
                        : MpvProgressiveInput.borrowLocal(channel, 7 + first + 13, second, owner);
            }
            var item = new MpvOwnedBridge.Edl(parts, new long[]{600, 600, 600, 600, 600}, owner);
            check(bridge.clock(null) == null && !bridge.pause(null, false) && !bridge.seek(null, 10));
            check(bridge.loadEdl(item, 1) >= 0);
            MpvOwnedBridge.RenderTicket ticket = null;
            var style = new MpvSubtitleOptions.Builder().setPosition(100).setVerticalOffset(-92.5)
                    .setSecondarySubtitlePosition(100).setSecondaryVerticalOffset(87)
                    .setScale(1.75).setBitmapSubtitleBrightness(1.6).setFontFamily("雙軌字型 🎬")
                    .setCustomStyle(0xE0FFFF00, 0x66010203, 1, 0xFF00FFFF, 2.75f, 4f)
                    .setSecondaryAssStyleOverride(true).build();
            var tint = MpvVideoEqualizer.fromSdrAdjustments(-.2f, 1.8f, .5f, .5f, -180, .8f);
            boolean jumped = false, resumed = false, finished = false, seekObserved = false;
            long deadline = System.nanoTime() + 8_000_000_000L;
            while (!finished && System.nanoTime() < deadline) {
                // Match the worker's request and the native EOF reason, not just END_FILE.
                int event = bridge.pollPlaybackEvent(1, 50);
                check(event >= 0);
                if (event == 7) finished = true;
                if (event == 20 && jumped && !resumed) seekObserved = true;
                if (event != 21) continue; // PLAYBACK_RESTART, after decode is ready
                // Replacing filters can queue additional restarts. Once we verified the
                // paused target and resumed, the untimed PCM sink can drain before the
                // queued restart is delivered. Require ownership until the matching EOF,
                // not another paused clock from a track that has already finished.
                if (resumed) {
                    check(bridge.current(ticket));
                    continue;
                }
                if (ticket == null) ticket = bridge.renderTicket(1);
                var clock = bridge.clock(ticket);
                System.out.println("OPEN_MPV_CLOCK " + clock);
                check(clock != null && clock.durationMs() == 3000 && clock.seekable());
                if (!jumped) {
                    check(clock.paused() && clock.positionMs() <= 20);
                    var other = unrelated.player();
                    check(other.clock(ticket) == null && !other.pause(ticket, false) && !other.seek(ticket, 5));
                    check(!other.rate(ticket, 2, 1) && !bridge.rate(ticket, 0, 1));
                    check(!bridge.rate(ticket, 1, Float.NaN) && !bridge.rate(ticket, 6, 1));
                    check(!bridge.seek(ticket, -1) && !bridge.seek(ticket, Long.MAX_VALUE)
                            && !bridge.seek(ticket, 3000) && !bridge.seek(ticket, 3001));
                    check(!unrelated.loop(ticket, true));
                    check(session.loop(ticket, true) && session.loop(ticket, false));
                    check(session.gain(ticket) == 1 && unrelated.gain(ticket) == -1);
                    check(!unrelated.setGain(ticket, 0));
                    for (float gain : new float[]{0, 1, 0.337f}) {
                        check(session.setGain(ticket, gain) && Math.abs(session.gain(ticket) - gain) < 0.000001);
                    }
                    for (float invalid : new float[]{-0.01f, 1.01f, Float.NaN, Float.POSITIVE_INFINITY})
                        check(!session.setGain(ticket, invalid) && Math.abs(session.gain(ticket) - 0.337f) < 0.000001);
                    check(session.audioOffsetMs(ticket) == 0);
                    check(unrelated.audioOffsetMs(ticket) == Long.MIN_VALUE && !unrelated.setAudioOffsetMs(ticket, 100));
                    for (long delay : new long[]{-10000, 10000, 37, 0, -115}) {
                        check(session.setAudioOffsetMs(ticket, delay) && session.audioOffsetMs(ticket) == delay);
                    }
                    for (long invalid : new long[]{Long.MIN_VALUE, -10001, 10001, Long.MAX_VALUE})
                        check(!session.setAudioOffsetMs(ticket, invalid) && session.audioOffsetMs(ticket) == -115);
                    check(!unrelated.videoEqualizer(ticket, tint));
                    check(unrelated.videoEqualizer(ticket) == null);
                    check(session.videoEqualizer(ticket, tint));
                    int[] reset = {1, 48000, 0, 0, 0, 0, 0, 0};
                    int[] filter = {1, 48000, 0, -350, 0, 0, 25, 1, 440, 125};
                    check(!unrelated.playbackFilter(ticket, false, filter));
                    check(!session.playbackFilter(ticket, false, new int[]{0}));
                    check(!session.playbackFilter(ticket, true, new int[]{90}));
                    check(session.playbackFilter(ticket, false, filter));
                    check(session.playbackFilter(ticket, false, reset));
                    check(session.playbackFilter(ticket, true, new int[]{60}));
                    check(session.playbackFilter(ticket, true, new int[]{120}));
                    check(session.playbackFilter(ticket, true, new int[]{0}));
                    System.out.println("OPEN_MPV_FILTERS actual audio/60/120/clear property readback, invalid and stale rejected");
                    check(!unrelated.subtitleOptions(ticket, style) && unrelated.subtitleOptions(ticket) == null);
                    check(session.subtitleOptions(ticket, style));
                    var visibility = new MpvOwnedBridge.SubtitlePresentation(0, 0, false, true);
                    check(bridge.setSubtitlePresentation(ticket.request, ticket.entry, visibility));
                    check(SubtitleOffsets.ZERO.equals(session.getSubtitleOffsets(ticket)));
                    check(unrelated.getSubtitleOffsets(ticket) == null);
                    var individual = new SubtitleOffsets(37, -115);
                    check(!unrelated.setSubtitleOffsets(ticket, individual));
                    check(session.setSubtitleOffsets(ticket, individual));
                    var linked = SubtitleOffsetUtil.shift(session.getSubtitleOffsets(ticket), 43, true, true);
                    check(new SubtitleOffsets(80, -72).equals(linked));
                    check(session.setSubtitleOffsets(ticket, linked));
                    check(!session.setSubtitleOffsets(ticket, new SubtitleOffsets(300001, 0)));
                    check(!session.setSubtitleOffsets(ticket, new SubtitleOffsets(0, -300001)));
                    check(SubtitleOffsetUtil.shift(linked, Long.MAX_VALUE, true, false) == null);
                    check(bridge.pause(ticket, true));
                    check(bridge.seek(ticket, 750));
                    jumped = true;
                } else {
                    // Replacing AF/VF can post its own restart. Only the observed SEEK plus
                    // the decoded target within the original deadline can complete this check.
                    check(clock.paused());
                    if (!seekObserved || Math.abs(clock.positionMs() - 750) > 10) continue;
                    check(clock.paused() && Math.abs(clock.positionMs() - 750) <= 10);
                    check(new MpvOwnedBridge.SubtitlePresentation(80, -72, false, true)
                            .equals(bridge.subtitlePresentation(ticket.request, ticket.entry)));
                    check(Math.abs(session.gain(ticket) - 0.337f) < 0.000001 && session.setGain(ticket, 1));
                    System.out.println("OPEN_MPV_GAIN real MPV 0/100/33.7 percent, foreign owner, clamps, persisted through seek");
                    check(session.audioOffsetMs(ticket) == -115);
                    check(session.setAudioOffsetMs(ticket, 0) && session.audioOffsetMs(ticket) == 0);
                    System.out.println("OPEN_MPV_AUDIO_OFFSET real MPV ±10s, +37/-115ms, 4 bounds, foreign lease, seek, reset");
                    String[] captions = session.subtitleOptions(ticket);
                    System.out.println("OPEN_MPV_CAPTIONS after seek " + java.util.Arrays.toString(captions));
                    check(captions.length == 16 && Double.parseDouble(captions[0]) == 192.5 &&
                            Double.parseDouble(captions[1]) == 13 && Double.parseDouble(captions[2]) == 1.75 &&
                            Double.parseDouble(captions[3]) == 1.6 && "force".equals(captions[4]) &&
                            "force".equals(captions[5]) && "#E0FFFF00".equals(captions[6]) &&
                            "#66010203".equals(captions[7]) && "#FF00FFFF".equals(captions[8]) &&
                            Double.parseDouble(captions[9]) == 2.75 && Double.parseDouble(captions[10]) == 0 &&
                            "background-box".equals(captions[11]) && "雙軌字型 🎬".equals(captions[12]) &&
                            captions[13].isEmpty() && Math.abs(Double.parseDouble(captions[14]) - 33.12) < .001 &&
                            Integer.parseInt(captions[15]) == 29);
                    check(session.subtitleOptions(ticket, new MpvSubtitleOptions.Builder().build()));
                    check(Double.parseDouble(session.subtitleOptions(ticket)[3]) == 1);
                    var values = session.videoEqualizer(ticket);
                    check(values != null && Math.abs(values[0] + 20) < 0.00001 &&
                            Math.abs(values[1] - 80) < 0.00001 && values[2] == -50 &&
                            Math.abs(values[3] + 100d / 3d) < 0.00001 && values[4] == -100 &&
                            Math.abs(values[5] - .8) < 0.00001);
                    check(session.videoEqualizer(ticket, MpvVideoEqualizer.DEFAULT));
                    check(java.util.Arrays.equals(session.videoEqualizer(ticket), new double[6]));
                    System.out.println("OPEN_MPV_EQ libmpv readback over seek " + java.util.Arrays.toString(values) + " reset 6/6");
                    check(session.setSubtitleOffsets(ticket, SubtitleOffsets.ZERO));
                    System.out.println("OPEN_SUBTITLE real dual timing and visibility retained across EDL seek");
                    check(bridge.pause(ticket, false));
                    resumed = true;
                }
            }
            check(finished && resumed && ticket != null);
            check(session.getSubtitleOffsets(ticket) == null && !session.setSubtitleOffsets(ticket, SubtitleOffsets.ZERO));
            check(bridge.clock(ticket) == null && !bridge.seek(ticket, 0) && !bridge.pause(ticket, true));
            check(!bridge.rate(ticket, 2, 1));
            check(session.subtitleOptions(ticket) == null && !session.subtitleOptions(ticket, style));
            check(session.videoEqualizer(ticket) == null && !session.videoEqualizer(ticket, tint));
        }
        System.out.println("OPEN_MPV_SEEK paused 0 -> 750ms, resume through EOF, refused wrong owner and expired ticket");
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 4 && "seek".equals(args[3])) {
            seekPlayback(Path.of(args[0]), Long.parseLong(args[1]), Long.parseLong(args[2]));
            return;
        }
        for (int i = 0; i < 6; ++i) {
            var ref = cycle();
            for (int attempt = 0; attempt < 20 && ref.get() != null; ++attempt) {
                System.gc();
                Thread.sleep(10);
            }
            check(ref.get() == null);
        }
        localPlayback(Path.of(args[0]), Long.parseLong(args[1]), Long.parseLong(args[2]));
        System.out.println("OPEN_MPV_LIFETIME 12 real handles, 6/6 pairs, worker/close/global refs (Linux only)");
    }
}
