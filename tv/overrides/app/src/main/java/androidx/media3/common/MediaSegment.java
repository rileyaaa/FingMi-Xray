package androidx.media3.common;

import android.net.Uri;
import android.os.Bundle;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/** Explicit finite segment metadata, independent of URL delimiter parsing. */
public final class MediaSegment {
    private static final String KEY = "fingmi598.media.segments";
    public final Uri uri;
    public final long durationMs;

    public MediaSegment(Uri uri, long durationMs) {
        this.uri = Objects.requireNonNull(uri);
        if (uri.toString().isEmpty() || durationMs <= 0) throw new IllegalArgumentException("Invalid segment");
        this.durationMs = durationMs;
    }

    public long endPositionMs(long startPositionMs) {
        if (startPositionMs < 0) throw new IllegalArgumentException("Invalid segment position");
        try { return Math.addExact(startPositionMs, durationMs); }
        catch (ArithmeticException overflow) { throw new IllegalArgumentException("Segment duration overflow", overflow); }
    }

    public static MediaItem.RequestMetadata withSegments(MediaItem.RequestMetadata metadata, List<MediaSegment> segments) {
        Objects.requireNonNull(metadata);
        Objects.requireNonNull(segments);
        Bundle extras = metadata.extras == null ? new Bundle() : new Bundle(metadata.extras);
        if (segments.isEmpty()) extras.remove(KEY);
        else {
            if (segments.size() > 4096) throw new IllegalArgumentException("Too many segments");
            ArrayList<Bundle> list = new ArrayList<>(segments.size());
            long total = 0;
            for (MediaSegment segment : segments) {
                total = segment.endPositionMs(total);
                Bundle row = new Bundle();
                row.putString("uri", segment.uri.toString());
                row.putLong("durationMs", segment.durationMs);
                list.add(row);
            }
            extras.putParcelableArrayList(KEY, list);
        }
        return metadata.buildUpon().setExtras(extras).build();
    }

    public static boolean hasSegments(MediaItem item) { return !getSegments(item).isEmpty(); }

    public static List<MediaSegment> getSegments(MediaItem item) {
        if (item == null || item.requestMetadata.extras == null) return List.of();
        Bundle extras = item.requestMetadata.extras;
        if (!extras.containsKey(KEY)) return List.of();
        ArrayList<Bundle> rows = extras.getParcelableArrayList(KEY);
        if (rows == null || rows.isEmpty() || rows.size() > 4096) throw new IllegalArgumentException("Invalid segments");
        List<MediaSegment> result = new ArrayList<>(rows.size());
        long total = 0;
        for (Bundle row : rows) {
            if (row == null || row.getString("uri") == null) throw new IllegalArgumentException("Missing segment");
            MediaSegment segment = new MediaSegment(Uri.parse(row.getString("uri")), row.getLong("durationMs"));
            total = segment.endPositionMs(total);
            result.add(segment);
        }
        return List.copyOf(result);
    }
}
