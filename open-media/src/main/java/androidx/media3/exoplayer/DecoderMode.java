package androidx.media3.exoplayer;

/** Names shared with saved TV preferences. No numeric mapping or process-wide state. */
public enum DecoderMode {
    AUTO, HARDWARE, SOFTWARE, FFMPEG;

    public static DecoderMode fromCommonDecoderMode(androidx.media3.common.DecoderMode mode) {
        return valueOf(mode.name());
    }

    public androidx.media3.common.DecoderMode toCommonDecoderMode() {
        return androidx.media3.common.DecoderMode.valueOf(name());
    }
}
