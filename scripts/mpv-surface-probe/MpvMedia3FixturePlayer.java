package com.fongmi.android.tv.probe;

import android.net.Uri;
import android.os.Handler;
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

/** Independently buildable subset of the 593 control contract for one local fixture. */
public final class MpvMedia3FixturePlayer extends SimpleBasePlayer {
    interface Port extends AutoCloseable {
        MpvSurfaceProbe.PlaybackStatus snapshot();
        MpvTrackSnapshot tracks();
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
        final long id = port.load(local);
        media = id;
        item = next;
        futures.select(id);
        tracks.selectMedia(id);
        tracks.accept(port.tracks());
        invalidateState();
    }

    /** Queue a primary audio/subtitle choice; only onTracksChanged confirms selection. */
    public boolean selectFixtureTrack(TrackGroup group) {
        verifyApplicationThread();
        if (closed) return false;
        final MpvTrackSnapshot.Track choice = tracks.resolve(group);
        return choice != null && port.selectTrack(media, choice.type, choice.id);
    }

    private MpvSurfaceProbe.PlaybackStatus currentSnapshot() {
        MpvSurfaceProbe.PlaybackStatus state = port.snapshot();
        return !closed && state != null && state.media == media ? state : null;
    }

    private void changed() {
        verifyApplicationThread();
        if (closed) return;
        final MpvSurfaceProbe.PlaybackStatus next = currentSnapshot();
        if (next == null) return;
        tracks.accept(port.tracks());
        futures.accept(next);
        invalidateState();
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
        return futures.pause(port.pause(!playWhenReady));
    }

    @Override protected ListenableFuture<?> handleSeek(int mediaItemIndex, long positionMs, int command) {
        if (closed || media == 0 || mediaItemIndex != 0)
            return Futures.immediateFailedFuture(new IllegalArgumentException("single local fixture required"));
        // SimpleBasePlayer already sends its seek discontinuity for the user's
        // operation. Completion supplies the fresh position, not another event.
        return futures.seek(port.seek(positionMs == C.TIME_UNSET ? 0 : positionMs));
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
