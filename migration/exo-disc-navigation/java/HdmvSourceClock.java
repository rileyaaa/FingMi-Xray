// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

/** Reverse the owned TS adjuster's offset, without using playlist position as PTS. */
public final class HdmvSourceClock {
  private HdmvSourceClock() {}
  public static long rendererUsToPts90k(long rendererUs, long timestampOffsetUs) {
    long rawUs = Math.subtractExact(rendererUs, timestampOffsetUs);
    // ptsToUs truncates at most one microsecond. Nearest 90 kHz tick
    // recovers that quantization; floor would be one tick early for many PTS.
    // floorDiv/floorMod also cover timestamps unwrapped to negative values.
    long q = Math.floorDiv(rawUs, 100L);
    long r = Math.floorMod(rawUs, 100L);
    return (q * 9L + (r * 9L + 50L) / 100L) & ((1L << 33) - 1);
  }
}
