package androidx.media3.common.util;

import androidx.media3.common.Format;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;

import java.util.function.Predicate;

/** Adapter for the TV TrackUtil and its persisted per-type ordinal. */
public final class TrackSelectionMatcher {
    private TrackSelectionMatcher() { }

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
