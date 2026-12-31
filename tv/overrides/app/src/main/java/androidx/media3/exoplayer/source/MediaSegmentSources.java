package androidx.media3.exoplayer.source;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaSegment;
import java.util.List;
import java.util.Objects;
import java.util.function.Function;

/** Concatenate finite segments without losing request headers, scoped tags or global clipping. */
public final class MediaSegmentSources {
    private MediaSegmentSources() {}
    public static MediaSource createFromMediaItem(MediaItem item, Function<MediaItem,MediaSource> create) {
        Objects.requireNonNull(create);
        List<MediaSegment> segments = MediaSegment.getSegments(item);
        if (segments.isEmpty()) return create.apply(item);
        ConcatenatingMediaSource2.Builder builder = new ConcatenatingMediaSource2.Builder().setMediaItem(item);
        for (MediaSegment segment : segments) {
            MediaItem.RequestMetadata request = MediaSegment.withSegments(item.requestMetadata,List.of())
                    .buildUpon().setMediaUri(segment.uri).build();
            MediaItem child = item.buildUpon().setUri(segment.uri).setRequestMetadata(request)
                    .setClippingConfiguration(new MediaItem.ClippingConfiguration.Builder().build()).build();
            builder.add(create.apply(child),segment.durationMs);
        }
        MediaSource combined = builder.build();
        var clip = item.clippingConfiguration;
        return clip.startPositionUs == 0 && clip.endPositionUs == C.TIME_END_OF_SOURCE && !clip.relativeToDefaultPosition
                ? combined : new ClippingMediaSource.Builder(combined).setClippingConfiguration(clip).build();
    }
}
