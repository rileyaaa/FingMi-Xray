package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.video.MpvVideoEqualizer;

import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;
import android.os.Handler;
import android.os.Looper;
import android.view.Surface;

import androidx.media3.common.C;
import androidx.media3.common.MediaChapter;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.PlaybackParameters;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.text.SubtitleSelectionState;

import com.fongmi.android.tv.probe.MpvTrackSnapshot;

import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.ListenableFutureTask;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.concurrent.atomic.AtomicLong;
import java.util.Collections;
import java.util.Objects;
import java.util.function.Supplier;
import java.util.function.BooleanSupplier;
import java.io.IOException;

/**
 * A single prepared open-media item on a fixed, caller-owned output. A replacement
 * needs a new bound input, item and worker. This layer never interprets an App URI.
 */
final class MpvItemPlayer extends SimpleBasePlayer implements MediaChapter.Provider {
    private record Pending(long sequence, ListenableFutureTask<Void> operation) { }
    private record AudioOffsetCompletion(long sequence, Runnable changed) { }
    private record OffsetCompletion(long sequence, Runnable changed) { }
    private static final AtomicLong NEXT_ITEM = new AtomicLong();
    private final long trackNamespace = NEXT_ITEM.incrementAndGet();
    private final MediaItem media;
    private final Object identity;
    private final Handler ui;
    private final MpvPlaybackWorker worker;
    private final ArrayDeque<Pending> waiting = new ArrayDeque<>();
    private final Runnable update = this::refresh;
    private final boolean initialPlay;
    private final ListenableFutureTask<Void> drained = task();
    private final PlaybackException failure = new PlaybackException(
            "MPV item playback failed", null, PlaybackException.ERROR_CODE_UNSPECIFIED);
    private boolean closing;
    private AudioOffsetCompletion audioOffsetCompletion;
    private OffsetCompletion subtitleOffsetCompletion;
    private long firstSubtitleOffsetSequence;
    private MpvOwnedBridge.Clock lastClock;
    private Catalog displayed;
    private MpvTvCaptions captionOwner;
    private int defaultAudio = -1, defaultPrimary = -1;
    private long promotionReceipt;
    private TrackSelectionOverride promotion;

    // TrackGroup identity is item-local. Format IDs remain stable across restarts
    // for the TV application's saved track signatures.
    private final class Catalog {
        final MpvTrackSnapshot source;
        final Tracks tracks;
        final SubtitleSelectionState captions;
        final TrackSelectionParameters parameters;
        final HashMap<TrackGroup, MpvTrackSnapshot.Track> choices = new HashMap<>();
        int audio, primary, secondary;

        Catalog(MpvTrackSnapshot source, long confirmed) {
            this.source = source;
            var groups = new ArrayList<Tracks.Group>();
            var subtitles = new ArrayList<TrackSelectionOverride>();
            var selected = TrackSelectionParameters.DEFAULT.buildUpon();
            TrackSelectionOverride main = null, second = null;
            for (var t : source.tracks) {
                boolean isAudio = t.type == MpvTrackSnapshot.AUDIO;
                boolean isText = t.type == MpvTrackSnapshot.SUBTITLE;
                String id = t.type + ":" + t.id;
                String mime = codec(t);
                String fallback = isText ? "text/x-unknown" : isAudio ? "audio/x-unknown" : "video/x-unknown";
                var format = new Format.Builder().setId(id).setSampleMimeType(mime == null ? fallback : mime)
                        .setSelectionFlags(((t.flags & 2) != 0 ? C.SELECTION_FLAG_DEFAULT : 0)
                                | ((t.flags & 4) != 0 ? C.SELECTION_FLAG_FORCED : 0));
                if (!t.language.isEmpty()) format.setLanguage(t.language);
                if (!t.title.isEmpty()) format.setLabel(t.title);
                if ("fm593-vtt".equals(t.codec)) {
                    var config = captionOwner == null ? null : captionOwner.configuration(t.title);
                    if (config == null) continue; // Never surface the native marker or a foreign sidecar.
                    format = MpvTvCaptions.format(config);
                }
                if (isAudio) {
                    format.setChannelCount(t.channels).setSampleRate(t.sampleRate);
                    if (MimeTypes.AUDIO_RAW.equals(mime)) format.setPcmEncoding(C.ENCODING_PCM_16BIT);
                } else if (!isText) format.setWidth(t.width).setHeight(t.height);
                var group = new TrackGroup("mpv:" + trackNamespace + ":" + id, format.build());
                boolean current = (t.flags & 1) != 0, other = (t.flags & 8) != 0;
                boolean known = mime != null || current || other;
                groups.add(new Tracks.Group(group, false,
                        new int[]{known ? C.FORMAT_HANDLED : C.FORMAT_UNSUPPORTED_SUBTYPE},
                        new boolean[]{current || other}));
                if (isAudio && current) audio = t.id;
                if (!known || !(isAudio || isText)) continue;
                choices.put(group, t);
                var override = new TrackSelectionOverride(group, 0);
                if (current) selected.setOverrideForType(override);
                if (isText) {
                    subtitles.add(override);
                    if (current) { main = override; primary = t.id; }
                    if (other) { second = override; secondary = t.id; }
                }
            }
            if (defaultAudio < 0) { defaultAudio = audio; defaultPrimary = primary; }
            parameters = selected.setTrackTypeDisabled(C.TRACK_TYPE_TEXT, main == null && !subtitles.isEmpty()).build();
            tracks = new Tracks(groups);
            var requested = second;
            if (second == null && main != null && main.equals(promotion) &&
                    confirmed >= promotionReceipt) requested = main;
            captions = new SubtitleSelectionState(main, requested, second, subtitles);
        }

        long apply(TrackSelectionParameters value) {
            if (value.disabledTrackTypes.contains(C.TRACK_TYPE_AUDIO) ||
                    value.disabledTrackTypes.contains(C.TRACK_TYPE_VIDEO)) return 0;
            boolean mute = value.disabledTrackTypes.contains(C.TRACK_TYPE_TEXT);
            int sound = defaultAudio, text = defaultPrimary;
            boolean hasSound = false, hasText = false;
            for (var override : value.overrides.values()) {
                var track = choices.get(override.mediaTrackGroup);
                if (track == null || override.trackIndices.size() > 1) return 0;
                if (track.type == MpvTrackSnapshot.AUDIO) {
                    if (hasSound || override.trackIndices.isEmpty()) return 0;
                    hasSound = true;
                    sound = track.id;
                } else {
                    if (hasText) return 0;
                    hasText = true;
                    text = override.trackIndices.isEmpty() ? 0 : track.id;
                }
            }
            long seq = worker.selectPrimary(source, sound, text, mute);
            if (seq != 0) {
                promotionReceipt = seq;
                promotion = !mute && text == 0 ? captions.activeSecondarySelection : null;
            }
            return seq;
        }
    }

    private static String codec(MpvTrackSnapshot.Track t) {
        if (t.type == MpvTrackSnapshot.AUDIO) return switch (t.codec) {
            case "pcm_s16le" -> MimeTypes.AUDIO_RAW;
            case "aac", "aac_latm" -> MimeTypes.AUDIO_AAC;
            case "ac3" -> MimeTypes.AUDIO_AC3;
            case "eac3" -> MimeTypes.AUDIO_E_AC3;
            case "opus" -> MimeTypes.AUDIO_OPUS;
            case "flac" -> MimeTypes.AUDIO_FLAC;
            case "mp3" -> MimeTypes.AUDIO_MPEG;
            case "vorbis" -> MimeTypes.AUDIO_VORBIS;
            default -> null;
        };
        if (t.type == MpvTrackSnapshot.SUBTITLE) return switch (t.codec) {
            case "ass", "ssa" -> MimeTypes.TEXT_SSA;
            case "subrip" -> MimeTypes.APPLICATION_SUBRIP;
            case "webvtt", "fm593-vtt" -> MimeTypes.TEXT_VTT;
            case "hdmv_pgs_subtitle" -> MimeTypes.APPLICATION_PGS;
            case "dvb_subtitle" -> MimeTypes.APPLICATION_DVBSUBS;
            default -> null;
        };
        return switch (t.codec) {
            case "mpeg4" -> MimeTypes.VIDEO_MP4V;
            case "h264" -> MimeTypes.VIDEO_H264;
            case "hevc" -> MimeTypes.VIDEO_H265;
            case "vp8" -> MimeTypes.VIDEO_VP8;
            case "vp9" -> MimeTypes.VIDEO_VP9;
            case "mpeg2video" -> MimeTypes.VIDEO_MPEG2;
            default -> null;
        };
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvProgressiveInput source,
                                 long startMs, boolean play) {
        return prepare(item, surface, source, startMs, play, MpvDecoderMode.AUTO);
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvProgressiveInput source,
                                 long startMs, boolean play, MpvDecoderMode mode) {
        return prepare(item, surface, source, startMs, play, mode, MpvAndroidOptions.DEFAULT);
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvProgressiveInput source,
                                 long startMs, boolean play, MpvDecoderMode mode, MpvAndroidOptions options) {
        return new MpvItemPlayer(item, play, () -> MpvPlaybackWorker.prepare(surface, source, startMs, play, mode, options));
    }

    static MpvItemPlayer prepareTimeline(MediaItem item, Surface surface, BooleanSupplier owner,
                                         MpvPlaybackWorker.Resolve resolve, long startMs, boolean play)
            throws IOException {
        return prepareTimeline(item, surface, owner, resolve, startMs, play, MpvDecoderMode.AUTO);
    }

    static MpvItemPlayer prepareTimeline(MediaItem item, Surface surface, BooleanSupplier owner,
                                         MpvPlaybackWorker.Resolve resolve, long startMs, boolean play,
                                         MpvDecoderMode mode) throws IOException {
        var encoded = Objects.requireNonNull(item.localConfiguration).uri.toString();
        return prepare(item, surface, MpvPlaybackWorker.bindTimeline(encoded, owner, resolve), startMs, play, mode);
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvOwnedBridge.Edl source,
                                 long startMs, boolean play) {
        return prepare(item, surface, source, startMs, play, MpvDecoderMode.AUTO);
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvOwnedBridge.Edl source,
                                 long startMs, boolean play, MpvDecoderMode mode) {
        return prepare(item, surface, source, startMs, play, mode, MpvAndroidOptions.DEFAULT);
    }

    static MpvItemPlayer prepare(MediaItem item, Surface surface, MpvOwnedBridge.Edl source,
                                 long startMs, boolean play, MpvDecoderMode mode, MpvAndroidOptions options) {
        return new MpvItemPlayer(item, play, () -> MpvPlaybackWorker.prepare(surface, source, startMs, play, mode, options));
    }

    static MpvItemPlayer attach(MediaItem item, Object identity, boolean play, MpvPlaybackWorker active) {
        return new MpvItemPlayer(item, identity, play, () -> Objects.requireNonNull(active));
    }

    private MpvItemPlayer(MediaItem media, boolean play, Supplier<MpvPlaybackWorker> start) {
        this(media, new Object(), play, start);
    }

    private MpvItemPlayer(MediaItem media, Object identity, boolean play, Supplier<MpvPlaybackWorker> start) {
        super(Objects.requireNonNull(Looper.myLooper()));
        this.identity = Objects.requireNonNull(identity);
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

    public PlaybackPcmCapture getPlaybackPcmCapture() { return worker.capture(); }

    private void refresh() {
        var sample = worker.snapshot();
        boolean terminal = switch (sample.phase()) {
            case RETIRED, FAILED, ENDED, TRIMMED -> true;
            default -> false;
        };
        while (!waiting.isEmpty()) {
            var next = waiting.getFirst();
            if (!terminal && next.sequence > sample.confirmed()) break;
            waiting.removeFirst();
            if (next.sequence <= sample.confirmed()) next.operation.run();
            else next.operation.cancel(false);
        }
        settleAudioOffset(sample.confirmed(), terminal);
        settleSubtitleOffsets(sample.confirmed(), terminal);
        // Future completion can re-enter through a Player listener.
        if (!closing) invalidateState();
        if (!closing && !terminal) {
            var timeline = getCurrentTimeline();
            int index = getCurrentPeriodIndex();
            if (index >= 0 && index < timeline.getPeriodCount()) worker.bindPeriod(timeline.getUidOfPeriod(index));
        }
        // A terminal transition can race this refresh. Drain only on its own sample.
        if (terminal && worker.released()) drained.run();
        else schedule();
    }

    private ListenableFuture<?> queued(long sequence) {
        return queue(sequence, task());
    }

    ListenableFuture<Void> filter(boolean video, int[] values) {
        verifyApplicationThread();
        var request = new MpvPlaybackWorker.Filter(video, values);
        return queue(worker.filter(request), ListenableFutureTask.create(() -> {
            if (!request.accepted()) throw new IllegalStateException("MPV filter was not applied");
            return null;
        }));
    }

    private ListenableFuture<Void> queue(long sequence, ListenableFutureTask<Void> operation) {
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
            case ENDED, TRIMMED -> Player.STATE_ENDED;
            case FAILED, RETIRED -> Player.STATE_IDLE;
        };
        boolean ready = clock != null && !closing;
        boolean seekable = ready && clock.seekable() ||
                !closing && status == Player.STATE_ENDED && worker.replayFromEnd(lastClock, 0) != C.TIME_UNSET;
        var commands = new Player.Commands.Builder().addAll(Player.COMMAND_GET_TIMELINE,
                Player.COMMAND_GET_CURRENT_MEDIA_ITEM, Player.COMMAND_RELEASE);
        if (status == Player.STATE_BUFFERING || status == Player.STATE_READY) commands.add(Player.COMMAND_STOP);
        if (ready) commands.addAll(Player.COMMAND_PLAY_PAUSE, Player.COMMAND_SET_SPEED_AND_PITCH);
        if (seekable) commands.addAll(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM,
                Player.COMMAND_SEEK_TO_DEFAULT_POSITION, Player.COMMAND_SEEK_BACK, Player.COMMAND_SEEK_FORWARD);
        var entry = new MediaItemData.Builder(identity).setMediaItem(media).setIsSeekable(seekable);
        if (!ready || sample.tracks() == null) displayed = null;
        else if (displayed == null || displayed.source != sample.tracks() ||
                displayed.captions.secondaryPromotedToPrimary && promotion == null)
            displayed = new Catalog(sample.tracks(), sample.confirmed());
        if (displayed != null) {
            entry.setTracks(displayed.tracks);
            commands.add(Player.COMMAND_GET_TRACKS);
            if (!displayed.choices.isEmpty()) commands.add(Player.COMMAND_SET_TRACK_SELECTION_PARAMETERS);
        }
        if (clock != null) lastClock = clock;
        var timing = status == Player.STATE_ENDED ? lastClock : clock;
        if (timing != null && timing.durationMs() >= 0 && timing.durationMs() <= Long.MAX_VALUE / 1000)
            entry.setDurationUs(window(timing) * 1000);
        var state = new State.Builder().setAvailableCommands(commands.build())
                .setPlaylist(Collections.singletonList(entry.build())).setCurrentMediaItemIndex(0)
                .setPlaybackState(status).setIsLoading(status == Player.STATE_BUFFERING)
                .setPlayWhenReady(clock == null ? status == Player.STATE_BUFFERING && initialPlay : !clock.paused(),
                        Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST);
        if (displayed != null) {
            state.setTrackSelectionParameters(displayed.parameters);
            for (var track : displayed.source.tracks) {
                if (track.type == MpvTrackSnapshot.VIDEO && (track.flags & 1) != 0 &&
                        track.width > 0 && track.height > 0) {
                    state.setVideoSize(new androidx.media3.common.VideoSize(track.width, track.height));
                    break;
                }
            }
        }
        if (timing != null)
            state.setPlaybackParameters(new PlaybackParameters(timing.speed(), timing.pitch()));
        if (sample.phase() == MpvPlaybackWorker.Phase.FAILED) state.setPlayerError(failure);
        if (status == Player.STATE_ENDED && timing != null)
            state.setContentPositionMs(timing.durationMs() >= 0 ? window(timing) : timing.positionMs());
        if (clock != null) state.setContentPositionMs(() -> {
            var now = worker.snapshot().clock();
            var actual = now == null ? clock : now;
            long duration = window(actual);
            return duration > 0 ? Math.min(actual.positionMs(), duration) : actual.positionMs();
        });
        return state.build();
    }

    private long window(MpvOwnedBridge.Clock sample) {
        return sample.seekable() ? worker.window(sample.durationMs()) : sample.durationMs();
    }

    long originalDurationMs() {
        return lastClock == null ? C.TIME_UNSET : lastClock.durationMs();
    }

    boolean hasTrim() {
        return lastClock != null && window(lastClock) < lastClock.durationMs();
    }

    void ending(long ms) { worker.ending(ms); }
    void visibility(boolean main, boolean secondary) { worker.visibility(main, secondary); }

    @Override protected ListenableFuture<?> handleSetPlayWhenReady(boolean play) {
        return queued(worker.pause(!play));
    }

    void restorePreferences(TrackSelectionParameters preferences) {
        var catalog = displayed;
        if (catalog == null || catalog.source != worker.snapshot().tracks()) return;
        var request = catalog.parameters.buildUpon();
        boolean changed = false;
        for (int kind : new int[] { C.TRACK_TYPE_AUDIO, C.TRACK_TYPE_TEXT }) {
            if (kind == C.TRACK_TYPE_TEXT && preferences.disabledTrackTypes.contains(kind)) {
                request.setTrackTypeDisabled(kind, true);
                changed = true;
                continue;
            }
            var wanted = kind == C.TRACK_TYPE_AUDIO ? preferences.preferredAudioMimeTypes
                    : preferences.preferredTextLanguages;
            TrackSelectionOverride chosen = null;
            int best = Integer.MAX_VALUE;
            for (var group : catalog.tracks.getGroups()) {
                if (group.getType() != kind || !catalog.choices.containsKey(group.getMediaTrackGroup())) continue;
                var format = group.getTrackFormat(0);
                String name = kind == C.TRACK_TYPE_AUDIO ? format.sampleMimeType : format.language;
                if (name == null) continue;
                int pos = wanted.indexOf(name);
                if (pos < 0 || pos > best || (pos == best && !group.isTrackSelected(0))) continue;
                best = pos;
                chosen = new TrackSelectionOverride(group.getMediaTrackGroup(), 0);
            }
            if (chosen != null) {
                request.setTrackTypeDisabled(kind, false).setOverrideForType(chosen);
                changed = true;
            }
        }
        if (changed) {
            var value = request.build();
            if (!catalog.parameters.equals(value)) handleSetTrackSelectionParameters(value);
        }
    }

    @Override protected ListenableFuture<?> handleSetTrackSelectionParameters(TrackSelectionParameters parameters) {
        return queued(displayed == null ? 0 : displayed.apply(parameters));
    }

    MpvTvCaptions startCaptions() {
        if (captionOwner != null || closing) throw new IllegalStateException("Caption owner unavailable");
        captionOwner = new MpvTvCaptions(ui, this, media, worker);
        return captionOwner;
    }

    MpvTrackSnapshot.Track selectedTrack(TrackSelectionOverride override) {
        var visible = displayed;
        return closing || visible == null || visible.source != worker.snapshot().tracks() ||
                override == null || override.trackIndices.size() != 1 ? null :
                visible.choices.get(override.mediaTrackGroup);
    }

    int origin(int id) {
        return displayed == null ? -1 : worker.origin(displayed.source, id);
    }

    TrackSelectionOverride sidecar(String marker) {
        var visible = displayed;
        if (closing || visible == null || visible.source != worker.snapshot().tracks()) return null;
        for (var choice : visible.choices.entrySet()) {
            var track = choice.getValue();
            if (track.codec.equals("fm593-vtt") && track.title.equals(marker))
                return new TrackSelectionOverride(choice.getKey(), 0);
        }
        return null;
    }

    long activate(TrackSelectionOverride override, boolean second) {
        var track = selectedTrack(override);
        if (track == null || track.type != MpvTrackSnapshot.SUBTITLE) return 0;
        if (second && displayed.primary != 0 && displayed.primary != track.id)
            return worker.select(displayed.source, displayed.audio, displayed.primary, track.id);
        return worker.selectPrimary(displayed.source, displayed.audio, track.id, false);
    }

    SubtitleSelectionState getSubtitleSelectionState() {
        verifyApplicationThread();
        return displayed == null || displayed.source != worker.snapshot().tracks()
                ? SubtitleSelectionState.EMPTY : displayed.captions;
    }

    ListenableFuture<?> setSecondaryTextTrackSelectionOverride(TrackSelectionOverride value) {
        verifyApplicationThread();
        var catalog = displayed;
        if (catalog == null) return queued(0);
        int main = catalog.primary, other = 0;
        if (value != null) {
            var track = catalog.choices.get(value.mediaTrackGroup);
            if (track == null || track.type != MpvTrackSnapshot.SUBTITLE || value.trackIndices.size() != 1)
                return queued(0);
            if (main == 0) main = track.id;
            else if (main != track.id) other = track.id;
            else return queued(0);
        }
        long seq = worker.select(catalog.source, catalog.audio, main, other);
        if (seq != 0) {
            promotionReceipt = seq;
            promotion = value != null && catalog.primary == 0 ? value : null;
        }
        return queued(seq);
    }

    @Override protected ListenableFuture<?> handleSetPlaybackParameters(PlaybackParameters parameters) {
        return queued(worker.rate(parameters.speed, parameters.pitch));
    }

    long resumePositionMs() {
        verifyApplicationThread();
        return closing ? C.TIME_UNSET : worker.resumePositionMs();
    }

    long replayFromEnd(int index, long positionMs) {
        verifyApplicationThread();
        return !closing && index == 0 ? worker.replayFromEnd(lastClock, positionMs) : C.TIME_UNSET;
    }

    @Override protected ListenableFuture<?> handleSeek(int index, long positionMs, int command) {
        return queued(index == 0 ? worker.seekFromPlayer(positionMs) : 0);
    }

    @Override
    public java.util.List<MediaChapter> getCurrentMediaChapters() {
        verifyApplicationThread();
        return closing ? java.util.List.of() : worker.chapters();
    }

    @Override
    public boolean selectChapter(MediaChapter chapter) {
        verifyApplicationThread();
        return !closing && worker.selectChapter(chapter) != 0;
    }

    ListenableFuture<?> setVideoEqualizer(MpvVideoEqualizer value) {
        return queued(worker.videoEqualizer(value));
    }

    MpvVideoEqualizer getVideoEqualizer() { return worker.appliedEqualizer(); }

    ListenableFuture<?> setSubtitleOptions(MpvSubtitleOptions options) {
        verifyApplicationThread();
        return queued(worker.subtitleOptions(options));
    }

    MpvSubtitleOptions getSubtitleOptions() {
        verifyApplicationThread();
        return worker.appliedCaptions();
    }

    ListenableFuture<?> setRepeat(boolean enabled) {
        verifyApplicationThread();
        return queued(worker.loop(enabled));
    }

    ListenableFuture<?> setGain(float gain) {
        verifyApplicationThread();
        return queued(worker.gain(gain));
    }

    void setAudioOffsetMs(long value) {
        setAudioOffsetMs(value, null);
    }

    void setAudioOffsetMs(long value, Runnable changed) {
        verifyApplicationThread();
        if (closing) return;
        long sequence = worker.setAudioOffsetMs(value);
        // Relative controls can keep reading the requested value; notify separately when the latest update settles.
        if (sequence > 0) audioOffsetCompletion = changed == null ? null : new AudioOffsetCompletion(sequence, changed);
    }

    private void settleAudioOffset(long confirmed, boolean terminal) {
        AudioOffsetCompletion completion = audioOffsetCompletion;
        if (completion == null || !terminal && completion.sequence() > confirmed) return;
        audioOffsetCompletion = null;
        if (!closing) completion.changed().run();
    }

    long getAudioOffsetMs() {
        verifyApplicationThread();
        return worker.audioOffsetMs();
    }

    ListenableFuture<?> setSubtitleOffsets(SubtitleOffsets offsets) {
        return setSubtitleOffsets(offsets, null);
    }

    ListenableFuture<?> setSubtitleOffsets(SubtitleOffsets offsets, Runnable changed) {
        verifyApplicationThread();
        if (closing) return queued(0);
        long sequence = worker.setSubtitleOffsets(offsets);
        if (sequence > 0) {
            if (firstSubtitleOffsetSequence == 0) firstSubtitleOffsetSequence = sequence;
            subtitleOffsetCompletion = changed == null ? null : new OffsetCompletion(sequence, changed);
        }
        return queued(sequence);
    }

    private void settleSubtitleOffsets(long confirmed, boolean terminal) {
        var completion = subtitleOffsetCompletion;
        if (completion == null || !terminal && completion.sequence() > confirmed) return;
        subtitleOffsetCompletion = null;
        if (!closing) completion.changed().run();
    }

    SubtitleOffsets getSubtitleOffsets() {
        verifyApplicationThread();
        return worker.subtitleOffsets();
    }

    SubtitleOffsets confirmedSubtitleOffsets() {
        verifyApplicationThread();
        var current = worker.snapshot();
        // A new output's default 0/0 is not a receipt for a pair still waiting to be restored.
        return firstSubtitleOffsetSequence > 0 && current.confirmed() >= firstSubtitleOffsetSequence
                ? current.offsets() : null;
    }

    @Override protected ListenableFuture<?> handleStop() {
        worker.close();
        return drained;
    }

    @Override protected ListenableFuture<?> handleRelease() {
        audioOffsetCompletion = null;
        subtitleOffsetCompletion = null;
        closing = true;
        if (captionOwner != null) captionOwner.close();
        worker.close();
        return drained;
    }
}
