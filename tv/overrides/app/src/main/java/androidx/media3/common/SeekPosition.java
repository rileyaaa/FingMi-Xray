package androidx.media3.common;

/** Finite, overflow-safe seek arithmetic for the TV compatibility boundary. */
public final class SeekPosition {
    public enum Mode { ABSOLUTE, RELATIVE, ABSOLUTE_PERCENT, RELATIVE_PERCENT }
    private SeekPosition() {}

    public static long offsetMs(long currentMs, long durationMs, long deltaMs) {
        if (currentMs < 0) return C.TIME_UNSET;
        long result;
        try { result = Math.addExact(currentMs, deltaMs); }
        catch (ArithmeticException overflow) { result = deltaMs > 0 ? Long.MAX_VALUE : Long.MIN_VALUE; }
        return clamp(result, durationMs);
    }

    public static long resolveMs(long currentMs, long durationMs, Mode mode, double value) {
        if (mode == null || !Double.isFinite(value)) return C.TIME_UNSET;
        double target;
        switch (mode) {
            case ABSOLUTE -> target = value;
            case RELATIVE -> {
                if (currentMs < 0) return C.TIME_UNSET;
                target = currentMs + value;
            }
            case ABSOLUTE_PERCENT -> {
                if (durationMs <= 0) return C.TIME_UNSET;
                target = durationMs * (value / 100.0);
            }
            case RELATIVE_PERCENT -> {
                if (currentMs < 0 || durationMs <= 0) return C.TIME_UNSET;
                target = currentMs + durationMs * (value / 100.0);
            }
            default -> throw new AssertionError(mode);
        }
        // A finite request can overflow arithmetic; saturate rather than wrap.
        return clamp(Math.round(target), durationMs);
    }

    private static long clamp(long positionMs, long durationMs) {
        long nonnegative = Math.max(0, positionMs);
        return durationMs > 0 ? Math.min(nonnegative, durationMs) : nonnegative;
    }
}
