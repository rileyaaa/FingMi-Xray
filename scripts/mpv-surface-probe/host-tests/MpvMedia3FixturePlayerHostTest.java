package com.fongmi.android.tv.probe;

import android.os.Handler;
import android.os.Looper;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Tracks;
import java.nio.file.Files;
import java.nio.file.Paths;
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
        MpvTrackSnapshot trackSnapshot;
        int selectedType, selectedId;

        @Override public MpvSurfaceProbe.PlaybackStatus snapshot() { return status; }
        @Override public MpvTrackSnapshot tracks() { return trackSnapshot; }
        @Override public boolean selectTrack(long media, int type, int id) {
            if (closed || media != this.media) return false;
            selectedType = type;
            selectedId = id;
            return true;
        }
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
        assertTrue(player.getAvailableCommands().contains(Player.COMMAND_GET_TRACKS));
        assertFalse(player.getAvailableCommands().contains(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS));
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

    @Test public void confirmedNativeTracksNotifyOnceAndNeverCrossMedia() throws Exception {
        Port nativeReceipts = new Port();
        nativeReceipts.media = 14;
        MpvTrackSnapshot initial = loadTrackFixture("FINGMI593_MPV_TRACK_BEFORE");
        MpvTrackSnapshot confirmed = loadTrackFixture("FINGMI593_MPV_TRACK_AFTER");
        assertEquals(15, initial.media);
        assertTrue(confirmed.revision > initial.revision);
        MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(new Handler(Looper.getMainLooper()), nativeReceipts);
        List<Tracks> events = new ArrayList<>();
        player.addListener(new Player.Listener() {
            @Override public void onTracksChanged(Tracks tracks) { events.add(tracks); }
        });
        player.openFixture(new File("synthetic-tracks.mkv"));
        assertTrue(player.getCurrentTracks().isEmpty());
        nativeReceipts.trackSnapshot = initial;
        nativeReceipts.deliver(15, READY, true, 0, 0, 0, 0, 0, 0);
        Tracks initialProjection = player.getCurrentTracks();
        assertEquals(5, initialProjection.getGroups().size());
        assertEquals(1, events.size());
        Tracks.Group oldAudio = find(initialProjection, "mpv:15:2:1");
        Tracks.Group newAudio = find(initialProjection, "mpv:15:2:2");
        Tracks.Group newSub = find(initialProjection, "mpv:15:3:2");
        assertTrue(oldAudio.isTrackSelected(0));
        assertFalse(newAudio.isTrackSelected(0));
        assertFalse(newSub.isTrackSelected(0));
        assertEquals("音軌 日本語", newAudio.getTrackFormat(0).label);
        assertTrue(Arrays.asList("ja", "jpn").contains(newAudio.getTrackFormat(0).language));
        assertEquals(44100, newAudio.getTrackFormat(0).sampleRate);
        assertEquals(MimeTypes.AUDIO_RAW, newAudio.getTrackFormat(0).sampleMimeType);
        assertEquals(MimeTypes.APPLICATION_SUBRIP, newSub.getTrackFormat(0).sampleMimeType);
        assertTrue(player.selectFixtureTrack(newAudio.getMediaTrackGroup()));
        assertEquals(2, nativeReceipts.selectedType);
        assertEquals(2, nativeReceipts.selectedId);
        assertTrue(player.selectFixtureTrack(newSub.getMediaTrackGroup()));
        assertEquals(3, nativeReceipts.selectedType);
        assertEquals(2, nativeReceipts.selectedId);
        assertEquals(1, events.size()); // Queued requests did not fabricate a selection.
        nativeReceipts.trackSnapshot = confirmed;
        nativeReceipts.deliver(15, READY, true, 0, 0, 0, 0, 0, 0);
        assertEquals(2, events.size());
        Tracks.Group selected = find(player.getCurrentTracks(), "mpv:15:2:2");
        assertEquals(newAudio.getMediaTrackGroup(), selected.getMediaTrackGroup());
        assertTrue(selected.isTrackSelected(0));
        assertTrue(find(player.getCurrentTracks(), "mpv:15:3:2").isTrackSelected(0));
        nativeReceipts.trackSnapshot = initial; // Same media, older revision.
        nativeReceipts.deliver(15, READY, true, 0, 0, 0, 0, 0, 0);
        assertEquals(2, events.size());
        assertTrue(find(player.getCurrentTracks(), "mpv:15:2:2").isTrackSelected(0));
        player.openFixture(new File("different-media.mkv"));
        assertTrue(player.getCurrentTracks().isEmpty());
        assertFalse(player.selectFixtureTrack(newAudio.getMediaTrackGroup()));
        nativeReceipts.trackSnapshot = confirmed; // Receipt from the previous file.
        nativeReceipts.deliver(16, READY, true, 0, 0, 0, 0, 0, 0);
        assertTrue(player.getCurrentTracks().isEmpty());
        assertEquals(3, events.size());
        player.release();
    }

    private static Tracks.Group find(Tracks tracks, String id) {
        for (Tracks.Group track : tracks.getGroups()) if (track.getMediaTrackGroup().id.equals(id)) return track;
        throw new AssertionError("missing " + id);
    }

    private static MpvTrackSnapshot loadTrackFixture(String variable) throws Exception {
        String path = System.getenv(variable);
        assertNotNull(path);
        MpvTrackSnapshot snapshot = MpvTrackSnapshot.decode(Files.readAllBytes(Paths.get(path)));
        assertNotNull(snapshot);
        return snapshot;
    }
}
