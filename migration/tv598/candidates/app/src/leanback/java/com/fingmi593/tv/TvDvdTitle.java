// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.IOException;
import java.util.Arrays;
import java.nio.ByteBuffer;
import java.util.concurrent.atomic.AtomicReference;

/** Dormant DVD-Video title input, not a player, menu renderer or optical engine selector. */
final class TvDvdTitle implements AutoCloseable {
    static final int SECTOR_BYTES = 2048;
    private static final int CONTRACT = 0x05930703;
    private final MpvProgressiveInput input;
    private final long size;
    private final AtomicReference<Thread> worker = new AtomicReference<>();
    private final byte[] staged = new byte[SECTOR_BYTES];
    private long title;
    private long sequence, chapterEpoch;
    private boolean ended;
    private boolean closed;

    TvDvdTitle(MpvProgressiveInput input) throws IOException {
        long size = input.declaredSize();
        // libdvdread's sector API uses a signed int. The native callback receives byte offsets.
        if (!input.declaredSeekable() || size < 257L * SECTOR_BYTES || size % SECTOR_BYTES != 0 ||
                size / SECTOR_BYTES > Integer.MAX_VALUE || !input.claimForNative()) throw unavailable();
        this.input = input;
        this.size = size;
    }

    void open(int titleNumber, int chapter) throws IOException {
        if (!worker.compareAndSet(null, Thread.currentThread())) {
            throw new IllegalStateException("DVD worker already assigned");
        }
        boolean ready = false;
        try {
            requireCurrent();
            if (titleNumber < 1 || chapter < 1) throw unavailable();
            try {
                if (nativeContract() != CONTRACT) throw unavailable();
            } catch (LinkageError mismatch) {
                throw unavailable();
            }
            input.open();
            title = nativeOpen(size, titleNumber, chapter);
            if (title == 0) throw unavailable();
            requireCurrent();
            chapterEpoch = 1;
            ready = true;
        } finally {
            if (!ready) close();
        }
    }

    /** Reposition to a real new part within this title, on the same active source worker. */
    void seekChapter(int chapter) throws IOException {
        requireWorker();
        requireCurrent();
        if (title == 0 || ended || chapter < 1 || chapterEpoch == Long.MAX_VALUE) throw unavailable();
        int moved = nativeSeek(title, chapter);
        try {
            requireCurrent();
            if (moved < 0) throw unavailable();
        } catch (IOException retired) {
            try {
                close();
            } catch (IOException ignored) {
                // A failed movement retires all retained native state.
            }
            throw unavailable();
        }
        if (moved != 1) throw unavailable(); // Impossible target rejected before VM movement.
        chapterEpoch++;
        sequence = 0;
    }

    /** Only a checked, unencrypted MPEG-PS pack from the bound title. Zero is native STOP. */
    int next(byte[] output, int offset) throws IOException {
        return next(output, offset, null);
    }

    // Only the optional chapter reader consumes this timestamped envelope. It is
    // the same source bytes as next(), not a rewritten PES or a new URI/player.
    Pack nextPack() throws IOException {
        byte[] bytes = new byte[SECTOR_BYTES];
        long[] timing = new long[6];
        return next(bytes, 0, timing) == 0 ? null : new Pack(this, chapterEpoch, sequence, bytes, timing);
    }

    private int next(byte[] output, int offset, long[] timing) throws IOException {
        requireWorker();
        requireCurrent();
        if (title == 0 || output == null || offset < 0 || offset > output.length - SECTOR_BYTES) {
            throw unavailable();
        }
        if (ended) return 0;
        try {
            int n = nativeNext(title, staged, timing);
            requireCurrent();
            if (n == 0) ended = true;
            else if (n != SECTOR_BYTES) throw unavailable();
            else {
                sequence++;
                System.arraycopy(staged, 0, output, offset, n);
            }
            return n;
        } catch (IOException failure) {
            try {
                close();
            } catch (IOException ignored) {
                // Keep the sanitized primary input failure. This title is retired in either case.
            }
            throw unavailable();
        } finally {
            Arrays.fill(staged, (byte) 0);
        }
    }

    // Called synchronously by native: only the already-approved App lease sees any URI/auth.
    @SuppressWarnings("unused")
    private int readAt(long offset, byte[] buffer, int count) throws IOException {
        requireWorker();
        requireCurrent();
        if (offset < 0 || count <= 0 || count > MpvProgressiveInput.MAX_READ_BYTES ||
                offset > size - count || buffer.length < count || input.seek(offset) != offset) {
            throw unavailable();
        }
        int copied = 0;
        while (copied < count) {
            int n = input.read(buffer, copied, count - copied);
            if (n <= 0) throw unavailable();
            copied += n;
        }
        requireCurrent();
        return copied;
    }

    void cancel() {
        input.cancel();
    }

    @Override public void close() throws IOException {
        if (worker.get() == null) worker.compareAndSet(null, Thread.currentThread());
        requireWorker();
        if (closed) return;
        closed = true;
        input.cancel();
        try {
            if (title != 0) nativeClose(title);
        } finally {
            title = 0;
            input.close();
        }
    }

    long timedEpoch() throws IOException {
        requireWorker();
        requireCurrent();
        if (title == 0 || chapterEpoch < 1) throw unavailable();
        return chapterEpoch;
    }

    void requireTimedConsumer(long epoch) throws IOException {
        if (timedEpoch() != epoch) throw unavailable();
    }

    boolean timedTitleEnded(long epoch) throws IOException {
        requireTimedConsumer(epoch);
        return ended;
    }

    private void requireWorker() {
        if (worker.get() != Thread.currentThread()) throw new IllegalStateException("Wrong DVD worker");
    }

    private void requireCurrent() throws IOException {
        if (closed || !input.stillOwned()) throw unavailable();
    }

    private static IOException unavailable() {
        return new IOException("DVD title input unavailable");
    }

    static final class Pack {
        private final TvDvdTitle owner;
        private final byte[] bytes;
        final long epoch, sequence, navSequence, navStart, navEnd, titleElapsed, navBlock;
        final int chapter;

        private Pack(TvDvdTitle owner, long epoch, long sequence, byte[] bytes, long[] t) {
            this.owner = owner;
            this.epoch = epoch;
            this.sequence = sequence;
            this.bytes = bytes;
            chapter = Math.toIntExact(t[0]);
            navSequence = t[1];
            navStart = t[2];
            navEnd = t[3];
            titleElapsed = t[4];
            navBlock = t[5];
        }

        TvDvdTitle owner() { return owner; }
        ByteBuffer bytes() { return ByteBuffer.wrap(bytes).asReadOnlyBuffer(); }
    }

    private static native int nativeContract();
    private native long nativeOpen(long size, int titleNumber, int chapter);
    private static native int nativeSeek(long title, int chapter);
    private static native int nativeNext(long title, byte[] output, long[] timing);
    private static native void nativeClose(long title);
}
