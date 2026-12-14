package com.fingmi593.tv;

import androidx.media3.common.C;
import androidx.media3.common.audio.*;
import com.fongmi.android.tv.probe.MpvTrackSnapshot;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Predicate;

/** Completely offline, deliberately clocked second pass over the dual-track MKV. */
public final class NativeCaptureCheck {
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

    private static void tone(AudioPcmSource.Stream stream, Object owner, Object period, int hz, long minStartUs,
                             int minimumFrames) {
        var queue = stream.queue();
        check(queue.token == owner && stream.periodUid() == period && !queue.hasOverflowed());
        int count = 0, positive = 0, prior = 0, packets = 0;
        long last = -1, first = -1;
        for (var chunk = queue.peek(); chunk != null; chunk = queue.peek()) {
            if (first == -1) first = chunk.startUs();
            check(chunk.startUs() >= minStartUs && chunk.startUs() > last && chunk.endUs() > chunk.startUs());
            var samples = ByteBuffer.wrap(chunk.pcm()).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
            check(Math.abs(samples.remaining() * 1000000L / 48000 - (chunk.endUs() - chunk.startUs())) <= 1);
            while (samples.hasRemaining()) {
                int value = samples.get();
                if (prior <= 0 && value > 0) positive++;
                prior = value;
                count++;
            }
            last = chunk.startUs();
            packets++;
            queue.remove();
        }
        double actual = positive * 48000.0 / count;
        System.out.println("OPEN_TAP " + packets + " packets, " + count + " frames: " + actual + " Hz; " + first + " to " + last + " us");
        check(count >= minimumFrames && Math.abs(actual - hz) <= 15);
    }

    public static void main(String[] args) throws Exception {
        var period = new Object();
        var initial = new Object();
        var other = new Object();
        try (var channel = FileChannel.open(Path.of("dual.mkv"));
             var worker = MpvPlaybackWorker.prepare(new Object(),
                     MpvProgressiveInput.borrowLocal(channel, 0, channel.size(), () -> true), C.TIME_UNSET, false)) {
            worker.bindPeriod(period);
            var tap = worker.capture();
            var speech = new BufferedPlaybackPcmCapture(tap);
            check(speech.capture(initial));
            until(worker, x -> x.phase() == MpvPlaybackWorker.Phase.READY);
            check(speech.stream() == null && worker.pause(false) > 0);
            until(worker, x -> x.clock() != null && x.clock().positionMs() >= 650 && speech.stream() != null);
            var first = speech.stream();
            long pause = worker.pause(true);
            var tracks = until(worker, x -> x.confirmed() == pause && x.clock().paused()).tracks();
            check(pause > 0 && first != null && speech.stream() == null);
            tone(first, initial, period, 440, 0, 10000);
            long select = worker.select(tracks, 2, 1, 2);
            check(select > pause);
            until(worker, x -> x.confirmed() == select && x.tracks().tracks.stream()
                    .anyMatch(t -> t.type == MpvTrackSnapshot.AUDIO && t.id == 2 && (t.flags & 1) != 0));
            long seek = worker.seek(1200);
            check(seek > select && speech.capture(other));
            until(worker, x -> x.confirmed() == seek && x.phase() == MpvPlaybackWorker.Phase.READY);
            check(speech.stream() == null && worker.pause(false) > seek);
            check(worker.awaitRelease(7, TimeUnit.SECONDS) && worker.snapshot().phase() == MpvPlaybackWorker.Phase.ENDED);
            var last = speech.stream();
            check(last != null && last.generation() != first.generation() && first.queue().peek() == null);
            var done = new AtomicInteger();
            speech.drain(done::incrementAndGet);
            speech.drain(done::incrementAndGet);
            check(done.get() == 1 && tap.ticket() == null);
            tone(last, other, period, 880, 1199000, 83000);
            check(speech.capture(null) && speech.stream() == null);
        }
    }
}
