package com.fingmi593.tv;

import android.os.Handler;
import android.os.Looper;
import android.view.Surface;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.PlaybackParameters;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.text.SubtitleOffsets;

import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.ListenableFutureTask;

import java.util.ArrayDeque;
import java.util.Collections;
import java.util.Objects;
import java.util.function.Supplier;

/**
 * A single prepared open-media item on a fixed, caller-owned output. A replacement
 * needs a new bound input, item and worker. This layer never interprets an App URI.
 */
final class MpvItemPlayer extends SimpleBasePlayer {
    private record Pending(long sequence, ListenableFutureTask<Void> operation) { }
    private final MediaItem media;
    private final Object identity = new Object();
    private final Handler ui;
    private final MpvPlaybackWorker worker;
    private final ArrayDeque<Pending> waiting = new ArrayDeque<>();
    private final Runnable update = this::refresh;
    private final boolean initialPlay;
    private final ListenableFutureTask<Void> drained = task();
    private final PlaybackException failure = new PlaybackException(
            "MPV item playback failed", null, PlaybackException.ERROR_CODE_UNSPECIFIED);
    private boolean closing;
    private MpvOwnedBridge.Clock lastClock;

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvProgressiveInput source,
                                 long startMs, boolean play) {
        return new MpvItemPlayer(item, play, () -> MpvPlaybackWorker.prepare(surface, source, startMs, play));
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvOwnedBridge.Edl source,
                                 long startMs, boolean play) {
        return new MpvItemPlayer(item, play, () -> MpvPlaybackWorker.prepare(surface, source, startMs, play));
    }

    private MpvItemPlayer(MediaItem media, boolean play, Supplier<MpvPlaybackWorker> start) {
        super(Objects.requireNonNull(Looper.myLooper()));
        this.media = Objects.requireNonNull(media);
        initialPlay = play;
        ui = new Handler(getApplicationLooper());
        worker = start.get();
        schedule();
    }

    // Callers must retain the Surface and all borrowed descriptors until this is true.
    boolean hasReleasedOutput() { return worker.released(); }

    private static ListenableFutureTask<Void> task() {
        return ListenableFutureTask.create(() -> null);
    }

    private void schedule() {
        if (!ui.postDelayed(update, 40)) {
            worker.close();
            closing = true;
            while (!waiting.isEmpty()) waiting.removeFirst().operation.cancel(false);
            drained.cancel(false);
        }
    }

    private void refresh() {
        var sample = worker.snapshot();
        boolean terminal = switch (sample.phase()) {
            case RETIRED, FAILED, ENDED -> true;
            default -> false;
        };
        while (!waiting.isEmpty()) {
            var next = waiting.getFirst();
            if (!terminal && next.sequence > sample.confirmed()) break;
            waiting.removeFirst();
            if (next.sequence <= sample.confirmed()) next.operation.run();
            else next.operation.cancel(false);
        }
        // Future completion can re-enter through a Player listener.
        if (!closing) invalidateState();
        // A terminal transition can race this refresh. Drain only on its own sample.
        if (terminal && worker.released()) drained.run();
        else schedule();
    }

    private ListenableFuture<?> queued(long sequence) {
        var operation = task();
        if (sequence == 0 || closing) operation.cancel(false);
        else {
            waiting.addLast(new Pending(sequence, operation));
            if (waiting.size() > 64) waiting.removeFirst().operation.cancel(false);
        }
        return operation;
    }

    @Override protected State getState() {
        var sample = worker.snapshot();
        var clock = sample.clock();
        int status = switch (sample.phase()) {
            case PREPARING, SEEKING -> Player.STATE_BUFFERING;
            case READY -> Player.STATE_READY;
            case ENDED -> Player.STATE_ENDED;
            case FAILED, RETIRED -> Player.STATE_IDLE;
        };
        boolean ready = clock != null && !closing;
        boolean seekable = ready && clock.seekable();
        var commands = new Player.Commands.Builder().addAll(Player.COMMAND_GET_TIMELINE,
                Player.COMMAND_GET_CURRENT_MEDIA_ITEM, Player.COMMAND_RELEASE);
        if (status == Player.STATE_BUFFERING || status == Player.STATE_READY) commands.add(Player.COMMAND_STOP);
        if (ready) commands.addAll(Player.COMMAND_PLAY_PAUSE, Player.COMMAND_SET_SPEED_AND_PITCH);
        if (seekable) commands.add(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM);
        var entry = new MediaItemData.Builder(identity).setMediaItem(media).setIsSeekable(seekable);
        if (clock != null) lastClock = clock;
        var timing = status == Player.STATE_ENDED ? lastClock : clock;
        if (timing != null && timing.durationMs() >= 0 && timing.durationMs() <= Long.MAX_VALUE / 1000)
            entry.setDurationUs(timing.durationMs() * 1000);
        var state = new State.Builder().setAvailableCommands(commands.build())
                .setPlaylist(Collections.singletonList(entry.build())).setCurrentMediaItemIndex(0)
                .setPlaybackState(status).setIsLoading(status == Player.STATE_BUFFERING)
                .setPlayWhenReady(clock == null ? status == Player.STATE_BUFFERING && initialPlay : !clock.paused(),
                        Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST);
        if (timing != null)
            state.setPlaybackParameters(new PlaybackParameters(timing.speed(), timing.pitch()));
        if (sample.phase() == MpvPlaybackWorker.Phase.FAILED) state.setPlayerError(failure);
        if (status == Player.STATE_ENDED && timing != null)
            state.setContentPositionMs(timing.durationMs() >= 0 ? timing.durationMs() : timing.positionMs());
        if (clock != null) state.setContentPositionMs(() -> {
            var now = worker.snapshot().clock();
            return now == null ? clock.positionMs() : now.positionMs();
        });
        return state.build();
    }

    @Override protected ListenableFuture<?> handleSetPlayWhenReady(boolean play) {
        return queued(worker.pause(!play));
    }

    @Override protected ListenableFuture<?> handleSetPlaybackParameters(PlaybackParameters parameters) {
        return queued(worker.rate(parameters.speed, parameters.pitch));
    }

    @Override protected ListenableFuture<?> handleSeek(int index, long positionMs, int command) {
        return queued(index == 0 ? worker.seek(positionMs == C.TIME_UNSET ? 0 : positionMs) : 0);
    }

    ListenableFuture<?> setSubtitleOffsets(SubtitleOffsets offsets) {
        verifyApplicationThread();
        return queued(worker.setSubtitleOffsets(offsets));
    }

    SubtitleOffsets getSubtitleOffsets() {
        verifyApplicationThread();
        return worker.snapshot().offsets();
    }

    @Override protected ListenableFuture<?> handleStop() {
        worker.close();
        return drained;
    }

    @Override protected ListenableFuture<?> handleRelease() {
        closing = true;
        worker.close();
        return drained;
    }
}
