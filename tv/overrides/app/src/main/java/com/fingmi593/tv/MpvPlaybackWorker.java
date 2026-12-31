package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.video.MpvVideoEqualizer;

import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;
import androidx.media3.common.C;
import androidx.media3.common.MediaChapter;
import java.util.List;
import java.util.ArrayList;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.text.SubtitleOffsets;

import com.fongmi.android.tv.player.media.ConcatenatingUrl;
import com.fongmi.android.tv.probe.MpvTrackSnapshot;
import java.io.IOException;

import java.util.Arrays;
import java.util.Objects;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;

/**
 * One progressive item (or EDL), one output lease, one event pump. The UI consumes
 * immutable snapshots only; do not recycle an instance for a new item or Surface.
 */
final class MpvPlaybackWorker implements AutoCloseable {
    enum Phase { PREPARING, READY, SEEKING, ENDED, TRIMMED, RETIRED, FAILED }
    record Snapshot(Phase phase, MpvOwnedBridge.Clock clock, SubtitleOffsets offsets,
                    MpvTrackSnapshot tracks, long confirmed, boolean loopRewind) {
        Snapshot(Phase phase, MpvOwnedBridge.Clock clock, SubtitleOffsets offsets,
                 MpvTrackSnapshot tracks, long confirmed) {
            this(phase, clock, offsets, tracks, confirmed, false);
        }

        Snapshot rewinding() {
            return new Snapshot(phase, clock, offsets, tracks, confirmed, true);
        }
    }
    private record Rate(float speed, float pitch) { }
    // Producers coalesce under this worker's monitor. take() transfers the entire batch
    // to the playback thread; producers can only mutate the following batch.
    private static final class Changes {
        long seekMs = C.TIME_UNSET, sequence;
        Boolean pause, loop;
        SubtitleOffsets offsets;
        Rate rate;
        Selection choice;
        MpvVideoEqualizer equalizer;
        MpvSubtitleOptions captions;
        Long audioDelayMs;
        Float gain;
    }
    private record Selection(MpvTrackSnapshot from, int audio, int primary, int secondary) { }
    private interface Submit { int start(MpvOwnedBridge player) throws IOException; }

    // Pinned libmpv client.h values. The native poll rejects bad END_FILE receipts.
    private static final int END_FILE = 7, FILE_LOADED = 8, SEEK = 20, PLAYBACK_RESTART = 21,
            PROPERTY_CHANGE = 22;
    private static final long REQUEST = 1L;
    private static final long TIMEOUT_NS = TimeUnit.SECONDS.toNanos(20);
    private static final Changes EMPTY = new Changes();
    private final PlaybackPcmCapture capture;
    record Visible(boolean main, boolean second) { }
    private volatile Visible requestedVisibility, appliedVisibility;
    private volatile long endingMs;
    private volatile Object period;
    private final CountDownLatch released = new CountDownLatch(1);
    private final BooleanSupplier owner;
    private volatile boolean retiring;
    private volatile Snapshot state = new Snapshot(Phase.PREPARING, null, null, null, 0);
    private Changes pending = new Changes();
    private long audioReceipt, requestedAudioMs, subtitleReceipt;
    private long requestedSeekMs, requestedSeekSequence;
    private SubtitleOffsets requestedOffsets;
    private volatile long appliedAudioMs;
    private volatile List<MediaChapter> chapters = List.of();
    private int selectedChapter = -1;
    private long requested;

    /** Bind a fresh, unopened input for this occurrence only. No native URI/file access. */
    interface Resolve { MpvProgressiveInput bind(String uri) throws IOException; }
    interface PrepareResume { MpvProgressiveInput prepare(MpvProgressiveInput input) throws IOException; }

    static MpvOwnedBridge.Edl bindTimeline(String encoded, BooleanSupplier owner, Resolve resolve)
            throws IOException {
        var segments = ConcatenatingUrl.parse(encoded, android.net.Uri::parse);
        if (segments.size() < 2 || segments.size() > MpvOwnedBridge.Edl.MAX_PARTS)
            throw new IllegalArgumentException("Unsupported timeline length");
        long total = 0;
        long[] durations = new long[segments.size()];
        for (int i = 0; i < durations.length; i++) {
            durations[i] = segments.get(i).durationMs;
            if (durations[i] <= 0 || durations[i] > MpvOwnedBridge.Edl.MAX_DURATION_MS - total)
                throw new IllegalArgumentException("Unsupported timeline duration");
            total += durations[i];
        }
        var sources = new MpvProgressiveInput[durations.length];
        for (int i = 0; i < sources.length; i++) {
            if (!owner.getAsBoolean()) throw new IOException("Timeline retired");
            var part = resolve.bind(segments.get(i).uri.toString());
            if (part == null || !part.belongsTo(owner) || !part.maySubmitToNative())
                throw new IOException("Unavailable timeline segment");
            sources[i] = part;
        }
        // The bridge rejects duplicate leases, verifies ownership again at
        // submission and generates private EDL tokens for the native side.
        return new MpvOwnedBridge.Edl(sources, durations, owner);
    }

    static MpvPlaybackWorker prepare(Object surface, MpvProgressiveInput input, long startMs, boolean playWhenReady) {
        return prepare(surface, input, startMs, playWhenReady, MpvDecoderMode.AUTO);
    }

    static MpvPlaybackWorker prepare(Object surface, MpvProgressiveInput input, long startMs,
                                     boolean playWhenReady, MpvDecoderMode mode) {
        return prepare(surface, input, startMs, playWhenReady, mode, MpvAndroidOptions.DEFAULT);
    }

    static MpvPlaybackWorker prepare(Object surface, MpvProgressiveInput input, long startMs,
                                     boolean playWhenReady, MpvDecoderMode mode, MpvAndroidOptions options) {
        return new MpvPlaybackWorker(surface, player -> player.loadAt(input, REQUEST, startMs), input::ownerCurrent, playWhenReady, mode, options, startMs, new PlaybackPcmCapture());
    }

    static MpvPlaybackWorker prepare(Object surface, MpvOwnedBridge.Edl item, long startMs, boolean playWhenReady) {
        return prepare(surface, item, startMs, playWhenReady, MpvDecoderMode.AUTO);
    }

    static MpvPlaybackWorker prepare(Object surface, MpvOwnedBridge.Edl item, long startMs,
                                     boolean playWhenReady, MpvDecoderMode mode) {
        return prepare(surface, item, startMs, playWhenReady, mode, MpvAndroidOptions.DEFAULT);
    }

    static MpvPlaybackWorker prepare(Object surface, MpvOwnedBridge.Edl item, long startMs,
                                     boolean playWhenReady, MpvDecoderMode mode, MpvAndroidOptions options) {
        return new MpvPlaybackWorker(surface, player -> player.loadEdlAt(item, REQUEST, startMs), item::ownerCurrent, playWhenReady, mode, options, startMs, new PlaybackPcmCapture());
    }

    static MpvPlaybackWorker open(Object surface, String encoded, Resolve resolve, PrepareResume resume,
                                  BooleanSupplier owner, long startMs, boolean play, MpvDecoderMode mode, MpvAndroidOptions options,
                                  PlaybackPcmCapture capture) throws IOException {
        if (!owner.getAsBoolean()) throw new IOException("Item retired");
        Submit submit;
        if (ConcatenatingUrl.matches(encoded)) {
            var item = bindTimeline(encoded, owner, resolve);
            submit = player -> player.loadEdlAt(item, REQUEST, startMs);
        } else {
            var input = resolve.bind(encoded);
            if (input == null || !input.belongsTo(owner) || !input.maySubmitToNative())
                throw new IOException("Unavailable input");
            submit = player -> {
                // The app's optional HTTP size probe belongs on this worker, not
                // on the UI or in mpv's seek(0) probe before cancel is registered.
                var source = prepareInput(input, resume, owner);
                return player.loadAt(source, REQUEST, startMs);
            };
        }
        if (!owner.getAsBoolean()) throw new IOException("Item retired");
        return new MpvPlaybackWorker(surface, submit, owner, play, mode, options, startMs, capture);
    }

    /** Prove HTTP byte seeking before the native stream freezes its capability.
     * Fresh playback needs this too: subtitle changes and style reloads can
     * re-read earlier packets even when the viewer never explicitly seeks.
     * The optional probe stays on this worker and under the original owner.
     * Refusal keeps sequential input; it never invents a seekable length.
     */
    static MpvProgressiveInput prepareInput(MpvProgressiveInput initial, PrepareResume prepare,
                                             BooleanSupplier owner) throws IOException {
        if (!owner.getAsBoolean() || initial == null || !initial.belongsTo(owner)
                || !initial.maySubmitToNative()) throw new IOException("Unavailable input");
        var source = initial.declaredSeekable() ? initial : prepare.prepare(initial);
        if (!owner.getAsBoolean() || source == null || !source.belongsTo(owner)
                || !source.maySubmitToNative()) throw new IOException("Unavailable input");
        return source;
    }

    private MpvPlaybackWorker(Object surface, Submit submit, BooleanSupplier owner, boolean playWhenReady,
                              MpvDecoderMode mode, MpvAndroidOptions options, long startMs,
                              PlaybackPcmCapture capture) {
        this.capture = Objects.requireNonNull(capture);
        Objects.requireNonNull(surface);
        this.owner = Objects.requireNonNull(owner);
        Objects.requireNonNull(mode);
        Objects.requireNonNull(options);
        Thread pump = new Thread(() -> run(surface, submit, playWhenReady, mode, options, startMs), "FingMi-MPV");
        pump.start();
    }

    private boolean current() {
        if (retiring) return false;
        try {
            if (owner.getAsBoolean()) return !retiring;
        } catch (RuntimeException unavailable) {
            // A released source/session may no longer answer an ownership query.
        }
        retiring = true;
        return false;
    }

    Snapshot snapshot() {
        var value = state;
        return current() ? value : new Snapshot(Phase.RETIRED, null, null, null, 0);
    }

    List<MediaChapter> chapters() {
        return controllable() ? chapters : List.of();
    }

    synchronized long selectChapter(MediaChapter target) {
        var current = chapters();
        if (target == null || target.index >= current.size() || !current.get(target.index).sameEntry(target)) return 0;
        // Media3 requests millisecond seeks. Round up rather than landing on the preceding chapter.
        return seek((target.timeUs + 999L) / 1000L);
    }

    private void markChapter(long positionMs) {
        int lo = 0, hi = chapters.size();
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if ((chapters.get(mid).timeUs + 999L) / 1000L <= positionMs) lo = mid + 1;
            else hi = mid;
        }
        int selected = lo - 1;
        if (selected == selectedChapter) return;
        var next = new ArrayList<>(chapters);
        if (selectedChapter >= 0) next.set(selectedChapter, next.get(selectedChapter).withSelection(false));
        if (selected >= 0) next.set(selected, next.get(selected).withSelection(true));
        selectedChapter = selected;
        chapters = java.util.Collections.unmodifiableList(next);
    }

    private boolean controllable() {
        return current() && (state.phase == Phase.READY || state.phase == Phase.SEEKING);
    }

    // A positive receipt means queued, not completed. A later confirmed snapshot
    // settles superseded requests too. Only commands in this lease can issue receipts.
    synchronized long pause(boolean value) {
        if (requested == Long.MAX_VALUE || !controllable()) return 0;
        pending.pause = value;
        pending.sequence = ++requested;
        return requested;
    }

    void visibility(boolean main, boolean second) {
        requestedVisibility = new Visible(main, second);
    }

    Visible appliedVisibility() { return controllable() ? appliedVisibility : null; }

    void ending(long ms) { endingMs = Math.max(0, ms); }

    long window(long durationMs) {
        long trim = endingMs;
        return durationMs > trim && trim > 0 ? durationMs - trim : durationMs;
    }

    private long playerTarget(MpvOwnedBridge.Clock clock, long target) {
        if (clock == null || !clock.seekable()) return C.TIME_UNSET;
        if (target == C.TIME_UNSET) target = 0;
        if (target < 0 || target >= (1L << 42)) return C.TIME_UNSET;
        long duration = window(clock.durationMs());
        // Media3 can clamp a Forward key to exactly duration. MPV accepts
        // positions strictly before the end; never weaken the native check.
        if (duration == C.TIME_UNSET) return target;
        return duration <= 0 ? C.TIME_UNSET : Math.min(target, duration - 1);
    }

    long replayFromEnd(MpvOwnedBridge.Clock last, long target) {
        var phase = snapshot().phase;
        return phase == Phase.ENDED || phase == Phase.TRIMMED
                ? playerTarget(last, target) : C.TIME_UNSET;
    }

    synchronized long seekFromPlayer(long target) {
        long value = playerTarget(state.clock, target);
        return value == C.TIME_UNSET ? 0 : seek(value);
    }

    synchronized long seek(long positionMs) {
        if (requested == Long.MAX_VALUE || !controllable()) return 0;
        var info = state.clock;
        if (positionMs < 0 || positionMs >= (1L << 42) || info == null || !info.seekable() ||
                (info.durationMs() != C.TIME_UNSET && positionMs >= window(info.durationMs()))) return 0;
        requestedSeekMs = pending.seekMs = positionMs;
        requestedSeekSequence = pending.sequence = ++requested;
        return requested;
    }

    /** Capture intent for a replacement output only. Never report a queued seek as
     * a decoded position or complete the old player's outstanding receipt. */
    synchronized long resumePositionMs() {
        Snapshot visible = snapshot();
        if (visible.phase != Phase.READY && visible.phase != Phase.SEEKING) return C.TIME_UNSET;
        if (visible.confirmed < requestedSeekSequence)
            return playerTarget(visible.clock, requestedSeekMs);
        // During a native repeat the last decoded clock still points at the end.
        // Restore the start on a replacement output, unless the user sought elsewhere.
        if (visible.loopRewind) return playerTarget(visible.clock, 0);
        if (visible.phase == Phase.SEEKING || visible.clock == null) return C.TIME_UNSET;
        return playerTarget(visible.clock, visible.clock.positionMs());
    }

    synchronized long loop(boolean enabled) {
        if (requested == Long.MAX_VALUE || !controllable()) return 0;
        pending.loop = enabled;
        return pending.sequence = ++requested;
    }

    private volatile float appliedGain = 1f;
    float appliedGain() { return appliedGain; }

    synchronized long gain(float value) {
        if (requested == Long.MAX_VALUE || !controllable() || !(value >= 0f && value <= 1f)) return 0;
        pending.gain = value;
        pending.sequence = ++requested;
        return requested;
    }

    synchronized long setAudioOffsetMs(long value) {
        if (requested == Long.MAX_VALUE || !controllable() || value < -10000 || value > 10000) return 0;
        requestedAudioMs = value;
        audioReceipt = ++requested;
        pending.audioDelayMs = value;
        pending.sequence = audioReceipt;
        return audioReceipt;
    }

    synchronized long audioOffsetMs() {
        // Relative remote-control steps may arrive before the previous update is rendered.
        return state.confirmed < audioReceipt && controllable() ? requestedAudioMs : appliedAudioMs;
    }

    static boolean validOffsets(SubtitleOffsets values) {
        return values != null && values.primaryMs >= -300_000 && values.primaryMs <= 300_000 &&
                values.secondaryMs >= -300_000 && values.secondaryMs <= 300_000;
    }

    synchronized long setSubtitleOffsets(SubtitleOffsets values) {
        if (requested == Long.MAX_VALUE || !controllable() || !validOffsets(values)) return 0;
        requestedOffsets = pending.offsets = values;
        subtitleReceipt = pending.sequence = ++requested;
        return subtitleReceipt;
    }

    /** The TV panel reads both sliders synchronously, even when only one changed.
     * Keep that pair coherent until this worker confirms it; the renderer and
     * completion receipts must continue to use the actual native snapshot. */
    synchronized SubtitleOffsets subtitleOffsets() {
        Snapshot visible = snapshot();
        if ((visible.phase == Phase.READY || visible.phase == Phase.SEEKING) &&
                visible.confirmed < subtitleReceipt) return requestedOffsets;
        return visible.offsets;
    }

    /** One application-generated, plain text document; no arbitrary MPV commands. */
    static final class Sidecar {
        final int token;
        private final byte[] webvtt;
        private long receipt;
        private volatile boolean installed;

        Sidecar(int token, androidx.media3.common.text.SubtitleContent content) throws IOException {
            if (token <= 0 || content == null || content.state != androidx.media3.common.text.SubtitleContent.State.COMPLETE
                    || content.entries.isEmpty() || content.entries.size() > 20_000)
                throw new IOException("Unavailable subtitle document");
            var text = new java.io.StringWriter();
            var writer = new androidx.media3.common.text.WebvttWriter(text);
            long previous = -1;
            for (var cue : content.entries) {
                if (cue.image || cue.startTimeUs < previous || cue.endTimeUs >= (1L << 42) * 1000 ||
                        cue.text.length() > 65_536) throw new IOException("Unsupported subtitle cue");
                writer.writeCue(cue.startTimeUs, cue.endTimeUs, cue.text);
                previous = cue.startTimeUs;
                if (text.getBuffer().length() > 2 * 1024 * 1024) throw new IOException("Too many subtitle characters");
            }
            webvtt = text.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
            if (webvtt.length > 2 * 1024 * 1024) throw new IOException("Subtitle bytes exceed capacity");
            this.token = token;
        }

        String tag() { return "fm593-vtt:" + token; }
        boolean installed() { return installed; }
    }

    private Sidecar sidecar;
    private int nextToken, sidecarBytes;
    synchronized long addSidecar(Sidecar next) {
        if (!controllable() || sidecar != null || requested == Long.MAX_VALUE || next == null ||
                next.token <= nextToken || next.receipt != 0 || state.tracks == null ||
                state.tracks.tracks.size() >= 48 || next.webvtt.length > 8 * 1024 * 1024 - sidecarBytes) return 0;
        sidecar = next;
        nextToken = next.token;
        sidecarBytes += next.webvtt.length;
        next.receipt = ++requested;
        pending.sequence = requested;
        return requested;
    }

    private synchronized Sidecar takeSidecar(long through) {
        var next = sidecar;
        if (next == null || next.receipt > through) return null;
        sidecar = null;
        return next;
    }

    private record Origins(MpvTrackSnapshot source, int[] pairs) { }
    private volatile Origins origins;
    int origin(MpvTrackSnapshot source, int key) {
        var active = origins;
        if (source == null || active == null || active.source != source || active.pairs == null ||
                source != state.tracks || !controllable()) return -1;
        for (int i = 0; i < active.pairs.length; i += 2)
            if (active.pairs[i] == key) return active.pairs[i + 1];
        return -1;
    }

    record Text(MpvTrackSnapshot source, MpvOpenSession.Line primary, MpvOpenSession.Line secondary) { }
    private volatile Text text;
    private volatile boolean sampleText;
    void sampleText(boolean value) {
        sampleText = value;
        if (!value) text = null;
    }

    Text text() {
        Text active = text;
        return sampleText && active != null && active.source == state.tracks && current() && state.phase == Phase.READY
                ? active : null;
    }

    private void sample(MpvOpenSession session, MpvOwnedBridge.RenderTicket ticket, MpvTrackSnapshot source) {
        if (!sampleText || source == null) { text = null; return; }
        int primary = 0, secondary = 0;
        for (var row : source.tracks) {
            if (row.type != MpvTrackSnapshot.SUBTITLE) continue;
            if ((row.flags & 1) != 0) primary = row.id;
            if ((row.flags & 8) != 0) secondary = row.id;
        }
        var first = session.subtitleLine(ticket, primary, false);
        var second = session.subtitleLine(ticket, secondary, true);
        text = sampleText ? new Text(source, first, second) : null;
    }

    static final class Filter {
        final int[] values;
        final boolean video;
        private volatile boolean applied;

        Filter(boolean video, int[] values) {
            this.video = video;
            this.values = values.clone();
        }

        boolean accepted() { return applied; }
    }

    // Coalesce rapid previews separately. A superseded request cannot borrow the next receipt.
    private Filter audioFilter, videoFilter;
    synchronized long filter(Filter next) {
        if (!controllable() || requested == Long.MAX_VALUE) return 0;
        if (next.video) videoFilter = next;
        else audioFilter = next;
        pending.sequence = ++requested;
        return requested;
    }

    private synchronized Filter takeFilter(boolean video) {
        Filter next = video ? videoFilter : audioFilter;
        if (video) videoFilter = null;
        else audioFilter = null;
        return next;
    }

    private volatile MpvSubtitleOptions appliedCaptions;

    synchronized long subtitleOptions(MpvSubtitleOptions value) {
        if (requested == Long.MAX_VALUE || value == null || !controllable()) return 0;
        pending.captions = value;
        pending.sequence = ++requested;
        return requested;
    }

    MpvSubtitleOptions appliedCaptions() { return controllable() ? appliedCaptions : null; }

    private volatile MpvVideoEqualizer appliedEqualizer;

    synchronized long videoEqualizer(MpvVideoEqualizer value) {
        if (requested == Long.MAX_VALUE || value == null || !controllable()) return 0;
        pending.equalizer = value;
        pending.sequence = ++requested;
        return requested;
    }

    MpvVideoEqualizer appliedEqualizer() { return controllable() ? appliedEqualizer : null; }

    synchronized long rate(float speed, float pitch) {
        if (requested == Long.MAX_VALUE || !controllable() || !MpvOwnedBridge.validRate(speed, pitch)) return 0;
        pending.rate = new Rate(speed, pitch);
        pending.sequence = ++requested;
        return requested;
    }

    // PlayerManager.setPrimaryTrack supplies an empty text override when the
    // viewer turns off only the primary. A disabled text type mutes both instead.
    long selectPrimary(MpvTrackSnapshot from, int audio, int primary, boolean disabled) {
        if (from == null) return 0;
        int secondary = 0;
        for (var item : from.tracks)
            if (item.type == MpvTrackSnapshot.SUBTITLE && (item.flags & 8) != 0) secondary = item.id;
        if (disabled) return select(from, audio, 0, 0);
        if (primary == 0 || primary == secondary) return select(from, audio, secondary, 0);
        return select(from, audio, primary, secondary);
    }

    synchronized long select(MpvTrackSnapshot from, int audio, int primary, int secondary) {
        if (requested == Long.MAX_VALUE || !controllable() || from == null || from != state.tracks ||
                audio < 0 || primary < 0 || secondary < 0 || primary != 0 && primary == secondary) return 0;
        boolean audioMatch = audio == 0, mainMatch = primary == 0, secondMatch = secondary == 0;
        for (var item : from.tracks) {
            if (item.type == MpvTrackSnapshot.AUDIO) {
                if (audio == 0 && (item.flags & 1) != 0) return 0;
                if (item.id == audio) audioMatch = true;
            } else if (item.type == MpvTrackSnapshot.SUBTITLE) {
                if (item.id == primary) mainMatch = true;
                if (item.id == secondary) secondMatch = true;
            }
        }
        if (!audioMatch || !mainMatch || !secondMatch) return 0;
        pending.choice = new Selection(from, audio, primary, secondary);
        pending.sequence = ++requested;
        return requested;
    }

    private synchronized Changes take() {
        if (pending.sequence == 0) return EMPTY;
        var commands = pending;
        pending = new Changes();
        return commands;
    }

    /** Nonblocking. The owner retains the output and borrowed assets until released. */
    @Override public void close() { retiring = true; }

    PlaybackPcmCapture capture() { return capture; }
    void bindPeriod(Object periodUid) { period = Objects.requireNonNull(periodUid); }

    boolean released() { return released.getCount() == 0; }

    boolean awaitRelease(long timeout, TimeUnit unit) throws InterruptedException {
        return released.await(timeout, unit);
    }

    private void run(Object surface, Submit submit, boolean playWhenReady, MpvDecoderMode mode, MpvAndroidOptions options, long startMs) {
        Phase result = Phase.FAILED;
        try {
            if (!current()) return;
            try (var session = MpvOpenSession.open(surface, !playWhenReady, mode, options)) {
                if (!current()) return;
                if (submit.start(session.player()) >= 0) {
                    session.seekStart(startMs);
                    result = play(session, playWhenReady);
                }
            }
        } catch (IOException | RuntimeException | LinkageError failed) {
            result = Phase.FAILED;
        } finally {
            if (!current()) result = Phase.RETIRED;
            text = null;
            origins = null;
            if (result != Phase.ENDED) capture.changeOutput(PlaybackPcmCapture.Status.PENDING);
            state = new Snapshot(result, null, null, null, 0);
            chapters = List.of();
            released.countDown();
        }
    }

    private static boolean applySubtitleOffsetChange(MpvOpenSession session, MpvOwnedBridge.RenderTicket ticket, SubtitleOffsets value) {
        if (session.setSubtitleOffsets(ticket, value)) return true;
        // Timing is optional. Keep playing only if this same render ticket still has readable timing.
        var owner = session.player();
        return owner.current(ticket) && session.getSubtitleOffsets(ticket) != null && owner.current(ticket);
    }

    private Phase play(MpvOpenSession session, boolean started) {
        var player = session.player();
        MpvOwnedBridge.RenderTicket ticket = null;
        boolean loaded = false, decoded = false, tracksDirty = true, looping = false;
        MpvTrackSnapshot tracks = null;
        byte[] lastTracks = null;
        boolean seeking = false, sawSeek = false, restarted = false;
        long confirmed = 0, seekReceipt = 0;
        Visible attempted = null;
        long since = System.nanoTime(), sampled = since, sampledText = 0;
        while (current()) {
            int event = player.pollPlaybackEvent(REQUEST, 20);
            if (!current()) break;
            if (event < 0) return Phase.FAILED;
            // A short item can have reached the output and retired the demux lease
            // before the worker obtains a clock. Never publish a fabricated ticket.
            if (event == END_FILE) {
                if (!decoded || !started) return Phase.FAILED;
                // pollPlaybackEvent already matched entry, reason and native result.
                session.feedAudio(ticket, tracks, capture, period, this::current, true);
                return Phase.ENDED;
            }
            if (event == FILE_LOADED) loaded = true;
            if (event == PROPERTY_CHANGE || event == FILE_LOADED || event == PLAYBACK_RESTART) tracksDirty = true;
            if (event == PLAYBACK_RESTART && loaded) decoded = true;
            if (event == SEEK && !seeking && ticket != null && looping) {
                // MPV's natural file loop issues its own seek. The same native entry
                // continues, but the PCM timeline and decoded caption sample do not.
                // Mark just the handoff. Do not publish a new position or a seek receipt
                // until PLAYBACK_RESTART supplies a clock for the same occurrence.
                state = state.rewinding();
                session.resetAudio(capture);
                session.seekStart(0);
                text = null;
                seeking = true;
                seekReceipt = 0;
                since = System.nanoTime();
                restarted = false;
            }
            if (event == SEEK && seeking) sawSeek = true;
            if (event == PLAYBACK_RESTART && (!seeking || sawSeek)) restarted = true;
            long now = System.nanoTime();
            if (ticket == null || seeking) {
                if (now - since >= TIMEOUT_NS) return Phase.FAILED;
                // Accept only an actual PLAYBACK_RESTART, not the command reply.
                if (!restarted) continue;
                var rendered = player.renderTicket(REQUEST);
                var clock = player.clock(rendered);
                if (clock == null) continue;
                if (ticket != null && ticket.entry != rendered.entry) return Phase.FAILED;
                if (ticket == null) chapters = session.chapters(rendered);
                markChapter(clock.positionMs());
                ticket = rendered;
                if (seeking && seekReceipt > 0) confirmed = seekReceipt;
                seeking = sawSeek = restarted = false;
                var bytes = player.embeddedTracks(ticket);
                if (!Arrays.equals(bytes, lastTracks)) {
                    tracks = MpvTrackSnapshot.decodeDual(bytes);
                    origins = tracks == null ? null : new Origins(tracks, session.trackOrigins(ticket));
                    lastTracks = bytes;
                }
                tracksDirty = false;
                state = new Snapshot(Phase.READY, clock, session.getSubtitleOffsets(ticket), tracks, confirmed);
                sampled = now;
            }
            Changes change = take();
            if (!current()) break;
            if (change.seekMs != C.TIME_UNSET || change.choice != null || change.pause != null || change.rate != null)
                session.resetAudio(capture);
            if (change.offsets != null && !applySubtitleOffsetChange(session, ticket, change.offsets)) return Phase.FAILED;
            if (Boolean.TRUE.equals(change.pause) && !player.pause(ticket, true)) return Phase.FAILED;
            if (change.rate != null && !player.rate(ticket, change.rate.speed, change.rate.pitch)) return Phase.FAILED;
            if (change.loop != null) {
                boolean enabled = change.loop && state.clock.seekable() && state.clock.durationMs() > 0;
                if (enabled != looping && !session.loop(ticket, enabled)) return Phase.FAILED;
                looping = enabled;
            }
            if (change.gain != null) {
                if (!session.setGain(ticket, change.gain)) return Phase.FAILED;
                appliedGain = change.gain;
            }
            // Unsupported output adjustments must not stop an otherwise playable item.
            if (change.audioDelayMs != null && session.setAudioOffsetMs(ticket, change.audioDelayMs))
                appliedAudioMs = change.audioDelayMs;
            if (change.captions != null && session.subtitleOptions(ticket, change.captions))
                appliedCaptions = change.captions;
            if (change.equalizer != null) appliedEqualizer = session.videoEqualizer(ticket, change.equalizer)
                    ? change.equalizer : null;
            if (change != EMPTY) {
                Filter audio = takeFilter(false), video = takeFilter(true);
                if (audio != null) audio.applied = session.playbackFilter(ticket, false, audio.values);
                if (video != null) video.applied = session.playbackFilter(ticket, true, video.values);
            }
            if (change.choice != null) {
                var choice = change.choice;
                if (choice.from == tracks && Arrays.equals(lastTracks, player.embeddedTracks(ticket))) {
                    // Do not replace a working item if its live track list changed. Always
                    // report the actual readback rather than the requested flags.
                    player.select(ticket, choice.audio, choice.primary, choice.secondary);
                }
                tracksDirty = true;
            }
            if (change != EMPTY) {
                var document = takeSidecar(change.sequence);
                if (document != null) {
                    document.installed = tracks != null && tracks.tracks.size() < 48 &&
                            session.sidecar(ticket, document.token, document.webvtt);
                    tracksDirty = true;
                }
            }
            var requested = requestedVisibility;
            if (requested != null && (requested != attempted || change.choice != null)) {
                attempted = requested;
                appliedVisibility = session.visibility(ticket, requested.main, requested.second) ? requested : null;
            }
            if (change.seekMs != C.TIME_UNSET) {
                if (!player.seek(ticket, change.seekMs)) return Phase.FAILED;
                session.seekStart(change.seekMs);
                // A combined seek + play starts only once the seek's restart has arrived.
                seekReceipt = change.sequence;
                if (Boolean.FALSE.equals(change.pause)) {
                    seekReceipt = 0;
                    synchronized (this) {
                        if (pending.pause == null) {
                            pending.pause = false;
                            pending.sequence = Math.max(change.sequence, pending.sequence);
                        }
                    }
                }
                seeking = true;
                sawSeek = restarted = false;
                since = now;
                state = new Snapshot(Phase.SEEKING, state.clock, state.offsets, tracks, confirmed);
            } else if (tracksDirty || change != EMPTY || now - sampled >= (endingMs > 0 ? 40_000_000L : 200_000_000L)) {
                if (Boolean.FALSE.equals(change.pause)) {
                    if (!player.pause(ticket, false)) return Phase.FAILED;
                    started = true;
                }
                if (change != EMPTY) confirmed = change.sequence;
                var clock = player.clock(ticket);
                if (tracksDirty) {
                    var bytes = player.embeddedTracks(ticket);
                    if (!Arrays.equals(bytes, lastTracks)) {
                        tracks = MpvTrackSnapshot.decodeDual(bytes);
                        origins = tracks == null ? null : new Origins(tracks, session.trackOrigins(ticket));
                        lastTracks = bytes;
                    }
                    tracksDirty = false;
                }
                if (clock != null) {
                    markChapter(clock.positionMs());
                    state = new Snapshot(Phase.READY, clock, session.getSubtitleOffsets(ticket), tracks, confirmed);
                }
                sampled = now;
            }
            if (seeking || !sampleText) text = null;
            else if (text == null || text.source() != tracks || now - sampledText >= 40_000_000L) {
                sample(session, ticket, tracks);
                sampledText = now;
            }
            if (!seeking && !state.clock.paused()) {
                long duration = state.clock.durationMs();
                long end = window(duration);
                // A user-selected ending is not a native EOF receipt. Never trim
                // live/unknown-duration media or turn a paused preview into EOF.
                if (end > 0 && end < duration && state.clock.seekable() && state.clock.positionMs() >= end) {
                    if (!looping) return Phase.TRIMMED;
                    // A configured ending precedes native EOF. Rewind via the same
                    // confirmed seek path without replacing an incoming user seek.
                    synchronized (this) {
                        if (pending.seekMs == C.TIME_UNSET && !Boolean.TRUE.equals(pending.pause) &&
                                !Boolean.FALSE.equals(pending.loop) && seek(0) == 0) return Phase.TRIMMED;
                    }
                    continue;
                }
                if (period != null) session.feedAudio(ticket, tracks, capture, period, this::current, false);
            }
        }
        return Phase.RETIRED;
    }
}
