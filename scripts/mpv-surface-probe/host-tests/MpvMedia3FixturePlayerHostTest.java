package com.fongmi.android.tv.probe;

import android.os.Handler;
import android.os.Looper;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, manifest = Config.NONE)
@LooperMode(LooperMode.Mode.PAUSED)
public final class MpvMedia3FixturePlayerHostTest {
    static final int READY = MpvSurfaceProbe.PlaybackStatus.READY;
    static final int ERROR = MpvSurfaceProbe.PlaybackStatus.ERROR;

    private static final class Port implements MpvMedia3FixturePlayer.Port {
        long media, sequence, token, seek, pause;
        Runnable listener;
        MpvSurfaceProbe.PlaybackStatus status;
        boolean closed;

        @Override public MpvSurfaceProbe.PlaybackStatus snapshot() { return status; }
        @Override public void setListener(Runnable listener) { this.listener = listener; }
        @Override public long load(File file) {
            media++;
            status = state(media, READY, true, 0, 0, 0, 0, 0, 0);
            return media;
        }
        @Override public long seek(long position) { return seek = ++token; }
        @Override public long pause(boolean paused) { return pause = ++token; }
        @Override public void setOutput(Object view) { }
        @Override public void clearOutput(Object view) { }
        @Override public void applyFrame(androidx.media3.common.SimpleBasePlayer.State.Builder builder) { }
        @Override public void close() { closed = true; }
        MpvSurfaceProbe.PlaybackStatus state(long generation, int phase, boolean paused, long position,
                long seek, long rejectSeek, long pause, long rejectPause, int error) {
            return new MpvSurfaceProbe.PlaybackStatus(generation, ++sequence, phase, paused, false,
                    position, 5000, seek, rejectSeek, error, pause, rejectPause);
        }
        void deliver(long generation, int phase, boolean paused, long position, long seek,
                     long rejectSeek, long pause, long rejectPause, int error) {
            status = state(generation, phase, paused, position, seek, rejectSeek, pause, rejectPause, error);
            listener.run();
        }
    }

    private static final class Listener implements Player.Listener {
        final List<Integer> seeks = new ArrayList<>();
        final List<Integer> errors = new ArrayList<>();

        @Override public void onPositionDiscontinuity(Player.PositionInfo before, Player.PositionInfo after, int reason) {
            seeks.add(reason);
        }
        @Override public void onPlayerError(PlaybackException error) { errors.add(error.errorCode); }
    }

    @Test public void latestConfirmedSeekDoesNotDuplicateDiscontinuity() throws Exception {
        Port nativeReceipts = new Port();
        MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(new Handler(Looper.getMainLooper()), nativeReceipts);
        Listener events = new Listener();
        player.addListener(events);
        player.openFixture(new File("synthetic-test-only.mkv"));
        assertTrue(player.getAvailableCommands().contains(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM));
        assertFalse(player.getAvailableCommands().contains(Player.COMMAND_GET_TRACKS));
        player.seekTo(700);
        long old = nativeReceipts.seek;
        player.seekTo(2100);
        long current = nativeReceipts.seek;
        assertNotEquals(old, current);
        assertEquals(Arrays.asList(Player.DISCONTINUITY_REASON_SEEK, Player.DISCONTINUITY_REASON_SEEK), events.seeks);
        nativeReceipts.deliver(nativeReceipts.media - 1, READY, true, 700, current, 0, 0, 0, 0);
        nativeReceipts.deliver(nativeReceipts.media, READY, true, 700, old, 0, 0, 0, 0);
        shadowOf(Looper.getMainLooper()).idle();
        assertEquals(2100, player.getCurrentPosition());
        assertEquals(2, events.seeks.size());
        nativeReceipts.deliver(nativeReceipts.media, READY, true, 2100, current, 0, 0, 0, 0);
        shadowOf(Looper.getMainLooper()).idle();
        assertEquals(2100, player.getCurrentPosition());
        assertEquals(Arrays.asList(Player.DISCONTINUITY_REASON_SEEK, Player.DISCONTINUITY_REASON_SEEK), events.seeks);
        player.release();
        assertTrue(nativeReceipts.closed);
    }

    @Test public void pauseAndReleaseRejectStaleReceiptsAndErrors() throws Exception {
        Port nativeReceipts = new Port();
        MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(new Handler(Looper.getMainLooper()), nativeReceipts);
        Listener events = new Listener();
        player.addListener(events);
        player.openFixture(new File("synthetic-test-only.mkv"));
        player.play();
        long old = nativeReceipts.pause;
        player.pause();
        long current = nativeReceipts.pause;
        nativeReceipts.deliver(nativeReceipts.media, READY, false, 0, 0, 0, old, 0, 0);
        shadowOf(Looper.getMainLooper()).idle();
        assertFalse(player.getPlayWhenReady());
        nativeReceipts.deliver(nativeReceipts.media, READY, true, 0, 0, 0, current, 0, 0);
        assertFalse(player.getPlayWhenReady());
        nativeReceipts.deliver(nativeReceipts.media - 1, ERROR, true, 0, 0, 0, 0, 0, -17);
        assertTrue(events.errors.isEmpty());
        nativeReceipts.deliver(nativeReceipts.media, ERROR, true, 0, 0, 0, 0, 0, -13);
        assertEquals(Arrays.asList(PlaybackException.ERROR_CODE_UNSPECIFIED), events.errors);
        player.openFixture(new File("synthetic-test-second.mkv"));
        nativeReceipts.deliver(nativeReceipts.media, ERROR, true, 0, 0, 0, 0, 0, -17);
        assertEquals(Arrays.asList(PlaybackException.ERROR_CODE_UNSPECIFIED,
                PlaybackException.ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED), events.errors);
        player.openFixture(new File("synthetic-test-third.mkv"));
        player.seekTo(2100);
        player.release();
        nativeReceipts.deliver(nativeReceipts.media, ERROR, true, 0, 0, 0, 0, 0, -17);
        shadowOf(Looper.getMainLooper()).idle();
        assertTrue(nativeReceipts.closed);
        assertEquals(2, events.errors.size());
    }
}
