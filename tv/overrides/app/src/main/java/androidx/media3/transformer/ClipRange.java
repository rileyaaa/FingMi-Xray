package androidx.media3.transformer;

/** Convert a position in the selected clip back to the original item's timeline, in microseconds. */
final class ClipRange {
    final long fromUs;
    final long untilUs;

    ClipRange(long itemStartUs, long itemEndUs, long startMs, long endMs) {
        if (startMs < 0 || endMs <= startMs || itemStartUs < 0 ||
                (itemEndUs != Long.MIN_VALUE && itemEndUs <= itemStartUs))
            throw new IllegalArgumentException("Invalid audio clip");
        fromUs = Math.addExact(itemStartUs, Math.multiplyExact(startMs, 1000L));
        long endUs = Math.addExact(itemStartUs, Math.multiplyExact(endMs, 1000L));
        untilUs = itemEndUs == Long.MIN_VALUE ? endUs : Math.min(itemEndUs, endUs);
        if (untilUs <= fromUs) throw new IllegalArgumentException("Clip past media item");
    }
}
