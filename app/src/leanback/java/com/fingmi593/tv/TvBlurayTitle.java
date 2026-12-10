// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

/** One dormant, clear HDMV playlist worker. Not a decoder, global file opener, menu or BD-J runtime. */
final class TvBlurayTitle implements AutoCloseable {
    static final int PACKET = 192;
    static final int CHUNK = PACKET * 128;
    private static final int SECTOR = 2048;
    private static final int CONTRACT = 0x05931401;
    private final MpvProgressiveInput input;
    private final long size;
    private final byte[] staged = new byte[CHUNK];
    private final long[] positions = new long[2];
    private final AtomicReference<Thread> worker = new AtomicReference<>();
    private long handle, epoch, markByte, transportEpoch;
    private Info info;
    private boolean ended, closed, readStarted;

    TvBlurayTitle(MpvProgressiveInput input) throws IOException {
        long bytes = input.declaredSize();
        // The actual libbluray read-block API passes signed logical sector indices.
        if (!input.declaredSeekable() || bytes < 257L * SECTOR || bytes % SECTOR != 0 ||
                bytes / SECTOR > Integer.MAX_VALUE || !input.claimForNative()) throw denied();
        this.input = input;
        size = bytes;
    }

    record Track(int pid, int codingType, boolean video, String language) {}
    record Chapter(long time90k, long markByte) {}
    record Info(int playlist, long duration90k, long bytes, List<Track> tracks, List<Chapter> chapters) {}
    record Seek(long epoch, long mark90k, long markByte) {}
    record Range(long epoch, long firstByte, long afterByte, int bytes) {}

    Info open() throws IOException {
        if (!worker.compareAndSet(null, Thread.currentThread())) throw new IllegalStateException("Blu-ray worker already assigned");
        boolean ok = false;
        try {
            current();
            try {
                if (nativeContract() != CONTRACT) throw denied();
            } catch (LinkageError wrongRuntime) {
                throw denied();
            }
            input.open();
            handle = nativeOpen(size);
            if (handle == 0) throw denied();
            info = parseInfo(nativeInfo(handle));
            markByte = info.chapters().get(0).markByte();
            current();
            epoch = 1;
            ok = true;
            return info;
        } finally {
            if (!ok) close();
        }
    }

    long epoch() throws IOException {
        checkOpen();
        return epoch;
    }

    /** Native chapter marks are not guarantees about the first physical packet after read. */
    Seek seekChapter(int index) throws IOException {
        checkOpen();
        if (index < 0 || index >= info.chapters().size() || epoch == Long.MAX_VALUE) throw denied();
        Chapter chapter = info.chapters().get(index);
        try {
            long mark = nativeSeek(handle, index);
            current();
            if (mark != chapter.markByte()) throw denied();
            ended = false;
            readStarted = false;
            markByte = mark;
            return new Seek(++epoch, chapter.time90k(), mark);
        } catch (IOException problem) {
            failAfterClose();
            throw denied();
        }
    }

    /**
     * Copies only admitted M2TS packet ranges; epoch is the specific media-position generation.
     * The first read after seek can precede the NAV mark to include stream tables and PCR.
     */
    Range read(long wantedEpoch, byte[] out, int offset, int requested) throws IOException {
        checkOpen();
        if (transportEpoch == epoch) throw denied();
        return readPackets(wantedEpoch, out, offset, requested);
    }

    // A future extractor must take a fresh sequential reader after each native seek.
    // Unknown-length DefaultExtractorInput avoids mixing physical M2TS positions and TS byte seeks.
    BlurayM2tsDataReader transport() throws IOException {
        checkOpen();
        if (readStarted || transportEpoch == epoch) throw denied();
        transportEpoch = epoch;
        return new BlurayM2tsDataReader(epoch, markByte, info.bytes(), this::requireEpoch, this::readPackets);
    }

    private void requireEpoch(long wanted) throws IOException {
        checkOpen();
        if (wanted != epoch) throw denied();
    }

    private Range readPackets(long wantedEpoch, byte[] out, int offset, int requested) throws IOException {
        checkOpen();
        if (wantedEpoch != epoch || out == null || offset < 0 || requested < PACKET ||
                requested > staged.length || requested % PACKET != 0 || offset > out.length - requested) throw denied();
        readStarted = true;
        if (ended) return new Range(epoch, info.bytes(), info.bytes(), 0);
        try {
            int n = nativeRead(handle, staged, requested, positions);
            current();
            long first = positions[0], next = positions[1];
            if (n < 0 || n > requested || n % PACKET != 0 || first < 0 || next > info.bytes() ||
                    first > next || next - first != n || (n == 0 && next != info.bytes())) throw denied();
            if (n > 0) System.arraycopy(staged, 0, out, offset, n);
            else ended = true;
            return new Range(epoch, first, next, n);
        } catch (IOException problem) {
            failAfterClose();
            throw denied();
        } finally {
            Arrays.fill(staged, 0, requested, (byte) 0);
        }
    }

    // Synchronous JNI callback: URLs, scoped headers and auth stay in the original App lease.
    @SuppressWarnings("unused")
    private int readSectors(long offset, byte[] out, int count) throws IOException {
        requireWorker();
        current();
        if (offset < 0 || offset % SECTOR != 0 || count < SECTOR || count % SECTOR != 0 ||
                count > MpvProgressiveInput.MAX_READ_BYTES || count > out.length ||
                offset > size - count || input.seek(offset) != offset) throw denied();
        int span = 0;
        while (span < count) {
            int n = input.read(out, span, count - span);
            if (n <= 0) throw denied();
            span += n;
        }
        current();
        return span;
    }

    void cancel() { input.cancel(); }

    @Override public void close() throws IOException {
        if (worker.get() == null) worker.compareAndSet(null, Thread.currentThread());
        requireWorker();
        if (closed) return;
        closed = true;
        input.cancel();
        try {
            if (handle != 0) nativeClose(handle);
        } finally {
            handle = 0;
            input.close();
        }
    }

    private void failAfterClose() {
        try { close(); } catch (IOException ignored) { /* Preserve sanitized media-input failure. */ }
    }

    private void checkOpen() throws IOException {
        requireWorker();
        current();
        if (handle == 0 || info == null) throw denied();
    }

    private void requireWorker() {
        if (worker.get() != Thread.currentThread()) throw new IllegalStateException("Wrong Blu-ray worker");
    }

    private void current() throws IOException {
        if (closed || !input.stillOwned()) throw denied();
    }

    private static Info parseInfo(long[] a) throws IOException {
        if (a == null || a.length < 5 || a[0] < 0 || a[0] > 99999 || a[1] <= 0 || a[2] <= 0 ||
                a[2] % PACKET != 0 || a[3] < 1 || a[3] > 9 || a[4] < 1 || a[4] > 128 ||
                a.length != 5 + a[3] * 4 + a[4] * 2) throw denied();
        int i = 5;
        var tracks = new ArrayList<Track>();
        for (int t = 0; t < a[3]; ++t) {
            long pid = a[i++], type = a[i++], video = a[i++], lang = a[i++];
            if (pid < 0x20 || pid >= 0x1fff || type < 0 || type > 255 || (video != 0 && video != 1) ||
                    lang < 0 || lang > 0xff_ffff) throw denied();
            for (var known : tracks) if (known.pid() == pid) throw denied();
            var language = new StringBuilder(3);
            for (int shift = 16; shift >= 0; shift -= 8) {
                char c = (char) ((lang >> shift) & 255);
                if (c >= 'a' && c <= 'z') language.append(c);
                else if (lang != 0) throw denied();
            }
            tracks.add(new Track((int) pid, (int) type, video == 1, language.toString()));
        }
        var chapters = new ArrayList<Chapter>();
        long lastTime = -1, lastByte = -1;
        for (int c = 0; c < a[4]; ++c) {
            long time = a[i++], bytes = a[i++];
            if (time <= lastTime || time >= a[1] || bytes <= lastByte || bytes >= a[2] || bytes % PACKET != 0) throw denied();
            chapters.add(new Chapter(time, bytes));
            lastTime = time;
            lastByte = bytes;
        }
        return new Info((int) a[0], a[1], a[2], Collections.unmodifiableList(tracks), Collections.unmodifiableList(chapters));
    }

    private static IOException denied() { return new IOException("Clear Blu-ray title input unavailable"); }
    private static native int nativeContract();
    private native long nativeOpen(long size);
    private static native long[] nativeInfo(long handle);
    private static native long nativeSeek(long handle, int chapter);
    private static native int nativeRead(long handle, byte[] out, int count, long[] positions);
    private static native void nativeClose(long handle);
}
