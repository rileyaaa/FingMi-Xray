package androidx.media3.common.audio;

/** Numeric choices stored by the TV audio dialog, not enum ordinals. */
public final class AudioChannelMode {
    public static final int AUTO = 0, STEREO = 1, MONO = 2, REVERSE = 3;

    private AudioChannelMode() { }

    public static int clamp(int mode) { return mode < AUTO || mode > REVERSE ? AUTO : mode; }
    public static boolean isAuto(int mode) { return mode == AUTO; }
    public static boolean canBalance(int mode) { return clamp(mode) == mode && mode != MONO; }
    public static boolean isAvailable(int count) { return count == 2 || count == 6 || count == 8; }
    public static boolean isAvailable(int mode, int count) { return mode == clamp(mode) && isAvailable(count); }
    public static int resolve(int mode, int count) { return isAvailable(mode, count) ? mode : AUTO; }
}
