package androidx.media3.exoplayer.libass;

import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.common.util.Consumer;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.exoplayer.text.SubtitleTrackInfo;
import androidx.media3.exoplayer.text.SubtitleTranscriptSession;
import androidx.media3.exoplayer.text.TextOutput;
import androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector;

import java.util.Objects;
import java.util.function.Predicate;

/** Public TextRenderer output remains available to translation and OCR even when
 * a native caption layer or temporary preview replaces the on-screen view. */
public final class LibassSubtitleController implements Player.Listener, AutoCloseable {
    private final ExoPlayer player;
    private final LibassPlaybackSession session;
    private final SecondaryTextTrackSelector selector;
    private final SecondaryTextOutput output;
    private final Predicate<Format> filter;
    private final CueOwners<TrackSelectionOverride, CueGroup> live = new CueOwners<>(CueGroup.EMPTY_TIME_ZERO);
    private TextOutput view;
    private MediaItem item;
    private TrackSelectionOverride manual;
    private boolean auto, closed;

    public LibassSubtitleController(ExoPlayer player, LibassPlaybackSession session,
            SecondaryTextTrackSelector.Factory selectorFactory, SecondaryTextOutput secondary,
            Predicate<Format> candidate) {
        this.player = player;
        this.session = session;
        selector = selectorFactory.forPlayer(player);
        output = secondary;
        filter = candidate;
        item = player.getCurrentMediaItem();
        player.addListener(this);
        session.bind(this);
        onTracksChanged(player.getCurrentTracks());
        output.bind(this::second);
    }

    MediaItem media() { return item; }
    long position() { return player.getCurrentPosition(); }

    private void request() {
        if (!closed) selector.request(item, manual, auto ? filter : null);
    }

    public void setSecondaryTextTrackAutoSelectionEnabled(boolean enabled) {
        if (auto == enabled) return;
        auto = enabled;
        request();
    }

    public void setSecondaryTextTrackSelectionOverride(TrackSelectionOverride choice) {
        if (Objects.equals(manual, choice)) return;
        manual = choice;
        request();
    }

    public void setSecondaryTextTrackSelection(boolean automatic, TrackSelectionOverride choice) {
        auto = automatic; manual = choice; request();
    }

    public androidx.media3.common.text.SubtitleSelection.PrimaryResult applyPrimaryTextTrackSelectionOverride(TrackSelectionOverride choice) {
        if (closed) return new androidx.media3.common.text.SubtitleSelection.PrimaryResult(false,null);
        return androidx.media3.common.text.SubtitleSelection.applyPrimary(player, getSubtitleSelectionState(), choice,
                value -> setSecondaryTextTrackSelection(false,value));
    }

    public long getCurrentSubtitleEndTimeUs(TrackSelectionOverride choice, SubtitleTranscriptSession text, String cue) {
        SubtitleContent content = getSubtitleContent(choice,text);
        int index = content.getCurrentTextIndex(player.getCurrentPosition() * 1000,cue);
        return index < 0 ? androidx.media3.common.C.TIME_UNSET : content.entries.get(index).endTimeUs;
    }

    public SubtitleSelectionState getSubtitleSelectionState() {
        return closed ? SubtitleSelectionState.EMPTY : selector.active(item);
    }

    @Override public void onMediaItemTransition(MediaItem next, int reason) {
        if (closed) return;
        if (next != item) {
            live.clear();
            output.clear();
            manual = null;
            item = next;
            request();
        }
        onTracksChanged(player.getCurrentTracks());
    }

    @Override public void onPositionDiscontinuity(Player.PositionInfo oldPosition,
            Player.PositionInfo newPosition, int reason) {
        if (closed) return;
        session.refresh();
        live.change(null, null);
        output.clear();
        onTracksChanged(player.getCurrentTracks());
    }

    @Override public void onTracksChanged(Tracks tracks) {
        if (closed) return;
        var active = getSubtitleSelectionState();
        live.change(active.primarySelection, active.activeSecondarySelection);
        if (view != null) view.onCues(live.second());
        session.refresh();
    }

    @Override public void onCues(CueGroup cues) {
        if (!closed) live.update(false, cues);
    }

    private void second(CueGroup cues) {
        if (closed) return;
        live.update(true, cues);
        if (view != null) view.onCues(live.second());
    }

    public void bindSecondaryOutput(TextOutput target) {
        if (view != null && view != target) view.onCues(CueGroup.EMPTY_TIME_ZERO);
        view = closed ? null : target;
        if (view != null) view.onCues(live.second());
    }

    public SubtitleTrackInfo getSubtitleTrackInfo(TrackSelectionOverride selection, SubtitleTranscriptSession text) {
        return closed ? null : text.getSubtitleTrackInfo(selection);
    }

    public SubtitleTrackInfo.LiveOutput getSubtitleLiveOutput(TrackSelectionOverride selection,
                                                                SubtitleTranscriptSession text) {
        var info = getSubtitleTrackInfo(selection, text);
        return info == null ? SubtitleTrackInfo.LiveOutput.NONE : info.liveOutput;
    }

    public SubtitleContent getSubtitleContent(TrackSelectionOverride selection, SubtitleTranscriptSession text) {
        return closed ? SubtitleContent.UNSUPPORTED : text.getSubtitleContent(selection);
    }

    public Runnable observeSubtitleText(TrackSelectionOverride choice, SubtitleTranscriptSession text,
                                         Consumer<String> listener) {
        if (closed) throw new IllegalStateException("Closed");
        return live.subscribe(choice, cues -> {
            var result = new StringBuilder();
            if (getSubtitleLiveOutput(choice, text) == SubtitleTrackInfo.LiveOutput.TEXT)
                for (var cue : cues.cues) if (cue.text != null && cue.text.length() != 0) {
                    if (result.length() > 0) result.append('\n');
                    result.append(cue.text);
                }
            listener.accept(result.toString());
        });
    }

    public Runnable observeBitmapSubtitleOutput(TrackSelectionOverride choice, Consumer<CueGroup> listener) {
        if (closed) throw new IllegalStateException("Closed");
        return live.subscribe(choice, listener::accept);
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        player.removeListener(this);
        session.bind(null);
        output.bind(null);
        bindSecondaryOutput(null);
        live.clear();
        item = null;
        manual = null;
    }
}
