package androidx.media3.exoplayer.text;

import androidx.media3.common.MediaItem;
import androidx.media3.common.TrackSelectionOverride;
import java.util.function.Consumer;

/** Capabilities of the owned source-backed adapters, without modifying the stock Player interface. */
public interface SideloadedSubtitlePlayer {
    enum Support { UNAVAILABLE, MEDIA_ITEM_CONFIGURATION, DYNAMIC_ADDITION }
    Support getSubtitleAdditionSupport(boolean select);
    boolean addSubtitleTrack(MediaItem.SubtitleConfiguration subtitle, boolean select, Consumer<TrackSelectionOverride> completed);
}
