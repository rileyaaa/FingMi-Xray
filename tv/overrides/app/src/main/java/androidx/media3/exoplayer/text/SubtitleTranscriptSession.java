package androidx.media3.exoplayer.text;

import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaItem.SubtitleConfiguration;
import androidx.media3.common.Player;
import androidx.media3.common.Timeline;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.mpvplayer.MpvSubtitleContentLoader;

import java.util.Objects;

/** Per-player sidecar requests and partial parser histories. Player callbacks own the current item. */
public final class SubtitleTranscriptSession implements Player.Listener, AutoCloseable {
    private final TranscriptSources<MediaItem, SubtitleTranscript> bindings = new TranscriptSources<>();
    private final TranscriptLoads<SubtitleConfiguration> files = new TranscriptLoads<>();
    private Player player;
    private MediaItem playing;
    private SubtitleTranscript selected;
    private long version;
    private MpvSubtitleContentLoader loader;
    private boolean enabled;
    private boolean closed;

    public synchronized void setLoader(MpvSubtitleContentLoader loader) {
        if (closed) throw new IllegalStateException("Session closed");
        files.changeOwner(null);
        this.loader = Objects.requireNonNull(loader);
        current();
    }

    public synchronized void setPlayer(Player player) {
        if (closed || this.player != null) throw new IllegalStateException("Session already bound");
        this.player = Objects.requireNonNull(player);
        player.addListener(this);
        onMediaItemTransition(player.getCurrentMediaItem(), 0);
    }

    public synchronized MediaSource bindToSource(MediaSource source, SubtitleTranscript transcript) {
        if (!closed) {
            bindings.add(source, transcript.media, source.getMediaItem(), transcript);
            current();
        }
        return source;
    }

    public synchronized void setPreloadMediaItem(MediaItem candidate) {
        if (!closed) {
            bindings.preload(candidate);
            current();
        }
    }

    @Override public synchronized void onMediaItemTransition(MediaItem item, int reason) {
        if (closed) return;
        playing = item;
        current();
    }

    @Override public synchronized void onTimelineChanged(Timeline timeline, int reason) {
        if (!closed && player != null) onMediaItemTransition(player.getCurrentMediaItem(), 0);
    }

    public synchronized void setContentEnabled(boolean enabled) {
        if (closed) return;
        this.enabled = enabled;
        current();
    }

    private SubtitleTranscript current() {
        var next = bindings.current(playing);
        long revision = next == null ? 0 : next.revision();
        if (next != selected || version != revision) files.changeOwner(null);
        selected = next;
        version = revision;
        files.changeOwner(enabled ? selected : null);
        return selected;
    }

    public synchronized SubtitleConfiguration getExternalSubtitle(Format format) {
        var transcript = current();
        return transcript == null ? null : transcript.getExternalSubtitle(format);
    }

    public synchronized android.net.Uri getExternalSubtitleUri(TrackSelectionOverride value) {
        Format format = one(value);
        var subtitle = format == null ? null : getExternalSubtitle(format);
        return subtitle == null ? null : subtitle.uri;
    }

    private static Format one(TrackSelectionOverride value) {
        return value == null || value.trackIndices.size() != 1 ? null :
                value.mediaTrackGroup.getFormat(value.trackIndices.get(0));
    }

    public synchronized SubtitleTrackInfo getSubtitleTrackInfo(TrackSelectionOverride value) {
        Format format = one(value);
        var transcript = current();
        return transcript == null || format == null ? null : transcript.information(format);
    }

    public synchronized SubtitleContent getSubtitleContent(TrackSelectionOverride value) {
        return getSubtitleContent(one(value));
    }

    public synchronized SubtitleContent getSubtitleContent(Format format) {
        var transcript = current();
        if (transcript == null || format == null || !enabled) return SubtitleContent.UNSUPPORTED;
        var sidecar = transcript.getExternalSubtitle(format);
        if (sidecar == null) return transcript.embedded(format);
        var reader = loader;
        var mime = SubtitleTranscript.originalMime(format, sidecar);
        if (reader == null || mime == null) return SubtitleContent.UNSUPPORTED;
        // Media3 1.11.1 changes sampleMimeType to x-media3-cues after parsing.
        // A whole-file reload needs the original VTT/SRT/ASS format.
        var original = format.buildUpon().setSampleMimeType(mime).build();
        return files.content(transcript, sidecar, () -> reader.load(transcript.media, sidecar.uri, original));
    }

    public synchronized boolean canRetryContent(Format format) {
        var sidecar = getExternalSubtitle(format);
        return sidecar != null && files.retryable(selected, sidecar);
    }

    public synchronized void retryContent(Format format) {
        if (!canRetryContent(format)) return;
        files.retry(selected, selected.getExternalSubtitle(format));
        getSubtitleContent(format);
    }

    @Override public synchronized void close() {
        if (closed) return;
        closed = true;
        if (player != null) player.removeListener(this);
        files.close();
        bindings.clear();
        selected = null;
        loader = null;
        player = null;
        playing = null;
    }
}
