package androidx.media3.mpvplayer;

import android.net.Uri;

/**
 * Build a MediaItem for the TV's own timeline syntax, NOT a raw MPV protocol.
 * The playback worker accepts separately bound inputs, never the encoded URI.
 */
public final class MpvEdl {
    private MpvEdl() { }

    public static final class Builder {
        private final MpvEdlParts parts = new MpvEdlParts();

        public Builder addSegment(Uri uri, long durationMs) {
            parts.add(uri.toString(), durationMs);
            return this;
        }

        public Uri build() {
            return Uri.parse(parts.encode());
        }
    }
}
