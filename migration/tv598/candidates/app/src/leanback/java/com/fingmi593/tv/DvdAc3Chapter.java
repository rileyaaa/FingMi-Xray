// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.IOException;
import java.nio.Buffer;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Bounded, dormant AC-3 access-unit handoff for a clear DVD title. Not a decoder or player. */
final class DvdAc3Chapter {
    static final int SAMPLES = 1536;
    static final int RATE = 48_000;
    static final long TICKS_PER_FRAME = 2880;
    private static final int[] BITRATES = {
        32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640
    };
    private static final int MAX_BYTES = 2560;
    private static final long PTS_MASK = (1L << 33) - 1;
    private final TvDvdTitle owner;
    private final int substream;
    private final long epoch;
    private final byte[] pending = new byte[MAX_BYTES];
    private int used, expected;
    private long nextPts = -1, start = -1, seenSequence, navSequence, navStart, navEnd, lastBlock;
    private long lastElapsed = -1, skippedPrefix, preroll;
    private boolean retired, emitted;

    DvdAc3Chapter(TvDvdTitle owner, int substream) throws IOException {
        if (owner == null || substream < 0x80 || substream > 0x87) throw new IllegalArgumentException("AC-3 substream");
        this.owner = owner;
        this.substream = substream;
        this.epoch = owner.timedEpoch();
    }

    long start90k() { return start; }
    long previousUnitBytesIgnored() { return skippedPrefix; }
    long prerollUnitsIgnored() { return preroll; }

    /** Frames and 90 kHz timestamps are original. CRC bytes are untouched, not validated by this assembler. */
    static final class Frame {
        final long pts90k;
        private final byte[] compressed;
        private Frame(long pts90k, byte[] compressed) {
            this.pts90k = pts90k;
            this.compressed = compressed;
        }
        ByteBuffer bytes() { return ByteBuffer.wrap(compressed).asReadOnlyBuffer(); }
    }

    List<Frame> accept(TvDvdTitle.Pack p) throws IOException {
        if (retired) throw rejected();
        try {
            navigation(p);
            var completed = new ArrayList<Frame>();
            ByteBuffer b = p.bytes();
            int i = 14 + (u8(b, 13) & 7);
            while (i < b.limit()) {
                if (b.limit() - i < 6 || u8(b, i) != 0 || u8(b, i + 1) != 0 || u8(b, i + 2) != 1) throw rejected();
                int length = u16(b, i + 4), limit = i + 6 + length;
                if (length == 0 || limit > b.limit()) throw rejected();
                if (u8(b, i + 3) == 0xbd) {
                    if (length < 4 || (u8(b, i + 6) & 0xf0) != 0x80) throw rejected();
                    int payload = i + 9 + u8(b, i + 8);
                    if (payload >= limit) throw rejected();
                    if (u8(b, payload) == substream) audio(b, i, payload, limit, completed);
                }
                i = limit;
            }
            owner.requireTimedConsumer(epoch); // Publication considers the latest Java owner, too.
            return Collections.unmodifiableList(completed);
        } catch (IOException broken) {
            retire();
            throw rejected();
        }
    }

    void finish() throws IOException {
        // EOF must have been observed natively. Never drain a partially assembled frame.
        try {
            if (retired || !owner.timedTitleEnded(epoch) || used != 0 || !emitted) throw rejected();
        } finally {
            retire();
        }
    }

    private void navigation(TvDvdTitle.Pack p) throws IOException {
        owner.requireTimedConsumer(epoch);
        if (p == null || p.owner() != owner || p.epoch != epoch || p.sequence != seenSequence + 1 ||
                p.chapter < 1 || p.navSequence < 1 || p.navStart < 0 || p.navEnd <= p.navStart ||
                p.titleElapsed < lastElapsed ||
                (navSequence != 0 && p.navSequence != navSequence &&
                 (p.navSequence != navSequence + 1 || p.navStart != navEnd || p.navBlock <= lastBlock)) ||
                (p.navSequence == navSequence && (navStart != p.navStart || navEnd != p.navEnd || lastBlock != p.navBlock))) {
            throw rejected();
        }
        if (start < 0) start = p.navStart;
        seenSequence = p.sequence;
        navSequence = p.navSequence;
        navStart = p.navStart;
        navEnd = p.navEnd;
        lastBlock = p.navBlock;
        lastElapsed = p.titleElapsed;
    }

    private void audio(ByteBuffer b, int pes, int sub, int limit, List<Frame> out) throws IOException {
        if (limit - sub < 4) throw rejected();
        int frames = u8(b, sub + 1), first = u16(b, sub + 2) - 1;
        int base = sub + 4, count = limit - base;
        int headerFlags = u8(b, pes + 7);
        // No MPEG PES rewrites and no silent denial of CRC. This narrow slice does
        // not independently check the optional MPEG previous-packet PES CRC.
        if ((headerFlags & 0x02) != 0 || first < 0 || first > count) throw rejected();
        if (frames == 0) {
            if ((headerFlags & 0xc0) != 0 || first != count || nextPts < 0 || used == 0) throw rejected();
            append(b, base, limit, out);
            return;
        }
        if (first >= count || (headerFlags & 0xc0) != 0x80 || u8(b, pes + 8) < 5) throw rejected();
        long pts = pts(b, pes + 9);
        if (nextPts < 0) {
            // No available prior seek state exists: discard just the orphaned bytes
            // before the first pointer, not a frame or a PTS chosen by scanning.
            if (Math.abs(pts - start) > 90_000) throw rejected();
            skippedPrefix += first;
            nextPts = pts;
        } else {
            if (first != 0 && used == 0) throw rejected();
            append(b, base, base + first, out);
            if (used != 0 || pts != nextPts) throw rejected();
        }
        int i = base + first;
        for (int n = 0; n < frames; n++) {
            // This DVD profile requires the 6-byte frame header in its first PES.
            if (limit - i < 6 || u16(b, i) != 0x0b77 || used != 0) throw rejected();
            int sizes = u8(b, i + 4), code = sizes & 63;
            if ((sizes >> 6) != 0 || code >= 2 * BITRATES.length || (u8(b, i + 5) >> 3) > 8) throw rejected();
            expected = BITRATES[code >> 1] * 4; // 48 kHz, 1536 samples, bits/s × time ÷ 8.
            int stop = Math.min(i + expected, limit);
            append(b, i, stop, out);
            i = stop;
        }
        if (i != limit) throw rejected();
    }

    private void append(ByteBuffer b, int begin, int end, List<Frame> frames) throws IOException {
        int n = end - begin;
        if (n < 0 || n > expected - used) throw rejected();
        if (n == 0) return;
        var cursor = b.duplicate();
        ((Buffer) cursor).position(begin);
        cursor.get(pending, used, n);
        used += n;
        if (used != expected) return;
        if (nextPts >= start) {
            frames.add(new Frame(nextPts, java.util.Arrays.copyOf(pending, used)));
            emitted = true;
        } else {
            preroll++;
        }
        nextPts = (nextPts + TICKS_PER_FRAME) & PTS_MASK;
        used = 0;
        expected = 0;
    }

    private void retire() {
        retired = true;
        java.util.Arrays.fill(pending, (byte) 0);
        used = 0;
        expected = 0;
    }

    private static long pts(ByteBuffer b, int i) throws IOException {
        int a = u8(b, i), c = u8(b, i + 2), e = u8(b, i + 4);
        if ((a & 0xf1) != 0x21 || (c & 1) == 0 || (e & 1) == 0) throw rejected();
        return ((long) (a & 14) << 29) | ((long) u8(b, i + 1) << 22) |
                ((long) (c & 254) << 14) | ((long) u8(b, i + 3) << 7) | (e >>> 1);
    }
    private static int u8(ByteBuffer b, int i) { return b.get(i) & 255; }
    private static int u16(ByteBuffer b, int i) { return u8(b, i) * 256 + u8(b, i + 1); }
    private static IOException rejected() { return new IOException("Unsupported DVD AC-3 chapter boundary"); }
}
