package androidx.media3.exoplayer.trackselection;

import android.content.Context;

import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;

import com.google.common.base.Function;

import java.util.Objects;
import java.util.concurrent.CopyOnWriteArrayList;

/** Do not apply a queued episode's saved audio choice to the current playback. */
public final class PreloadAudioTrackSelection {
    private final AudioPreloadSlot<MediaItem, Tracks, TrackSelectionOverride> slot =
            new AudioPreloadSlot<>(PreloadAudioTrackSelection::same);
    private final CopyOnWriteArrayList<DecodeTrackSelector> selectors = new CopyOnWriteArrayList<>();

    private static boolean same(MediaItem a, MediaItem b) {
        var left = a.localConfiguration;
        var right = b.localConfiguration;
        // Address and mediaId are not ownership. The App creates a distinct
        // marker for every preload; rebuilding a MediaItem preserves its tag.
        return left != null && right != null && left.tag != null && left.tag == right.tag
                && a.mediaId.equals(b.mediaId) && left.uri.equals(right.uri)
                && Objects.equals(left.mimeType, right.mimeType)
                && Objects.equals(a.requestMetadata.mediaUri, b.requestMetadata.mediaUri);
    }

    public DecodeTrackSelector createTrackSelector(Context context) {
        DecodeTrackSelector selector = new DecodeTrackSelector(context, this);
        selectors.add(selector);
        return selector;
    }

    void unregister(DecodeTrackSelector selector) { selectors.remove(selector); }

    private void refresh() {
        for (DecodeTrackSelector selector : selectors) selector.refreshDecoderSelection();
    }

    public void set(MediaItem owner, Function<Tracks, TrackSelectionOverride> selection) {
        slot.set(owner, selection == null ? null : selection::apply);
        refresh();
    }

    public void update(MediaItem owner, Function<Tracks, TrackSelectionOverride> selection) {
        if (slot.update(owner, selection == null ? null : selection::apply)) refresh();
    }

    public void clear() { slot.clear(); }

    public void onTrackParametersRestored(Player player) {
        if (slot.clearIfCurrent(player.getCurrentMediaItem())) refresh();
    }

    TrackSelectionOverride resolve(MediaItem owner, Tracks tracks) { return slot.resolve(owner, tracks); }
}
