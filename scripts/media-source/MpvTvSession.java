package com.fingmi593.tv;

import android.net.Uri;
import android.content.Context;
import android.os.Handler;
import androidx.media3.common.Format;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.exoplayer.text.SubtitleTrackInfo;
import androidx.media3.mpvplayer.MpvSubtitleContentLoader;
import java.util.function.Consumer;
import java.util.function.Predicate;
import android.os.Looper;
import android.view.Surface;

import androidx.media3.common.C;
import androidx.media3.common.MediaChapter;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.PlaybackParameters;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.datasource.DataSource;
import androidx.media3.exoplayer.iso.IsoNavigationPlayerController;
import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;
import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.video.MpvVideoEqualizer;

import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.ListenableFutureTask;

import java.io.IOException;
import java.util.List;
import java.util.Objects;

/**
 * One TV Media3 player remains attached across tunes while every occurrence
 * receives a fresh worker and input. All public state is owned by the app Looper.
 */
public class MpvTvSession extends SimpleBasePlayer implements MediaChapter.Provider {
    private final MpvPlaybackSlot slot = new MpvPlaybackSlot();
    private final MpvTvOutput.FirstFrame<Surface> firstFrame = new MpvTvOutput.FirstFrame<>();
    private final MpvTvOutput output = new MpvTvOutput(slot, this::surfaceChanged, this::textureFrame);
    private final ListenableFutureTask<Void> drained = ListenableFutureTask.create(() -> null);
    private final Handler ui;
    private final MpvTvAudioFocus focus;
    private final IsoNavigationPlayerController navigation;
    private final Runnable pulse = this::refresh;
    private MpvAndroidOptions options;
    private MpvDecoderMode decoder;
    private DataSource.Factory next, active;
    private MpvItemPlayer item;
    private MediaItem media;
    private MpvTvCaptions captions;
    private MpvSubtitleContentLoader loader;
    private boolean showHistory, automatic;
    private Predicate<MediaItem.SubtitleConfiguration> excludeSecondary = value -> false;
    private final java.util.ArrayList<MediaItem.SubtitleConfiguration> extraCaptions = new java.util.ArrayList<>();
    private Surface surface;
    private Object identity;
    private long position = C.TIME_UNSET;
    // User intent is not proof of usable Android audio focus.
    private boolean play, prepared, released, opening, initialized;
    private int playReason = PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST;
    private boolean primaryVisible = true, secondaryVisible = true;
    private long endingMs;
    private PlaybackException failure;
    private PlaybackParameters rate = PlaybackParameters.DEFAULT;
    private TrackSelectionParameters selection = TrackSelectionParameters.DEFAULT;
    private MpvSubtitleOptions style;
    private MpvVideoEqualizer equalizer = MpvVideoEqualizer.DEFAULT;
    private SubtitleOffsets offsets = SubtitleOffsets.ZERO;
    private long audioOffsetMs;
    private record OffsetObserver(Runnable changed) { }
    private OffsetObserver offsetObserver;
    private OffsetObserver subtitleOffsetObserver;
    private float volume = 1f, unmuteVolume = 1f;
    private int repeatMode = REPEAT_MODE_OFF;

    public MpvTvSession(Context context, DataSource.Factory input, MpvDecoderMode decoder, MpvAndroidOptions options) {
        super(Objects.requireNonNull(Looper.myLooper()));
        ui = new Handler(getApplicationLooper());
        focus = new MpvTvAudioFocus(context, ui, this::focusChanged);
        navigation = new IsoNavigationPlayerController(this);
        next = Objects.requireNonNull(input);
        this.decoder = Objects.requireNonNull(decoder);
        this.options = Objects.requireNonNull(options);
    }

    private void schedule() {
        ui.removeCallbacks(pulse);
        if (!ui.postDelayed(pulse, 40)) {
            slot.close();
            focus.abandon();
            drained.cancel(false);
        }
    }

    private void refresh() {
        if (released) {
            if (output.drain() && !slot.draining()) drained.run();
            else schedule();
            return;
        }
        boolean again = !output.drain();
        if (opening) {
            try {
                var worker = slot.poll();
                if (worker != null) {
                    worker.ending(endingMs);
                    if (!primaryVisible || !secondaryVisible) worker.visibility(primaryVisible, secondaryVisible);
                    item = MpvItemPlayer.attach(media, identity, canPlayWithFocus(), worker);
                    opening = false;
                }
            } catch (IOException | RuntimeException | LinkageError rejected) {
                slot.retire();
                opening = prepared = false;
                focus.abandon();
                firstFrame.discard();
                failure = new PlaybackException("Unavailable MPV media input", null,
                        PlaybackException.ERROR_CODE_IO_UNSPECIFIED);
            }
        }
        if (item != null) {
            State snapshot = item.getState();
            if (snapshot.playbackState == STATE_READY && !initialized) {
                initialized = true;
                // A player handoff can set volume after prepare(), while the item is opening.
                // Queue gain before releasing the initial pause, including on surface recovery.
                if (volume != 1f) item.setGain(volume);
                if (repeatMode != REPEAT_MODE_OFF) item.setRepeat(true);
                item.restorePreferences(selection);
                captions = item.startCaptions();
                captions.start(loader, showHistory, automatic, excludeSecondary, selection, extraCaptions);
                if (!rate.equals(PlaybackParameters.DEFAULT)) item.handleSetPlaybackParameters(rate);
                if (style != null) item.setSubtitleOptions(style);
                if (!equalizer.equals(MpvVideoEqualizer.DEFAULT)) item.setVideoEqualizer(equalizer);
                if (audioOffsetMs != 0) applyAudioOffset(item, audioOffsetMs);
                if (!offsets.equals(SubtitleOffsets.ZERO)) applySubtitleOffsets(item, offsets);
                if (snapshot.playWhenReady != canPlayWithFocus()) applyItemPlay();
            }
            if (snapshot.playbackState == STATE_ENDED || snapshot.playerError != null) {
                prepared = false;
                focus.abandon();
                firstFrame.discard();
            } else again = true;
        }
        if (captions != null) captions.pulse();
        // Listener delivery may stop, release or replace this occurrence.
        invalidateState();
        if (!released && (again || opening || slot.draining())) schedule();
    }

    private void detach(boolean savePosition) {
        var previous = item;
        if (initialized) {
            audioOffsetMs = previous.getAudioOffsetMs();
            rememberConfirmedSubtitleOffsets(previous);
        }
        item = null;
        captions = null;
        opening = initialized = false;
        if (previous != null) {
            if (savePosition) {
                long resume = previous.resumePositionMs();
                if (resume != C.TIME_UNSET) position = resume;
            }
            previous.release();
        }
        slot.retire();
        if (slot.draining()) schedule();
    }

    private boolean canPlayWithFocus() {
        return play && focus.state() == MpvTvAudioFocus.GRANTED;
    }

    private int focusSuppression() {
        return play && prepared && media != null && focus.state() == MpvTvAudioFocus.WAITING
                ? PLAYBACK_SUPPRESSION_REASON_TRANSIENT_AUDIO_FOCUS_LOSS
                : PLAYBACK_SUPPRESSION_REASON_NONE;
    }

    private void requestPlaybackFocus() {
        if (!play || !prepared || media == null || surface == null || !surface.isValid()) return;
        if (focus.request() == MpvTvAudioFocus.DENIED) {
            play = false;
            playReason = PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS;
        }
    }

    private ListenableFuture<?> applyItemPlay() {
        if (!initialized) return Futures.immediateVoidFuture();
        MpvItemPlayer owner = item;
        boolean allowed = canPlayWithFocus();
        ListenableFuture<?> applied = owner.handleSetPlayWhenReady(allowed);
        // If the normal pause command cannot be accepted, do not knowingly
        // leave a focus-suppressed native worker audible. Retire just that
        // still-current item; normal explicit preparation can reopen it.
        if (!allowed) applied.addListener(() -> {
            if (released || item != owner || canPlayWithFocus()) return;
            try {
                applied.get();
            } catch (java.util.concurrent.ExecutionException | java.util.concurrent.CancellationException rejected) {
                stopAfterFailedPause();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                stopAfterFailedPause();
            }
        }, command -> ui.post(command));
        return applied;
    }

    private void stopAfterFailedPause() {
        detach(true);
        if (play) playReason = PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS;
        prepared = play = false;
        focus.abandon();
        invalidateState();
    }

    private void focusChanged(int state) {
        if (released || !prepared || media == null || !play) return;
        if (state == MpvTvAudioFocus.DENIED) {
            play = false;
            playReason = PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS;
        }
        applyItemPlay();
        invalidateState();
    }

    private void tune() {
        if (released || !prepared || media == null || surface == null || !surface.isValid()) return;
        requestPlaybackFocus();
        failure = null;
        String uri = Objects.requireNonNull(media.localConfiguration).uri.toString();
        try {
            slot.tune(surface, uri, new MpvTvInput(active), position, false, decoder, options);
        } catch (RuntimeException | LinkageError rejected) {
            focus.abandon();
            throw rejected;
        }
        opening = true;
        schedule();
    }

    private void surfaceChanged(Surface target) {
        if (released) return;
        detach(true);
        surface = target;
        if (target == null || !target.isValid()) focus.abandon();
        firstFrame.surface(target);
        tune();
        schedule();
    }

    private void textureFrame(Surface source) {
        if (!released && prepared && media != null && (opening || item != null) &&
                firstFrame.frame(source, identity)) schedule();
    }

    public final IsoNavigationPlayerController disc() { return navigation; }

    public final void setDiscDataSourceFactory(DataSource.Factory next) {
        verifyApplicationThread();
        this.next = Objects.requireNonNull(next);
    }

    @Override protected State getState() {
        // Media3's session only republishes the current item's metadata when this read is available.
        var commands = new Commands.Builder().addAll(COMMAND_SET_MEDIA_ITEM, COMMAND_PLAY_PAUSE,
                COMMAND_GET_TIMELINE, COMMAND_GET_CURRENT_MEDIA_ITEM, COMMAND_GET_METADATA, COMMAND_SET_VIDEO_SURFACE,
                COMMAND_PREPARE, COMMAND_STOP, COMMAND_RELEASE, COMMAND_SET_SPEED_AND_PITCH,
                COMMAND_SET_TRACK_SELECTION_PARAMETERS, COMMAND_GET_VOLUME, COMMAND_SET_VOLUME,
                COMMAND_SET_REPEAT_MODE);
        if (item != null) {
            var state = item.getState();
            commands.addAll(state.availableCommands);
            boolean rendered = firstFrame.take(identity, surface != null && surface.isValid() &&
                    state.playbackState == STATE_READY && state.videoSize.width > 0 && state.videoSize.height > 0);
            return state.buildUpon().setAvailableCommands(commands.build())
                    .setNewlyRenderedFirstFrame(rendered)
                    .setVolume(volume).setUnmuteVolume(unmuteVolume).setRepeatMode(repeatMode)
                    .setPlayWhenReady(play, playReason)
                    .setPlaybackSuppressionReason(focusSuppression()).build();
        }
        var state = new State.Builder().setAvailableCommands(commands.build())
                .setVolume(volume).setUnmuteVolume(unmuteVolume).setRepeatMode(repeatMode)
                .setPlaybackState(prepared && media != null ? STATE_BUFFERING : STATE_IDLE)
                .setPlayWhenReady(play, playReason)
                .setPlaybackSuppressionReason(focusSuppression())
                .setIsLoading(prepared && media != null).setPlaybackParameters(rate)
                .setTrackSelectionParameters(selection).setPlayerError(failure);
        if (media != null) state.setPlaylist(List.of(new MediaItemData.Builder(identity)
                .setMediaItem(media).build())).setCurrentMediaItemIndex(0)
                .setContentPositionMs(position == C.TIME_UNSET ? 0 : position);
        return state.build();
    }

    @Override protected ListenableFuture<?> handleSetMediaItems(List<MediaItem> items, int index, long start) {
        if (items.size() > 1 || (index != C.INDEX_UNSET && index != 0))
            throw new IllegalArgumentException("One TV item at a time");
        MediaItem incoming = items.isEmpty() ? null : items.get(0);
        if (incoming != null && (incoming.localConfiguration == null ||
                incoming.localConfiguration.uri.toString().isBlank()))
            throw new IllegalArgumentException("Missing MPV media input");
        if (start != C.TIME_UNSET && (start < 0 || start >= 1L << 42))
            throw new IllegalArgumentException("Invalid playback position");
        detach(false);
        focus.abandon();
        extraCaptions.clear();
        media = incoming;
        active = navigation.prepareInput(incoming, next);
        identity = new Object();
        firstFrame.item(incoming == null ? null : identity);
        position = start;
        offsets = SubtitleOffsets.ZERO;
        endingMs = 0;
        failure = null;
        if (media == null) prepared = false;
        tune();
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handlePrepare() {
        if (!prepared && media != null) {
            detach(false);
            prepared = true;
            failure = null;
            tune();
        }
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleStop() {
        prepared = false;
        firstFrame.discard();
        detach(true);
        focus.abandon();
        failure = null;
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleRelease() {
        released = true;
        offsetObserver = null;
        subtitleOffsetObserver = null;
        prepared = false;
        ui.removeCallbacks(pulse);
        detach(false);
        focus.abandon();
        navigation.close();
        output.clear(null);
        firstFrame.item(null);
        firstFrame.surface(null);
        surface = null;
        media = null;
        loader = null;
        extraCaptions.clear();
        next = active = null;
        slot.close();
        refresh();
        return drained;
    }

    @Override protected ListenableFuture<?> handleSetVideoOutput(Object target) {
        output.attach(target);
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleClearVideoOutput(Object expected) {
        output.clear(expected);
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleSetPlayWhenReady(boolean value) {
        play = value;
        playReason = PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST;
        if (play) requestPlaybackFocus();
        ListenableFuture<?> changed = applyItemPlay();
        if (!play) focus.abandon();
        return changed;
    }

    @Override protected ListenableFuture<?> handleSetRepeatMode(int mode) {
        if (mode != REPEAT_MODE_OFF && mode != REPEAT_MODE_ONE && mode != REPEAT_MODE_ALL)
            throw new IllegalArgumentException("Invalid repeat mode");
        repeatMode = mode;
        // This TV player only accepts one item; ALL and ONE repeat that occurrence.
        return initialized ? item.setRepeat(mode != REPEAT_MODE_OFF) : Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleSetVolume(float value, int operation) {
        if (!(value >= 0f && value <= 1f)) throw new IllegalArgumentException("Invalid playback volume");
        if (value > 0f) unmuteVolume = value;
        volume = value;
        return initialized ? item.setGain(value) : Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleSetPlaybackParameters(PlaybackParameters value) {
        rate = value;
        return initialized ? item.handleSetPlaybackParameters(value) : Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleSetTrackSelectionParameters(TrackSelectionParameters value) {
        // Never carry item-specific MPV track groups to another channel.
        if (value.overrides.isEmpty()) selection = value;
        return initialized ? item.handleSetTrackSelectionParameters(value) : Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleSeek(int index, long ms, int command) {
        if (item == null || released) return Futures.immediateCancelledFuture();
        long replay = item.replayFromEnd(index, ms);
        if (replay == C.TIME_UNSET) return item.handleSeek(index, ms, command);
        // The finished native lease cannot seek. Re-open only for the explicit
        // command on this occurrence, retaining the TV's current input factory.
        detach(false);
        position = replay;
        prepared = true;
        failure = null;
        tune();
        return Futures.immediateVoidFuture();
    }

    public final PlaybackPcmCapture getPlaybackPcmCapture() { return slot.capture(); }

    @Override public final List<MediaChapter> getCurrentMediaChapters() {
        verifyApplicationThread();
        return item == null ? List.of() : item.getCurrentMediaChapters();
    }

    @Override public final boolean selectChapter(MediaChapter value) {
        verifyApplicationThread();
        return item != null && item.selectChapter(value);
    }

    protected final MpvAndroidOptions outputOptions() { return options; }

    protected final boolean replaceOutputOptions(MpvAndroidOptions next) {
        verifyApplicationThread();
        if (released) throw new IllegalStateException("Released player");
        boolean activeItem = prepared && surface != null && media != null;
        if (activeItem) detach(true);
        options = Objects.requireNonNull(next);
        if (activeItem) {
            tune();
            invalidateState();
        }
        return activeItem;
    }

    public final MpvDecoderMode getVideoDecoderMode() { return decoder; }

    public final void setVideoDecoderMode(MpvDecoderMode mode) {
        verifyApplicationThread();
        if (decoder != Objects.requireNonNull(mode)) {
            decoder = mode;
            if (prepared) { detach(true); tune(); }
        }
    }

    protected final ListenableFuture<Void> applyFilter(boolean video, int[] values) {
        verifyApplicationThread();
        return released || !initialized || item == null
                ? Futures.immediateCancelledFuture() : item.filter(video, values);
    }

    public final void setVideoEqualizer(MpvVideoEqualizer value) {
        verifyApplicationThread();
        equalizer = Objects.requireNonNull(value);
        if (initialized) item.setVideoEqualizer(value);
    }

    public final void setSubtitleOptions(MpvSubtitleOptions value) {
        verifyApplicationThread();
        style = Objects.requireNonNull(value);
        if (initialized) item.setSubtitleOptions(value);
    }

    public final void setSubtitleOutputVisibility(boolean primary, boolean secondary) {
        verifyApplicationThread();
        primaryVisible = primary;
        secondaryVisible = secondary;
        if (item != null) item.visibility(primary, secondary);
    }

    public final void setEndTrimDurationMs(long value) {
        verifyApplicationThread();
        endingMs = Math.max(0, value);
        if (item != null) {
            item.ending(endingMs);
            invalidateState();
        }
    }

    public final boolean isEndTrimManaged() {
        verifyApplicationThread();
        return item != null && item.hasTrim();
    }

    public final long getUntrimmedDurationMs() {
        verifyApplicationThread();
        return item == null ? C.TIME_UNSET : item.originalDurationMs();
    }

    public final long getAudioOffsetMs() {
        verifyApplicationThread();
        return initialized ? item.getAudioOffsetMs() : audioOffsetMs;
    }

    public final void setAudioOffsetMs(long value) {
        verifyApplicationThread();
        if (released || value < -10000 || value > 10000) return;
        if (initialized) applyAudioOffset(item, value);
        else audioOffsetMs = value;
    }

    public final Runnable observeAudioOffset(Runnable changed) {
        verifyApplicationThread();
        if (released) return () -> { };
        var observer = new OffsetObserver(Objects.requireNonNull(changed));
        offsetObserver = observer;
        return () -> {
            verifyApplicationThread();
            if (offsetObserver == observer) offsetObserver = null;
        };
    }

    private void applyAudioOffset(MpvItemPlayer current, long value) {
        current.setAudioOffsetMs(value, () -> {
            var observer = offsetObserver;
            // A newly opened panel can observe the current item, but not a receipt from an outgoing item.
            if (!released && initialized && item == current && observer != null) observer.changed().run();
        });
    }

    public final SubtitleOffsets getSubtitleOffsets() {
        verifyApplicationThread();
        var result = initialized ? item.getSubtitleOffsets() : null;
        return result == null ? offsets : result;
    }

    public final void setSubtitleOffsets(SubtitleOffsets value) {
        verifyApplicationThread();
        // Validate before changing the fallback used while a Surface or worker is replaced.
        if (released || !MpvPlaybackWorker.validOffsets(value)) return;
        if (initialized) applySubtitleOffsets(item, value);
        else offsets = value;
    }

    public final Runnable observeSubtitleOffsets(Runnable changed) {
        verifyApplicationThread();
        if (released) return () -> { };
        var observer = new OffsetObserver(Objects.requireNonNull(changed));
        subtitleOffsetObserver = observer;
        return () -> {
            verifyApplicationThread();
            if (subtitleOffsetObserver == observer) subtitleOffsetObserver = null;
        };
    }

    private void rememberConfirmedSubtitleOffsets(MpvItemPlayer current) {
        SubtitleOffsets accepted = current.confirmedSubtitleOffsets();
        // The render worker may have published its receipt just before this surface was replaced.
        if (accepted != null) offsets = accepted;
    }

    private void applySubtitleOffsets(MpvItemPlayer current, SubtitleOffsets value) {
        current.setSubtitleOffsets(value, () -> {
            if (released || !initialized || item != current) return;
            rememberConfirmedSubtitleOffsets(current);
            var observer = subtitleOffsetObserver;
            if (observer != null) observer.changed().run();
        });
    }

    protected final void configureSubtitleExclusion(Predicate<MediaItem.SubtitleConfiguration> test) {
        excludeSecondary = Objects.requireNonNull(test);
    }

    public final void setSubtitleContentLoader(MpvSubtitleContentLoader value) {
        verifyApplicationThread();
        if (released || loader == value) return;
        loader = Objects.requireNonNull(value);
        if (captions != null) captions.bind(loader);
    }

    public final void setSubtitleContentEnabled(boolean value) {
        verifyApplicationThread();
        showHistory = value;
        if (captions != null) captions.history(value);
    }

    public final SubtitleContent getSubtitleContentForSelection(TrackSelectionOverride selected) {
        verifyApplicationThread();
        return captions == null ? SubtitleContent.UNSUPPORTED : captions.content(selected);
    }

    public final boolean canRetrySubtitleContent(Format format) {
        verifyApplicationThread();
        return captions != null && captions.canRetry(format);
    }

    public final void retrySubtitleContent(Format format) {
        verifyApplicationThread();
        if (captions != null) captions.retry(format);
    }

    public final void setSecondaryTextTrackAutoSelectionEnabled(boolean value) {
        verifyApplicationThread();
        automatic = value;
        if (captions != null) captions.automatic(value);
    }

    public final void resetSecondaryTextTrackSelection() {
        setSecondaryTextTrackAutoSelectionEnabled(false);
        if (captions != null && getSubtitleSelectionState().activeSecondarySelection != null)
            item.setSecondaryTextTrackSelectionOverride(null);
    }

    public final SubtitleTrackInfo getSubtitleTrackInfo(TrackSelectionOverride selected) {
        verifyApplicationThread();
        return captions == null ? null : captions.info(selected);
    }

    public final SubtitleTrackInfo.LiveOutput getSubtitleLiveOutput(TrackSelectionOverride selected) {
        var info = getSubtitleTrackInfo(selected);
        return info == null ? SubtitleTrackInfo.LiveOutput.NONE : info.liveOutput;
    }

    public final Uri getExternalSubtitleUri(TrackSelectionOverride selected) {
        var info = getSubtitleTrackInfo(selected);
        return info == null ? null : info.externalUri;
    }

    public final boolean isExternalAudioTrack(TrackSelectionOverride selected) {
        verifyApplicationThread();
        if (item == null || selected == null || selected.getType() != C.TRACK_TYPE_AUDIO) return false;
        var track = item.selectedTrack(selected);
        // A selection from another occurrence is not valid for prefetch from this file.
        return track == null || item.origin(-track.id) == 1;
    }

    public final Runnable observeSubtitleText(TrackSelectionOverride selected, Consumer<String> observer) {
        verifyApplicationThread();
        if (captions == null) throw new IllegalStateException("No caption owner");
        return captions.observe(selected, observer);
    }

    public final Runnable observeBitmapSubtitleOutput(TrackSelectionOverride selected, Consumer<CueGroup> observer) {
        verifyApplicationThread();
        if (captions == null) throw new IllegalStateException("No caption owner");
        return captions.observeImages(selected, observer);
    }

    public final boolean canAddSubtitle() {
        verifyApplicationThread();
        return captions != null && captions.canAdd();
    }

    public final boolean addSubtitle(MediaItem.SubtitleConfiguration value, Consumer<TrackSelectionOverride> done) {
        return submit(value, true, done);
    }

    public final boolean addSubtitleUnselected(MediaItem.SubtitleConfiguration value, Consumer<TrackSelectionOverride> done) {
        return submit(value, false, done);
    }

    private boolean submit(MediaItem.SubtitleConfiguration value, boolean activate, Consumer<TrackSelectionOverride> done) {
        verifyApplicationThread();
        Objects.requireNonNull(done);
        var owner = captions;
        return owner != null && owner.submit(value, activate, selected -> {
            if (owner == captions && selected != null && !extraCaptions.contains(value)) extraCaptions.add(value);
            done.accept(owner == captions ? selected : null);
        });
    }

    public final SubtitleSelectionState getSubtitleSelectionState() {
        verifyApplicationThread();
        return item == null ? SubtitleSelectionState.EMPTY : item.getSubtitleSelectionState();
    }

    public final ListenableFuture<?> setSecondaryTextTrackSelectionOverride(TrackSelectionOverride value) {
        verifyApplicationThread();
        return item == null ? Futures.immediateCancelledFuture() : item.setSecondaryTextTrackSelectionOverride(value);
    }
}
