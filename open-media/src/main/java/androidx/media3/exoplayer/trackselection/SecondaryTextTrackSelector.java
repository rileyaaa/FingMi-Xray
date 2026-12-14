package androidx.media3.exoplayer.trackselection;

import android.content.Context;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Timeline;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.ExoPlaybackException;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.RendererConfiguration;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.TrackGroupArray;
import androidx.media3.exoplayer.upstream.BandwidthMeter;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.function.Predicate;

/** Wrap Media3's normal adaptive selection rather than computing a replacement ABR decision. */
public final class SecondaryTextTrackSelector extends TrackSelector {
    public static final class Factory implements TrackSelector.Factory {
        private final TrackSelector.Factory inner;

        public Factory(TrackSelector.Factory inner) { this.inner = Objects.requireNonNull(inner); }

        @Override public SecondaryTextTrackSelector createTrackSelector(Context context) {
            return new SecondaryTextTrackSelector(this, inner.createTrackSelector(context));
        }

        public SecondaryTextTrackSelector forPlayer(ExoPlayer player) {
            if (!(player.getTrackSelector() instanceof SecondaryTextTrackSelector selector) || selector.owner != this)
                throw new IllegalArgumentException("Unrelated player");
            return selector;
        }
    }

    private record Request(MediaItem item, TrackSelectionOverride override, Predicate<Format> automatic) {}
    private record Activated(Object original, MediaItem item, SubtitleSelectionState captions) {}

    private final Factory owner;
    private final TrackSelector delegate;
    private volatile Request request = new Request(null, null, null);
    private volatile Activated current;
    private boolean closed;

    private SecondaryTextTrackSelector(Factory owner, TrackSelector delegate) {
        this.owner = owner;
        this.delegate = delegate;
    }

    public void request(MediaItem item, TrackSelectionOverride secondary, Predicate<Format> automatic) {
        if (closed) return;
        if (secondary != null && (secondary.getType() != C.TRACK_TYPE_TEXT || secondary.trackIndices.size() != 1))
            throw new IllegalArgumentException("Expecting one secondary subtitle");
        request = new Request(item, secondary, automatic);
        invalidate(getParameters());
    }

    public SubtitleSelectionState active(MediaItem item) {
        Activated result = current;
        return result != null && same(result.item(), item) ? result.captions() : SubtitleSelectionState.EMPTY;
    }

    private static boolean same(MediaItem a, MediaItem b) {
        if (a == null || b == null) return false;
        if (a == b) return true;
        if (a.localConfiguration == null || b.localConfiguration == null) return false;
        return a.localConfiguration.tag == b.localConfiguration.tag && a.equals(b);
    }

    @Override public void init(InvalidationListener listener, BandwidthMeter meter) {
        super.init(listener, meter);
        delegate.init(listener, meter);
    }

    @Override public void release() {
        if (closed) return;
        closed = true;
        current = null;
        request = new Request(null, null, null);
        try { delegate.release(); } finally { super.release(); }
    }

    @Override public RendererCapabilities.Listener getRendererCapabilitiesListener() {
        return delegate.getRendererCapabilitiesListener();
    }

    @Override public TrackSelectionParameters getParameters() { return delegate.getParameters(); }
    @Override public boolean isSetParametersSupported() { return delegate.isSetParametersSupported(); }
    @Override public void setParameters(TrackSelectionParameters value) { delegate.setParameters(value); }
    @Override public void onParametersActivated(TrackSelectionParameters value) { delegate.onParametersActivated(value); }
    @Override public void setAudioAttributes(androidx.media3.common.AudioAttributes value) {
        delegate.setAudioAttributes(value);
    }

    @Override public void onSelectionActivated(Object info) {
        if (closed) return;
        Activated state = info instanceof Activated ref ? ref : null;
        delegate.onSelectionActivated(state == null ? info : state.original());
        current = state;
    }

    private static MediaItem source(Timeline timeline, MediaSource.MediaPeriodId id) {
        int period = timeline.getIndexOfPeriod(id.periodUid);
        if (period == C.INDEX_UNSET || id.isAd()) return null;
        int window = timeline.getPeriod(period, new Timeline.Period()).windowIndex;
        return timeline.getWindow(window, new Timeline.Window()).mediaItem;
    }

    private static int lane(RendererCapabilities[] slots, int type, int skip) {
        for (int i = 0; i < slots.length; i++)
            if (slots[i].getTrackType() == type && i != skip) return i;
        return C.INDEX_UNSET;
    }

    private static boolean supports(RendererCapabilities renderer, TrackSelectionOverride value)
            throws ExoPlaybackException {
        if (value == null || value.trackIndices.size() != 1 || renderer.getTrackType() != value.getType()) return false;
        Format f = value.mediaTrackGroup.getFormat(value.trackIndices.get(0));
        return RendererCapabilities.getFormatSupport(renderer.supportsFormat(f)) == C.FORMAT_HANDLED;
    }

    private static TrackSelectionOverride single(ExoTrackSelection track) {
        return track == null || track.length() == 0 ? null :
                new TrackSelectionOverride(track.getTrackGroup(), track.getIndexInTrackGroup(0));
    }

    private static FixedTrackSelection fixed(TrackSelectionOverride selection) {
        return new FixedTrackSelection(selection.mediaTrackGroup, selection.trackIndices.get(0));
    }

    private static Tracks readback(Tracks original, ExoTrackSelection[] picks) {
        List<Tracks.Group> groups = new ArrayList<>();
        for (Tracks.Group row : original.getGroups()) {
            if (row.getType() != C.TRACK_TYPE_TEXT && row.getType() != C.TRACK_TYPE_AUDIO) {
                groups.add(row);
                continue;
            }
            TrackGroup group = row.getMediaTrackGroup();
            int[] support = new int[row.length];
            boolean[] selected = new boolean[row.length];
            for (int i = 0; i < row.length; i++) {
                support[i] = row.getTrackSupport(i);
                for (var pick : picks) if (pick != null && group.equals(pick.getTrackGroup()) &&
                        pick.indexOf(i) != C.INDEX_UNSET) selected[i] = true;
            }
            groups.add(new Tracks.Group(group, row.isAdaptiveSupported(), support, selected));
        }
        return new Tracks(groups);
    }

    @Override public TrackSelectorResult selectTracks(RendererCapabilities[] slots, TrackGroupArray groups,
            MediaSource.MediaPeriodId id, Timeline timeline) throws ExoPlaybackException {
        TrackSelectorResult base = delegate.selectTracks(slots, groups, id, timeline);
        MediaItem item = source(timeline, id);
        if (item == null) return base;
        var picks = base.selections.clone();
        var settings = base.rendererConfigurations.clone();
        int audio = C.INDEX_UNSET, text = C.INDEX_UNSET;
        for (int i = 0; i < picks.length; i++) {
            if (picks[i] == null) continue;
            if (slots[i].getTrackType() == C.TRACK_TYPE_AUDIO) audio = i;
            if (slots[i].getTrackType() == C.TRACK_TYPE_TEXT && text == C.INDEX_UNSET) text = i;
        }
        if (audio != C.INDEX_UNSET && delegate instanceof DecodeTrackSelector decode) {
            var saved = decode.preloadChoice(item, base.tracks);
            if (saved != null && saved.getType() == C.TRACK_TYPE_AUDIO
                    && groups.indexOf(saved.mediaTrackGroup) != C.INDEX_UNSET && supports(slots[audio], saved))
                picks[audio] = fixed(saved);
        }

        if (text == C.INDEX_UNSET) text = lane(slots, C.TRACK_TYPE_TEXT, C.INDEX_UNSET);
        int other = lane(slots, C.TRACK_TYPE_TEXT, text);
        var selected = text < 0 ? null : single(picks[text]);
        var snapshot = request;
        var manual = same(snapshot.item(), item) ? snapshot.override() : null;
        List<TrackSelectionOverride> available = new ArrayList<>();
        int destination = selected == null ? text : other;
        if (destination >= 0) for (var row : base.tracks.getGroups()) {
            if (row.getType() != C.TRACK_TYPE_TEXT) continue;
            for (int i = 0; i < row.length; ++i) {
                var choice = new TrackSelectionOverride(row.getMediaTrackGroup(), i);
                if (row.isTrackSupported(i) && supports(slots[destination], choice)) available.add(choice);
            }
        }
        var plan = new CaptionChoice<>(selected, manual, available, snapshot.automatic() == null ? null :
                value -> snapshot.automatic().test(value.mediaTrackGroup.getFormat(value.trackIndices.get(0))));
        if (text >= 0 && selected == null && plan.primary != null) {
            picks[text] = fixed(plan.primary);
            settings[text] = RendererConfiguration.DEFAULT;
        }
        if (other >= 0) {
            picks[other] = plan.secondary == null ? null : fixed(plan.secondary);
            settings[other] = plan.secondary == null ? null : RendererConfiguration.DEFAULT;
        }
        var state = new SubtitleSelectionState(plan.primary, manual, plan.secondary, available);
        return new TrackSelectorResult(settings, picks, readback(base.tracks, picks),
                new Activated(base.info, item, state));
    }
}
