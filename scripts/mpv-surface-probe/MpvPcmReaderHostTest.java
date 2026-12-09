package com.fongmi.android.tv.probe;

import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

/** True host JNI wired to the same MPV lease, with no fake device audio service. */
public final class MpvPcmReaderHostTest {
    private static native boolean nStart(String fixture);
    private static native void nTick();
    private static native long nOpen();
    private static native boolean nAction(int state);
    private static native boolean nPaused();
    private static native void nDestroy(boolean shutDown);

    private static void require(boolean ok, String purpose) {
        if (!ok) throw new AssertionError(purpose);
    }

    private static void until(String purpose, BooleanSupplier completed) {
        final long end = System.nanoTime() + 4_000_000_000L;
        while (System.nanoTime() < end) {
            nTick();
            if (completed.getAsBoolean()) return;
        }
        throw new AssertionError(purpose);
    }

    private static MpvPcmReader open() {
        final long[] id = {0};
        until("real native playback did not grant a scoped reader", () -> (id[0] = nOpen()) != 0);
        return MpvPcmReader.open(id[0]);
    }

    private static MpvPcmReader.Packet next(MpvPcmReader reader, long generation, int track, long seek) {
        final MpvPcmReader.Packet[] packet = {null};
        until("no PCM report for media " + generation + ", track " + track + ", seek " + seek, () -> {
            final MpvPcmReader.Packet got = reader.poll();
            if (got == null) return false;
            require(got.media == generation && got.audioTrack == track && got.completedSeek == seek, "wrong owner");
            require(got.playlistEntry > 0 && got.startUs >= 0 && got.endUs > got.startUs && reader.isCurrent(got),
                    "invalid native sample clock");
            packet[0] = got;
            return true;
        });
        return packet[0];
    }

    private static byte[] copy(MpvPcmReader.Packet packet) {
        ByteBuffer view = packet.samples();
        require(view.isReadOnly() && packet.format == MpvPcmReader.PCM_S16 &&
                packet.channels == 1 && packet.sampleRate == 48000 && view.remaining() == packet.frames * 2,
                "format or immutable sample memory");
        byte[] bytes = new byte[view.remaining()];
        view.get(bytes);
        return bytes;
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        require(nStart(args[1]) && nOpen() == 0, "reader before a confirmed file");
        final MpvPcmReader before = open();
        final MpvPcmReader.Packet first = next(before, 17, 1, 0);
        final byte[] expected = copy(first);
        boolean nonzero = false;
        for (byte sample : expected) if (sample != 0) nonzero = true;
        require(nonzero, "actual decoded PCM is missing");
        require(nAction(1) && nOpen() == 0 && !before.isCurrent(first) && before.poll() == null,
                "pause request must retire outstanding audio immediately");
        until("native pause did not take effect", MpvPcmReaderHostTest::nPaused);
        require(nOpen() == 0 && nAction(2), "stale pause/resume window");
        final MpvPcmReader resumed = open();
        before.close();
        final MpvPcmReader.Packet warm = next(resumed, 17, 1, 0);
        require(resumed.isCurrent(warm) && !resumed.isCurrent(first), "old close or packet affected the resumed lease");

        final long seek = (1L << 48) + 1;
        require(nAction(3) && nOpen() == 0 && resumed.poll() == null && !resumed.isCurrent(warm), "old seek PCM");
        final MpvPcmReader afterSeek = open();
        final MpvPcmReader.Packet sought = next(afterSeek, 17, 1, seek);
        require(sought.startUs >= 1540000, "pre-seek buffer leaked");
        resumed.close();

        require(nAction(4) && nOpen() == 0 && !afterSeek.isCurrent(sought), "old audio selection");
        final MpvPcmReader changed = open();
        final MpvPcmReader.Packet switched = next(changed, 17, 2, seek);
        afterSeek.close();
        require(nAction(5) && nOpen() == 0 && changed.poll() == null && !changed.isCurrent(switched), "old media");
        final MpvPcmReader current = open();
        final MpvPcmReader.Packet replacement = next(current, 18, 1, 0);
        require(replacement.playlistEntry != first.playlistEntry && changed.poll() == null, "reused native track ID");
        changed.close();
        require(nAction(6) && nOpen() == 0 && !current.isCurrent(replacement),
                "a rejected command must retire the old lease and wait for fresh state");
        final MpvPcmReader afterRejection = open();
        final MpvPcmReader.Packet unchanged = next(afterRejection, 18, 1, 0);
        require(unchanged.playlistEntry == replacement.playlistEntry, "rejected command changed media");
        current.close();

        // Let a real JNI reader race core destruction; its bytes and lease
        // must never dereference MPContext, even on the negative teardown path.
        final CountDownLatch polling = new CountDownLatch(1);
        final AtomicInteger attempts = new AtomicInteger();
        final AtomicBoolean stopped = new AtomicBoolean();
        Thread worker = new Thread(() -> {
            polling.countDown();
            while (!stopped.get()) { afterRejection.poll(); attempts.incrementAndGet(); Thread.yield(); }
        }, "pcm-host-lease-race");
        worker.setDaemon(true);
        worker.start();
        polling.await();
        final long enoughPolls = System.nanoTime() + 1_000_000_000L;
        while (attempts.get() < 30 && System.nanoTime() < enoughPolls) Thread.yield();
        try {
            require(attempts.get() >= 30, "test reader did not run concurrently");
            nDestroy(false);
            require(!afterRejection.isCurrent(unchanged) && afterRejection.poll() == null,
                    "detached core enabled a late read");
        } finally {
            stopped.set(true);
            worker.join(3000);
            afterRejection.close();
            afterRejection.close();
        }
        require(!worker.isAlive(), "reader did not finish");
        require(Arrays.equals(expected, copy(first)), "Java memory changed when old recorder was freed");

        require(nStart(args[1]), "new process-local core could not start");
        final MpvPcmReader finalReader = open();
        final MpvPcmReader.Packet finalPacket = next(finalReader, 17, 1, 0);
        nDestroy(true);
        require(!finalReader.isCurrent(finalPacket) && finalReader.poll() == null, "explicit shutdown yielded more data");
        finalReader.close();
        System.out.println("PASS: real JNI copies, gate after resume/seek/track/media, late close, retained bytes and concurrent core detach");
    }
}
