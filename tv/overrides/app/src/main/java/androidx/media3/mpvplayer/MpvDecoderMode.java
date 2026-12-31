package androidx.media3.mpvplayer;

import androidx.media3.common.DecoderMode;
import java.util.Objects;

/** MPV has a single software backend (FFmpeg); the fourth TV choice belongs to Exo. */
public enum MpvDecoderMode {
    AUTO(DecoderMode.AUTO, 0),
    HARDWARE(DecoderMode.HARDWARE, 1),
    FFMPEG(DecoderMode.FFMPEG, 2);

    private final DecoderMode common;
    private final int code;

    MpvDecoderMode(DecoderMode mode, int code) { this.common = mode; this.code = code; }

    public static java.util.List<DecoderMode> getSupportedModes(int type) {
        return type==androidx.media3.common.C.TRACK_TYPE_VIDEO
                ?java.util.List.of(DecoderMode.AUTO,DecoderMode.HARDWARE,DecoderMode.FFMPEG):java.util.List.of(DecoderMode.AUTO);
    }

    public static MpvDecoderMode fromCommonDecoderMode(DecoderMode mode) {
        Objects.requireNonNull(mode);
        for (var value : values()) if (value.common == mode) return value;
        throw new IllegalArgumentException("Not an MPV decoder choice: " + mode);
    }

    public DecoderMode toCommonDecoderMode() { return common; }
    public int nativeCode() { return code; }
}
