package androidx.media3.exoplayer.text;

import android.net.Uri;

/** A live-output classification is independent of whether whole-file translation is possible. */
public final class SubtitleTrackInfo {
    public enum LiveOutput { NONE, TEXT, BITMAP }

    public final Uri externalUri;
    public final int matroskaTrackNumber;
    public final String embeddedMimeType;
    public final LiveOutput liveOutput;

    public SubtitleTrackInfo(Uri uri, int trackNumber, String mime, LiveOutput live) {
        if (mime != null && (uri != null || trackNumber <= 0 || mime.isBlank()))
            throw new IllegalArgumentException("Invalid embedded subtitle identity");
        if (mime == null && trackNumber != -1)
            throw new IllegalArgumentException("Missing embedded subtitle type");
        externalUri = uri;
        matroskaTrackNumber = trackNumber;
        embeddedMimeType = mime;
        liveOutput = java.util.Objects.requireNonNull(live);
    }
}
