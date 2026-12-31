package androidx.media3.common.util;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;

import java.util.function.Predicate;
import java.util.function.Function;
import java.util.Objects;

/** Adapter for the TV TrackUtil and its persisted per-type ordinal. */
public final class TrackSelectionMatcher {
    private TrackSelectionMatcher() { }

    public static Format getFormat(TrackSelectionOverride selection) {
        if (selection == null || selection.trackIndices.isEmpty()) return null;
        int index = selection.trackIndices.get(0);
        return index >= 0 && index < selection.mediaTrackGroup.length ? selection.mediaTrackGroup.getFormat(index) : null;
    }

    /** Stable, length-delimited identity. Labels alone never identify same-name audio or subtitle rows. */
    public static String getFormatKey(Format format) {
        Objects.requireNonNull(format);
        StringBuilder key = new StringBuilder();
        for (Object value : new Object[] {format.id, format.label, format.language, format.codecs,
                format.sampleMimeType, format.containerMimeType, format.width, format.height,
                format.frameRate, format.sampleRate, format.channelCount, format.bitrate,
                format.roleFlags, format.selectionFlags}) {
            if (value == null) key.append("-1:");
            else { String text = value.toString(); key.append(text.length()).append(':').append(text); }
        }
        return key.toString();
    }

    public static int getTrackOrdinal(Tracks tracks, TrackSelectionOverride selection) {
        if (getFormat(selection) == null) return C.INDEX_UNSET;
        int offset = 0;
        for (var group : tracks.getGroups()) {
            if (group.getType() != selection.getType()) continue;
            if (group.getMediaTrackGroup().equals(selection.mediaTrackGroup))
                return offset + selection.trackIndices.get(0);
            offset += group.length;
        }
        return C.INDEX_UNSET;
    }

    public static TrackSelectionOverride findExternalSubtitle(Tracks tracks, Uri uri,
            Function<TrackSelectionOverride, Uri> externalUri) {
        if (uri == null) return null;
        for (var group : tracks.getGroups()) {
            if (group.getType() != C.TRACK_TYPE_TEXT) continue;
            for (int index = 0; index < group.length; index++) {
                if (!group.isTrackSupported(index) && !group.isTrackSelected(index)) continue;
                var choice = new TrackSelectionOverride(group.getMediaTrackGroup(), index);
                if (uri.equals(externalUri.apply(choice))) return choice;
            }
        }
        return null;
    }

    public static TrackSelectionOverride find(Tracks tracks, int type, int ordinal, String label,
                                               String language, String mimeType, Predicate<Format> signature) {
        var choice = new TrackChoice<TrackSelectionOverride>(ordinal, label, language, mimeType);
        int position = 0;
        for (var group : tracks.getGroups()) {
            if (group.getType() != type) continue;
            for (int index = 0; index < group.length; index++, position++) {
                // TrackDialog counts every row even when the decoder rejects it.
                if (!group.isTrackSupported(index) && !group.isTrackSelected(index)) continue;
                Format format = group.getTrackFormat(index);
                choice.offer(position, format.label, format.language, format.sampleMimeType,
                        signature.test(format), new TrackSelectionOverride(group.getMediaTrackGroup(), index));
            }
        }
        return choice.result();
    }
}
