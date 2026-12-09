package com.fongmi.android.tv.probe;

import android.net.Uri;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.TrackGroup;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import java.io.File;
import java.io.IOException;
import java.util.Collections;
import java.util.Objects;
import java.util.function.Consumer;

/** Independently buildable subset of the 593 control contract for one local fixture. */
public final class MpvMedia3FixturePlayer extends SimpleBasePlayer {
    interface Port extends AutoCloseable {
        MpvSurfaceProbe.PlaybackStatus snapshot();
        MpvTrackSnapshot tracks();
        MpvMedia3PcmFeed.Reader openFixturePcm();
        boolean selectTrack(long media, int type, int id);
        void setListener(Runnable listener);
        long load(File fixture) throws IOException;
        long seek(long positionMs);
        long pause(boolean paused);
        void setOutput(Object surface);
        void clearOutput(Object surface);
        void applyFrame(State.Builder builder);
        @Override void close();
    }

    private static final Player.Commands OUTPUT_ONLY = new Player.Commands.Builder()
            .add(Player.COMMAND_SET_VIDEO_SURFACE).add(Player.COMMAND_RELEASE).build();
    private static final Player.Commands FIXTURE = OUTPUT_ONLY.buildUpon()
            .add(Player.COMMAND_GET_CURRENT_MEDIA_ITEM).add(Player.COMMAND_GET_TIMELINE).add(Player.COMMAND_GET_TRACKS)
            .add(Player.COMMAND_PLAY_PAUSE).add(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM).build();
    private final Port port;
    private final MpvCommandFutures futures;
    private final MpvMedia3PlaybackState playback;
    private final MpvMedia3Tracks tracks = new MpvMedia3Tracks();
    private long media;
    private long pcmSeek, pcmPause, pcmSequence;
    private PcmSubscription pcm;
    private MediaItem item;
    private boolean closed;

    public static MpvMedia3FixturePlayer create(Handler main) {
        return new MpvMedia3FixturePlayer(main, new NativePort(main));
    }

    MpvMedia3FixturePlayer(Handler main, Port port) {
        super(main.getLooper());
        this.port = port;
        this.futures = new MpvCommandFutures(r -> {
            if (!main.post(r)) throw new IllegalStateException("Media3 application looper stopped");
        });
        this.playback = new MpvMedia3PlaybackState(this::currentSnapshot);
        port.setListener(this::changed);
    }

    /** Only explicit local synthetic-media loading is implemented. */
    public void openFixture(File file) throws IOException {
        verifyApplicationThread();
        if (closed) throw new IllegalStateException("player closed");
        final File local = file.getCanonicalFile();
        final MediaItem next = MediaItem.fromUri(Uri.fromFile(local));
        suspendPcm();
        final long id;
        try { id = port.load(local); }
        catch (IOException | RuntimeException error) {
            refreshPcm(currentSnapshot());
            throw error;
        }
        pcmSeek = pcmPause = 0;
        pcmSequence = -1;
        media = id;
        item = next;
        futures.select(id);
        tracks.selectMedia(id);
        tracks.accept(port.tracks());
        refreshPcm(currentSnapshot());
        invalidateState();
    }

    /** Queue a primary audio/subtitle choice; only onTracksChanged confirms selection. */
    public boolean selectFixtureTrack(TrackGroup group) {
        verifyApplicationThread();
        if (closed) return false;
        final MpvTrackSnapshot.Track choice = tracks.resolve(group);
        if (choice == null) return false;
        if (choice.type == MpvTrackSnapshot.AUDIO) suspendPcm();
        final boolean accepted = port.selectTrack(media, choice.type, choice.id);
        // The native gate refuses to re-open while a selection is unresolved.
        if (choice.type == MpvTrackSnapshot.AUDIO) refreshPcm(currentSnapshot());
        return accepted;
    }

    private MpvSurfaceProbe.PlaybackStatus currentSnapshot() {
        MpvSurfaceProbe.PlaybackStatus state = port.snapshot();
        return !closed && state != null && state.media == media ? state : null;
    }

    private void changed() {
        verifyApplicationThread();
        if (closed) return;
        final MpvSurfaceProbe.PlaybackStatus next = currentSnapshot();
        if (next == null) { suspendPcm(); return; }
        if (next.sequence < pcmSequence) return;
        tracks.accept(port.tracks());
        refreshPcm(next);
        futures.accept(next);
        invalidateState();
        // Publish AFTER the actual Player state/listener transition. A listener
        // can release the player or select a replacement during that dispatch.
        final MpvSurfaceProbe.PlaybackStatus live = currentSnapshot();
        if (pcm != null && live != null && live.media == next.media && live.sequence >= pcmSequence &&
                live.pcmTail == 2 && live.phase == MpvSurfaceProbe.PlaybackStatus.ENDED && pcmPause == 0 && pcmSeek == 0)
            pcm.feed.finish(live.media);
    }

    /**
     * Subscribe to one local fixture on the application looper. Publication
     * uses a separate consumer looper, never the Player thread.
     */
    public PcmSubscription listenFixturePcm(Handler consumer, Consumer<MpvFixturePcmSample> callback) {
        return listenFixturePcm(consumer, callback, ignored -> {});
    }

    public PcmSubscription listenFixturePcm(Handler consumer, Consumer<MpvFixturePcmSample> callback,
                                            Consumer<MpvFixturePcmSample.End> ended) {
        verifyPcmSubscriber(consumer, callback);
        Objects.requireNonNull(ended);
        final HandlerThread worker = new HandlerThread("fingmi593-pcm-fixture");
        worker.start();
        final Handler capture = new Handler(worker.getLooper());
        return subscribePcm(capture::postDelayed, consumer, callback, ended, worker::quit);
    }

    PcmSubscription subscribePcm(MpvMedia3PcmFeed.Scheduler capture, Handler consumer,
                                 Consumer<MpvFixturePcmSample> callback, Runnable retire) {
        return subscribePcm(capture, consumer, callback, ignored -> {}, retire);
    }

    PcmSubscription subscribePcm(MpvMedia3PcmFeed.Scheduler capture, Handler consumer,
                                 Consumer<MpvFixturePcmSample> callback, Consumer<MpvFixturePcmSample.End> ended,
                                 Runnable retire) {
        verifyPcmSubscriber(consumer, callback);
        pcm = new PcmSubscription(new MpvMedia3PcmFeed(capture, consumer::postDelayed, port::openFixturePcm,
                callback, ended), retire);
        refreshPcm(currentSnapshot());
        return pcm;
    }

    private void verifyPcmSubscriber(Handler consumer, Consumer<MpvFixturePcmSample> callback) {
        verifyApplicationThread();
        Objects.requireNonNull(callback);
        if (closed || pcm != null) throw new IllegalStateException("only one open fixture PCM subscription");
        if (Objects.requireNonNull(consumer).getLooper() == getApplicationLooper())
            throw new IllegalArgumentException("fixture PCM callback requires a separate consumer looper");
    }

    public final class PcmSubscription implements AutoCloseable {
        private final MpvMedia3PcmFeed feed;
        private final Runnable retire;
        private PcmSubscription(MpvMedia3PcmFeed feed, Runnable retire) {
            this.feed = feed;
            this.retire = retire;
        }
        @Override public void close() {
            verifyApplicationThread();
            if (pcm != this) return;
            pcm = null;
            feed.close();
            retire.run();
        }
    }

    private void suspendPcm() { if (pcm != null) pcm.feed.update(null); }

    private void refreshPcm(MpvSurfaceProbe.PlaybackStatus state) {
        if (state == null) { suspendPcm(); return; }
        if (state.sequence < pcmSequence) return;
        pcmSequence = state.sequence;
        if (pcmSeek != 0 && (state.completedSeek == pcmSeek || state.rejectedSeek == pcmSeek)) pcmSeek = 0;
        if (pcmPause != 0 && (state.completedPause == pcmPause || state.rejectedPause == pcmPause)) pcmPause = 0;
        if (pcm == null) return;
        if (pcmSeek == 0 && pcmPause == 0) {
            if (state.pcmTail == 1 && (state.phase == MpvSurfaceProbe.PlaybackStatus.READY ||
                    state.phase == MpvSurfaceProbe.PlaybackStatus.BUFFERING)) {
                pcm.feed.awaitEndReceipt(state.media);
                return;
            }
            if (state.pcmTail == 2 && state.phase == MpvSurfaceProbe.PlaybackStatus.ENDED) return;
        }
        final int track = tracks.selectedAudio();
        if (closed || pcmSeek != 0 || pcmPause != 0 || track <= 0 ||
                state.phase != MpvSurfaceProbe.PlaybackStatus.READY || state.paused || state.pausedForCache) {
            suspendPcm();
        } else {
            pcm.feed.update(new MpvMedia3PcmFeed.Scope(media, state.completedSeek, track));
        }
    }

    @Override protected State getState() {
        final State.Builder state = new State.Builder().setAvailableCommands(OUTPUT_ONLY);
        if (item != null && !closed) {
            final MpvSurfaceProbe.PlaybackStatus s = currentSnapshot();
            final MediaItemData.Builder entry = new MediaItemData.Builder(media).setMediaItem(item).setTracks(tracks.get())
                    .setIsSeekable(s != null && s.durationMs >= 0 && s.phase != MpvSurfaceProbe.PlaybackStatus.ENDED);
            if (s != null && s.durationMs >= 0) entry.setDurationUs(s.durationMs * 1000);
            state.setPlaylist(Collections.singletonList(entry.build())).setCurrentMediaItemIndex(0);
            if (s != null) {
                // Do not advertise playable commands before the real native load exists.
                if (s.phase == MpvSurfaceProbe.PlaybackStatus.READY ||
                        (s.phase == MpvSurfaceProbe.PlaybackStatus.BUFFERING && s.durationMs >= 0)) {
                    state.setAvailableCommands(FIXTURE);
                }
                playback.applySnapshotToPublishedState(state,
                        Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST, s);
            } else {
                state.setPlaybackState(Player.STATE_BUFFERING).setIsLoading(true);
            }
            port.applyFrame(state);
        }
        return state.build();
    }

    @Override protected ListenableFuture<?> handleSetPlayWhenReady(boolean playWhenReady) {
        if (closed || media == 0) return Futures.immediateFailedFuture(new IllegalStateException("no current media"));
        suspendPcm();
        final long receipt = port.pause(!playWhenReady);
        if (receipt != 0) pcmPause = receipt;
        refreshPcm(currentSnapshot());
        return futures.pause(receipt);
    }

    @Override protected ListenableFuture<?> handleSeek(int mediaItemIndex, long positionMs, int command) {
        if (closed || media == 0 || mediaItemIndex != 0)
            return Futures.immediateFailedFuture(new IllegalArgumentException("single local fixture required"));
        // SimpleBasePlayer already sends its seek discontinuity for the user's
        // operation. Completion supplies the fresh position, not another event.
        suspendPcm();
        final long receipt = port.seek(positionMs == C.TIME_UNSET ? 0 : positionMs);
        if (receipt != 0) pcmSeek = receipt;
        refreshPcm(currentSnapshot());
        return futures.seek(receipt);
    }

    @Override protected ListenableFuture<?> handleSetVideoOutput(Object surface) {
        port.setOutput(surface);
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleClearVideoOutput(Object surface) {
        port.clearOutput(surface);
        return Futures.immediateVoidFuture();
    }

    @Override protected ListenableFuture<?> handleRelease() {
        closed = true;
        if (pcm != null) pcm.close();
        tracks.selectMedia(0);
        futures.close();
        port.close();
        return Futures.immediateVoidFuture();
    }

    private static final class NativePort implements Port {
        private final MpvSurfaceProbe probe;
        private final MpvMedia3Output output;
        private final MpvMedia3Views views;
        private final Handler main;
        private Runnable listener;

        NativePort(Handler main) {
            if (main.getLooper() != Looper.getMainLooper() || Looper.myLooper() != main.getLooper())
                throw new IllegalArgumentException("fixture player is constructed on its main application looper");
            this.main = main;
            probe = new MpvSurfaceProbe();
            output = new MpvMedia3Output(probe, main, () -> { if (listener != null) listener.run(); });
            views = new MpvMedia3Views(output, main);
        }
        @Override public MpvSurfaceProbe.PlaybackStatus snapshot() { return probe.playbackSnapshot(); }
        @Override public MpvTrackSnapshot tracks() { return probe.trackSnapshot(); }
        @Override public MpvMedia3PcmFeed.Reader openFixturePcm() {
            return MpvMedia3PcmFeed.nativeReader(probe.openFixturePcmReader());
        }
        @Override public boolean selectTrack(long media, int type, int id) {
            return probe.selectFixtureTrack(media, type, id);
        }
        @Override public void setListener(Runnable listener) {
            this.listener = listener;
            probe.setPlaybackStateListener(main, ignored -> { if (this.listener != null) this.listener.run(); });
        }
        @Override public long load(File fixture) throws IOException {
            output.loadFixture(fixture);
            return output.mediaGenerationForFixture();
        }
        @Override public long seek(long positionMs) { return probe.seekFixture(positionMs); }
        @Override public long pause(boolean paused) { return probe.setFixturePaused(paused); }
        @Override public void setOutput(Object surface) { views.setVideoOutput(surface); }
        @Override public void clearOutput(Object surface) { views.clearVideoOutput(surface); }
        @Override public void applyFrame(State.Builder builder) { output.applyToPublishedState(builder); }
        @Override public void close() { listener = null; views.close(); }
    }
}
