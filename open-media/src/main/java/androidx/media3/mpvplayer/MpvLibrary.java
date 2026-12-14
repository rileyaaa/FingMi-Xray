package androidx.media3.mpvplayer;

/**
 * Public-source MPV is built and linked into the TV package, not supplied by
 * an external runtime APK. JNI_OnLoad checks the mpv API and FFmpeg VM binding.
 */
public final class MpvLibrary {
    private static volatile boolean loaded;
    private static Throwable failure;

    private MpvLibrary() {}

    public static boolean isAvailable() {
        if (loaded) return true;
        synchronized (MpvLibrary.class) {
            if (!loaded && failure == null) {
                try {
                    System.loadLibrary("fingmi593-open-session");
                    loaded = true;
                } catch (LinkageError | SecurityException unavailable) {
                    failure = unavailable;
                }
            }
            return loaded;
        }
    }

    public static void requireBundled() {
        if (!isAvailable()) throw new IllegalStateException("Unable to load the packaged TV MPV player", failure);
    }
}
