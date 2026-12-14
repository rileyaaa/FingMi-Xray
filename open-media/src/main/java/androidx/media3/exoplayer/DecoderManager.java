package androidx.media3.exoplayer;

import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;

import java.util.Objects;
import java.util.concurrent.CopyOnWriteArrayList;

/** The player and its preload selectors see the same live choices. */
public final class DecoderManager {
    private final CopyOnWriteArrayList<DecodeTrackSelector> selectors = new CopyOnWriteArrayList<>();
    private final DecoderSelection state;
    private ExoPlayer owner;

    public DecoderManager(DecoderMode audio, DecoderMode video) {
        state = new DecoderSelection(audio, video, this::refresh);
    }

    public void registerTrackSelector(DecodeTrackSelector selector) {
        selectors.addIfAbsent(Objects.requireNonNull(selector));
    }

    public void attach(ExoPlayer player) {
        if (owner != null && owner != player) throw new IllegalStateException("Player already attached");
        owner = Objects.requireNonNull(player);
    }

    public void detach() {
        owner = null;
        selectors.clear();
    }

    public void refresh() {
        for (DecodeTrackSelector selector : selectors) selector.refreshDecoderSelection();
    }

    public DecoderSelection selection() { return state; }
    public DecoderMode getAudioMode() { return state.audio(); }
    public DecoderMode getVideoMode() { return state.video(); }
    public void selectAudioDecoder(DecoderMode mode) { state.select(false, mode); }
    public void selectVideoDecoder(DecoderMode mode) { state.select(true, mode); }
}
