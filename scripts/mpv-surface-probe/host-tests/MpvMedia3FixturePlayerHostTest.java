package com.fongmi.android.tv.probe;

import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Tracks;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Paths;
import androidx.media3.common.Player;
import java.io.File;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import com.fongmi.android.tv.player.audio.AudioSubtitleCaptureScope;
import com.fongmi.android.tv.player.audio.AudioSubtitlePcmInput;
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
        int opens;
        Lease pendingLease;

        @Override public MpvMedia3PcmFeed.Reader openFixturePcm() {
            opens++;
            Lease give = pendingLease;
            pendingLease = null;
            return give;
        }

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

    private static final class Deferred implements MpvMedia3PcmFeed.Scheduler {
        final ArrayDeque<Runnable> pending = new ArrayDeque<>();
        @Override public boolean post(Runnable task, long delayMs) {
            assertTrue("more than one scheduled capture", pending.isEmpty());
            pending.add(task);
            return true;
        }
        void tick() { if (!pending.isEmpty()) pending.removeFirst().run(); }
    }

    private static final class Lease implements MpvMedia3PcmFeed.Reader {
        final ArrayDeque<MpvPcmReader.Packet> available = new ArrayDeque<>();
        boolean active = true;
        int closed, attempts;
        boolean allowTail, draining;
        long failFinalCheckAt = -1;
        @Override public boolean active() { return active; }
        @Override public MpvPcmReader.Packet poll() { return active ? available.poll() : null; }
        @Override public boolean current(MpvPcmReader.Packet packet) {
            return active && packet != null && (packet.startUs != failFinalCheckAt || ++attempts != 2);
        }
        @Override public MpvPcmReader.Packet pollTail() { return draining ? poll() : null; }
        @Override public boolean beginDrain() { return draining = active && allowTail; }
        @Override public boolean drained() { return active && draining && available.isEmpty(); }
        @Override public boolean tailCurrent(MpvPcmReader.Packet packet) { return active && allowTail; }
        @Override public void close() { active = false; closed++; }
    }

    private static MpvPcmReader.Packet packet(long media, long seek, int track, long at, int epoch) {
        final ByteBuffer bytes = ByteBuffer.allocate(63 + 960);
        bytes.put((byte)1).putLong(media).putLong(media + 100).putLong(seek)
                .putInt(track).putInt(epoch).put((byte)MpvPcmReader.PCM_S16).put((byte)1)
                .putInt(48000).putInt(480).putLong(at).putLong(at + 10000).putInt(960).putShort((short)9217);
        return MpvPcmReader.decode(777, bytes.array());
    }

    @Test public void scopedPcmFollowsAppliedMedia3PlaybackAndHasSeparateBoundedDelivery() throws Exception {
        Port receipts = new Port();
        receipts.media = 14;
        Deferred capture = new Deferred();
        Handler app = new Handler(Looper.getMainLooper());
        MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(app, receipts);
        player.openFixture(new File("synthetic-pcm.mkv"));
        receipts.trackSnapshot = loadTrackFixture("FINGMI593_MPV_TRACK_BEFORE");
        receipts.deliver(15, READY, true, 0, 0, 0, 0, 0, 0);

        HandlerThread output = new HandlerThread("fixture-test-consumer");
        output.start();
        final Looper consumer = output.getLooper();
        shadowOf(consumer).pause();
        final List<MpvFixturePcmSample> seen = new ArrayList<>();
        final List<Boolean> playing = new ArrayList<>();
        player.addListener(new Player.Listener() {
            @Override public void onIsPlayingChanged(boolean value) { playing.add(value); }
        });
        player.play();
        final long play = receipts.pause;
        assertTrue(player.getPlayWhenReady()); // stock optimistic placeholder, not PCM permission.
        assertThrows(IllegalArgumentException.class, () -> player.listenFixturePcm(app, ignored -> { }));
        AtomicInteger retired = new AtomicInteger();
        try {
            MpvMedia3FixturePlayer.PcmSubscription sub = player.subscribePcm(capture, new Handler(consumer), sample -> {
                assertSame(consumer, Looper.myLooper());
                assertNotSame(player.getApplicationLooper(), Looper.myLooper());
                assertTrue(sample.isCurrent());
                assertTrue(sample.packet.samples().isReadOnly());
                seen.add(sample);
            }, retired::incrementAndGet);
            assertThrows(IllegalStateException.class, () -> player.listenFixturePcm(new Handler(consumer), ignored -> { }));
            capture.tick();
            assertEquals(0, receipts.opens);
            receipts.deliver(15, READY, false, 0, 0, 0, play - 1, 0, 0);
            capture.tick();
            assertEquals(0, receipts.opens);

            Lease live = new Lease();
            live.available.add(packet(15, 0, 1, 10_000, 3));
            receipts.pendingLease = live;
            receipts.deliver(15, READY, false, 0, 0, 0, play, 0, 0);
            shadowOf(Looper.getMainLooper()).idle();
            capture.tick();
            shadowOf(consumer).idle();
            assertEquals(1, seen.size());
            assertTrue(seen.get(0).discontinuity);
            assertEquals(9217, seen.get(0).packet.samples().order(java.nio.ByteOrder.BIG_ENDIAN).getShort());
            assertTrue(playing.contains(true));

            // Delay the consumer while the supplier produces more than the app queue can retain.
            for (int i = 2; i <= 12; i++) live.available.add(packet(15, 0, 1, i * 10000L, 3));
            for (int i = 0; i < 6; i++) capture.tick();
            assertEquals(1, seen.size());
            shadowOf(consumer).idle();
            assertEquals(1 + MpvMedia3PcmFeed.MAX_PACKETS, seen.size());
            assertEquals(90_000, seen.get(1).packet.startUs);
            assertTrue(seen.get(1).discontinuity);
            assertFalse(seen.get(2).discontinuity);

            // An older seek receipt must not reopen capture or deliver queued prior samples.
            live.available.add(packet(15, 0, 1, 130_000, 3));
            capture.tick();
            player.seekTo(800);
            long seek = receipts.seek;
            assertEquals(1, live.closed);
            assertFalse(seen.get(0).isCurrent());
            shadowOf(consumer).idle();
            assertEquals(5, seen.size());
            capture.tick();
            receipts.deliver(15, READY, false, 801, seek - 1, 0, play, 0, 0);
            capture.tick();
            assertEquals(1, receipts.opens);
            Lease sought = new Lease();
            sought.available.add(packet(15, seek - 1, 1, 804_000, 4));
            sought.available.add(packet(15, seek, 2, 807_000, 4));
            sought.available.add(packet(15, seek, 1, 810_000, 4));
            receipts.pendingLease = sought;
            receipts.deliver(15, READY, false, 810, seek, 0, play, 0, 0);
            capture.tick(); capture.tick();
            shadowOf(consumer).idle();
            assertEquals(6, seen.size());
            assertEquals(seek, seen.get(5).packet.completedSeek);
            assertEquals(810_000, seen.get(5).packet.startUs);
            assertTrue(seen.get(5).discontinuity);

            sought.available.add(packet(15, seek, 1, 830_000, 4));
            capture.tick();
            player.pause();
            long pause = receipts.pause;
            assertFalse(seen.get(5).isCurrent());
            receipts.deliver(15, READY, true, 830, seek, 0, pause, 0, 0);
            shadowOf(consumer).idle();
            assertEquals(6, seen.size());
            shadowOf(Looper.getMainLooper()).idle();
            assertTrue(playing.contains(false));
            player.play();
            long resume = receipts.pause;
            Lease finalLease = new Lease();
            finalLease.available.add(packet(15, seek, 1, 840_000, 5));
            receipts.pendingLease = finalLease;
            receipts.deliver(15, READY, false, 840, seek, 0, resume, 0, 0);
            capture.tick();
            player.release();
            sub.close();
            capture.tick();
            shadowOf(consumer).idle();
            assertEquals(6, seen.size());
            assertEquals(1, finalLease.closed);
            assertEquals(1, retired.get());
        } finally {
            player.release();
            output.quit();
            output.join(3000);
        }
        assertFalse(output.isAlive());
    }

    @Test public void naturalEofFinishesAfterStockPlayerListenerAndAllBoundedTailPackets() throws Exception {
        final Port receipts = new Port();
        receipts.media = 14;
        final Deferred capture = new Deferred();
        final HandlerThread output = new HandlerThread("fixture-test-tail-consumer");
        output.start();
        shadowOf(output.getLooper()).pause();
        final MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(new Handler(Looper.getMainLooper()), receipts);
        final List<MpvFixturePcmSample.End> ended = new ArrayList<>();
        final List<Long> times = new ArrayList<>();
        final AtomicInteger stateEnded = new AtomicInteger();
        try {
            player.openFixture(new File("synthetic-terminal.mkv"));
            receipts.trackSnapshot = loadTrackFixture("FINGMI593_MPV_TRACK_BEFORE");
            player.addListener(new Player.Listener() {
                @Override public void onPlaybackStateChanged(int state) {
                    if (state == Player.STATE_ENDED) stateEnded.incrementAndGet();
                }
            });
            player.subscribePcm(capture, new Handler(output.getLooper()), sample -> times.add(sample.packet.endUs), event -> {
                assertSame(output.getLooper(), Looper.myLooper());
                assertEquals(1, stateEnded.get());
                assertTrue(event.isCurrent());
                assertEquals(Long.valueOf(event.lastPublishedEndUs), times.get(times.size() - 1));
                ended.add(event);
            }, () -> {});
            final Lease feed = new Lease();
            feed.available.add(packet(15, 0, 1, 10_000, 3));
            receipts.pendingLease = feed;
            receipts.deliver(15, READY, false, 0, 0, 0, 0, 0, 0);
            capture.tick();
            shadowOf(output.getLooper()).idle();
            assertEquals(Arrays.asList(20_000L), times);

            receipts.trackSnapshot = null; // Real libmpv can remove the tracks before its END_FILE event.
            receipts.status = new MpvSurfaceProbe.PlaybackStatus(15, ++receipts.sequence,
                    MpvSurfaceProbe.PlaybackStatus.BUFFERING, false, false, 100, 100, 0, 0, 0, 0, 0, 1);
            receipts.listener.run();
            capture.tick();
            assertFalse(feed.draining);
            assertTrue(capture.pending.isEmpty());
            assertTrue(ended.isEmpty());
            assertEquals(0, feed.closed);

            for (int i = 2; i <= 8; i++) feed.available.add(packet(15, 0, 1, i * 10_000L, 3));
            feed.allowTail = true;
            receipts.status = new MpvSurfaceProbe.PlaybackStatus(15, ++receipts.sequence,
                    MpvSurfaceProbe.PlaybackStatus.ENDED, false, false, 100, 100, 0, 0, 0, 0, 0, 2);
            receipts.listener.run();
            assertEquals(Player.STATE_ENDED, player.getPlaybackState());
            assertEquals(1, stateEnded.get());
            for (int i = 0; i < 8; i++) capture.tick(); // slow consumer: do not discard terminal samples.
            assertEquals(3, feed.available.size());
            assertTrue(ended.isEmpty());
            for (int i = 0; i < 8; i++) {
                shadowOf(output.getLooper()).idle();
                capture.tick();
            }
            assertEquals(Arrays.asList(20_000L, 30_000L, 40_000L, 50_000L, 60_000L, 70_000L, 80_000L, 90_000L), times);
            assertEquals(1, ended.size());
            assertTrue(capture.pending.isEmpty());
            receipts.listener.run();
            capture.tick();
            shadowOf(output.getLooper()).idle();
            assertEquals(1, ended.size());
            player.openFixture(new File("replacement-after-terminal.mkv"));
            assertFalse(ended.get(0).isCurrent());
        } finally {
            player.release();
            output.quit();
            output.join(3000);
        }
        assertFalse(output.isAlive());
    }

    private static Object currentPeriod(Player player) {
        return player.getCurrentTimeline().getUidOfPeriod(player.getCurrentPeriodIndex());
    }

    private static final class SubtitleSink implements AudioSubtitlePcmInput.Sink {
        final List<Long> mediaTimes = new ArrayList<>();
        final List<BooleanSupplier> guards = new ArrayList<>();
        final List<Long> ends = new ArrayList<>();
        @Override public void samples(AudioSubtitlePcmInput.Frame frame, boolean gap, BooleanSupplier current) {
            assertTrue(current.getAsBoolean());
            assertTrue(frame.samples().isReadOnly());
            mediaTimes.add(frame.endUs);
            guards.add(current);
        }
        @Override public void finish(AudioSubtitlePcmInput.Terminal end) {
            assertTrue(end.isCurrent());
            ends.add(end.lastSourceEndUs);
            guards.add(end::isCurrent);
        }
    }

    @Test public void appAudioScopeRejectsLateModePeriodAndSamePeriodOldToken() throws Exception {
        final Port receipts = new Port();
        receipts.media = 14;
        final MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(new Handler(Looper.getMainLooper()), receipts);
        final AudioSubtitleCaptureScope scope = new AudioSubtitleCaptureScope();
        final AudioSubtitleCaptureScope.Mode pcm = AudioSubtitleCaptureScope.Mode.PCM;
        final SubtitleSink sink = new SubtitleSink();
        try {
            player.openFixture(new File("first-caption-period.mkv"));
            final Object first = currentPeriod(player);
            final AudioSubtitleCaptureScope.Capture token = scope.open(first, AudioSubtitleCaptureScope.Mode.PENDING);
            final MpvSubtitlePcmBinding bridge = new MpvSubtitlePcmBinding(
                    new AudioSubtitlePcmInput(scope, token, first, 15, 7, 1, sink));
            assertFalse(bridge.offer(new MpvFixturePcmSample(packet(15, 7, 1, 50_000, 4), true, () -> true), first, pcm));
            assertTrue(scope.observe(token, first, pcm));
            assertTrue(bridge.offer(new MpvFixturePcmSample(packet(15, 7, 1, 60_000, 4), true, () -> true), first, pcm));
            for (AudioSubtitleCaptureScope.Mode mode : Arrays.asList(AudioSubtitleCaptureScope.Mode.PASSTHROUGH,
                    AudioSubtitleCaptureScope.Mode.TUNNELING, AudioSubtitleCaptureScope.Mode.NATIVE_UNAVAILABLE,
                    AudioSubtitleCaptureScope.Mode.UNSUPPORTED, AudioSubtitleCaptureScope.Mode.ERROR)) {
                assertTrue(scope.observe(token, first, mode));
                assertFalse(sink.guards.get(0).getAsBoolean());
                assertFalse(bridge.offer(new MpvFixturePcmSample(packet(15, 7, 1, 90_000, 4), false, () -> true), first, pcm));
            }
            assertTrue(scope.observe(token, first, pcm));
            assertFalse(sink.guards.get(0).getAsBoolean()); // PCM -> error -> PCM never revives queued work.
            assertTrue(bridge.offer(new MpvFixturePcmSample(packet(15, 7, 1, 70_000, 4), false, () -> true), first, pcm));
            final AudioSubtitleCaptureScope.Drain drain = scope.requestDrain(token, first, pcm);
            assertNotNull(drain);
            final MpvFixturePcmSample.End matching = new MpvFixturePcmSample.End(15, 115, 7, 1, 4,
                    80_000, () -> true);
            assertTrue(scope.observe(token, first, AudioSubtitleCaptureScope.Mode.TUNNELING));
            assertTrue(scope.observe(token, first, pcm));
            assertFalse(bridge.finish(drain, matching, first, pcm));
            player.openFixture(new File("replacement-caption-period.mkv"));
            final Object replacement = currentPeriod(player);
            assertNotEquals(first, replacement);
            assertFalse(bridge.finish(drain, matching, replacement, pcm));
            assertTrue(scope.revoke(token));
            final AudioSubtitleCaptureScope.Capture newToken = scope.open(first, pcm); // deliberate UID reuse.
            assertNotSame(token, newToken);
            assertFalse(bridge.finish(drain, matching, first, pcm));
            assertFalse(sink.guards.get(1).getAsBoolean());
            assertTrue(sink.ends.isEmpty());
        } finally {
            player.release();
        }
    }

    @Test public void localAppSubtitleSinkReceivesOnlyVerifiedTailAndNeverDuplicateFinish() throws Exception {
        final Port receipts = new Port();
        receipts.media = 14;
        final MpvMedia3FixturePlayer player = new MpvMedia3FixturePlayer(new Handler(Looper.getMainLooper()), receipts);
        final AudioSubtitleCaptureScope scope = new AudioSubtitleCaptureScope();
        final AudioSubtitleCaptureScope.Mode pcm = AudioSubtitleCaptureScope.Mode.PCM;
        final SubtitleSink sink = new SubtitleSink();
        try {
            player.openFixture(new File("local-caption-finish-period.mkv"));
            final Object period = currentPeriod(player);
            final AudioSubtitleCaptureScope.Capture token = scope.open(period, pcm);
            final MpvSubtitlePcmBinding bridge = new MpvSubtitlePcmBinding(
                    new AudioSubtitlePcmInput(scope, token, period, 15, 9, 1, sink));
            assertFalse(bridge.offer(new MpvFixturePcmSample(packet(15, 8, 1, 60_000, 4), true, () -> true), period, pcm));
            assertTrue(bridge.offer(new MpvFixturePcmSample(packet(15, 9, 1, 60_000, 4), true, () -> true), period, pcm));
            final AudioSubtitleCaptureScope.Drain drain = scope.requestDrain(token, period, pcm);
            assertNotNull(drain);
            assertNull(scope.requestDrain(token, period, pcm));
            assertFalse(bridge.offer(new MpvFixturePcmSample(packet(15, 9, 1, 70_000, 5), true, () -> true), period, pcm));
            assertFalse(bridge.offer(new MpvFixturePcmSample(packet(15, 9, 1, 70_000, 4), true, () -> false), period, pcm));
            assertTrue(bridge.offer(new MpvFixturePcmSample(packet(15, 9, 1, 70_000, 4), false, () -> true), period, pcm));
            assertFalse(bridge.finish(drain, new MpvFixturePcmSample.End(15, 116, 9, 1, 4, 80_000, () -> true), period, pcm));
            assertFalse(bridge.finish(drain, new MpvFixturePcmSample.End(15, 115, 9, 1, 4, 79_000, () -> true), period, pcm));
            final MpvFixturePcmSample.End exact = new MpvFixturePcmSample.End(15, 115, 9, 1, 4, 80_000, () -> true);
            assertTrue(bridge.finish(drain, exact, period, pcm));
            assertTrue(scope.hasDrain());
            assertFalse(scope.draining());
            assertFalse(bridge.finish(drain, exact, period, pcm));
            assertEquals(Arrays.asList(70_000L, 80_000L), sink.mediaTimes);
            assertEquals(Arrays.asList(80_000L), sink.ends);
            assertTrue(sink.guards.get(2).getAsBoolean());
            assertTrue(scope.revoke(token));
            assertFalse(sink.guards.get(2).getAsBoolean());
        } finally {
            player.release();
        }
    }

    @Test public void finalRevalidationDropDoesNotAdvancePublishedSourceClock() {
        Lease source = new Lease();
        Deferred capture = new Deferred(), output = new Deferred();
        List<MpvFixturePcmSample> samples = new ArrayList<>();
        MpvMedia3PcmFeed feed = new MpvMedia3PcmFeed(capture, output, () -> source, samples::add);
        source.available.add(packet(3, 0, 1, 10_000, 4));
        source.available.add(packet(3, 0, 1, 20_000, 4));
        source.available.add(packet(3, 0, 1, 30_000, 4));
        source.failFinalCheckAt = 20_000;
        feed.update(new MpvMedia3PcmFeed.Scope(3, 0, 1));
        capture.tick(); capture.tick();
        output.tick(); output.tick(); output.tick();
        assertEquals(2, samples.size());
        assertEquals(2, source.attempts);
        assertEquals(30_000, samples.get(1).packet.startUs);
        assertTrue(samples.get(1).discontinuity);
        feed.close();
        assertFalse(samples.get(1).isCurrent());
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
