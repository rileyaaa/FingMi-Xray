// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import androidx.media3.common.DataReader;

import java.io.IOException;
import java.util.Arrays;

/** A bounded, sequential extractor input for one admitted clear-title seek epoch. */
final class BlurayM2tsDataReader implements DataReader {
    static final int TS = 188;
    static final int PREFIX = 4;
    static final int M2TS = TS + PREFIX;
    private static final int BATCH = M2TS * 32;
    private final long epoch, mark, end;
    private final EpochCheck current;
    private final PacketSource source;
    private final byte[] nativeBytes = new byte[BATCH], tsBytes = new byte[BATCH / M2TS * TS];
    private int position, limit;
    private long next = -1;
    private boolean failed, exhausted;

    interface EpochCheck { void check(long expected) throws IOException; }

    interface PacketSource {
        TvBlurayTitle.Range read(long epoch, byte[] out, int offset, int length) throws IOException;
    }

    BlurayM2tsDataReader(long epoch, long mark, long end, EpochCheck current, PacketSource source) {
        if (epoch <= 0 || mark < 0 || end <= mark || mark % M2TS != 0 || end % M2TS != 0) {
            throw new IllegalArgumentException("Invalid Blu-ray transport extent");
        }
        this.epoch = epoch;
        this.mark = mark;
        this.end = end;
        this.current = current;
        this.source = source;
    }

    @Override public int read(byte[] out, int offset, int length) throws IOException {
        if (length < 0 || offset < 0 || offset > out.length - length) throw new IndexOutOfBoundsException();
        if (failed) throw unavailable();
        try {
            current.check(epoch); // Required even when the next bytes are already buffered, or at EOF.
            if (length == 0) return 0;
            if (position == limit && !exhausted) refill();
            current.check(epoch);
            if (exhausted) return -1;
            int n = Math.min(length, limit - position);
            System.arraycopy(tsBytes, position, out, offset, n);
            position += n;
            return n;
        } catch (IOException denied) {
            failed = true;
            Arrays.fill(tsBytes, (byte) 0);
            throw unavailable();
        }
    }

    private void refill() throws IOException {
        try {
            var range = source.read(epoch, nativeBytes, 0, nativeBytes.length);
            int n = range.bytes();
            long first = range.firstByte(), after = range.afterByte();
            current.check(epoch);
            if (range.epoch() != epoch || n < 0 || n > nativeBytes.length || n % M2TS != 0 ||
                    first < 0 || first > end || first % M2TS != 0 || n > end - first ||
                    after != first + n || (next == -1 ? first > mark : first != next) ||
                    (n == 0 && first != end)) throw unavailable();
            int at = 0;
            for (int packet = 0; packet < n; packet += M2TS) {
                int p = packet + PREFIX;
                if (nativeBytes[p] != 0x47 || (nativeBytes[p + 1] & 0x80) != 0 ||
                        (nativeBytes[p + 3] & 0xc0) != 0 || (nativeBytes[p + 3] & 0x30) == 0) {
                    throw unavailable();
                }
                // Keep PAT, PMT, PCR, null PID and elementary bytes intact. Strip only the M2TS ATS prefix.
                System.arraycopy(nativeBytes, p, tsBytes, at, TS);
                at += TS;
            }
            position = 0;
            limit = at;
            next = after;
            exhausted = n == 0;
        } finally {
            Arrays.fill(nativeBytes, (byte) 0);
        }
    }

    private static IOException unavailable() { return new IOException("Clear Blu-ray transport unavailable"); }
}
