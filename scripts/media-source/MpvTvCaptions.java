package com.fingmi593.tv;

import android.net.Uri;
import android.os.Handler;
import android.os.SystemClock;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaItem.SubtitleConfiguration;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.exoplayer.text.MatroskaSubtitleFileReader;
import androidx.media3.exoplayer.text.MpvCaptionHistory;
import androidx.media3.exoplayer.text.SubtitleTrackInfo;
import androidx.media3.mpvplayer.MpvSubtitleContentLoader;
import com.fongmi.android.tv.probe.MpvTrackSnapshot;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.function.Consumer;
import java.util.function.Predicate;

/** Per-tune coordinator. All mutations and application callbacks run on the player's Looper. */
final class MpvTvCaptions implements AutoCloseable {
    private record Request(SubtitleConfiguration config, boolean activate, Consumer<TrackSelectionOverride> done) {}
    private record Document(SubtitleConfiguration config, SubtitleContent text, MpvPlaybackWorker.Sidecar sidecar) {}
    private final Handler owner;
    private final MpvItemPlayer item;
    private final MediaItem media;
    private final MpvPlaybackWorker worker;
    private final MpvCaptionHistory history = new MpvCaptionHistory();
    private final ArrayDeque<Request> queue = new ArrayDeque<>();
    private final HashMap<String, Document> documents = new HashMap<>();
    private final ArrayList<Watch> watchers = new ArrayList<>();
    private final ExecutorService reader = Executors.newSingleThreadExecutor(r -> new Thread(r, "MPV-sidecar"));
    private Predicate<SubtitleConfiguration> exclude;
    private MpvSubtitleContentLoader loader;
    private Request current;
    private Future<Document> reading;
    private Document installing;
    private long receipt, started;
    private int token;
    private boolean automatic, enabled, closed;
    private TrackSelectionOverride activating, triedWith;
    private int lastSize = -1;
    private final Uri file;

    MpvTvCaptions(Handler owner, MpvItemPlayer item, MediaItem media, MpvPlaybackWorker worker) {
        this.owner = owner;
        this.item = item;
        this.media = media;
        this.worker = worker;
        Uri uri = Objects.requireNonNull(media.localConfiguration).uri;
        boolean local = uri.getScheme() == null || "file".equalsIgnoreCase(uri.getScheme());
        file = local && (uri.getAuthority() == null || uri.getAuthority().isEmpty()) &&
                uri.getPath() != null && uri.getPath().startsWith("/") ? uri : null;
    }

    static Format.Builder format(SubtitleConfiguration value) {
        return new Format.Builder().setId(value.id).setLabel(value.label).setLanguage(value.language)
                .setSelectionFlags(value.selectionFlags).setRoleFlags(value.roleFlags)
                .setSampleMimeType(value.mimeType == null ? MimeTypes.TEXT_VTT : value.mimeType);
    }

    void start(MpvSubtitleContentLoader source, boolean showHistory, boolean auto,
               Predicate<SubtitleConfiguration> exclude, TrackSelectionParameters defaults,
               List<SubtitleConfiguration> additional) {
        this.exclude = exclude;
        automatic = auto;
        history(showHistory);
        loader = source;
        boolean chosen = defaults.disabledTrackTypes.contains(C.TRACK_TYPE_TEXT);
        var originals = Objects.requireNonNull(media.localConfiguration).subtitleConfigurations;
        for (var config : originals) {
            if (queue.size() == 48) break;
            boolean activate = !chosen && (config.selectionFlags & C.SELECTION_FLAG_DEFAULT) != 0;
            queue.add(new Request(config, activate, null));
            chosen |= activate;
        }
        for (var config : additional) {
            if (queue.size() == 48) break;
            if (!originals.contains(config)) queue.add(new Request(config, false, null));
        }
    }

    void bind(MpvSubtitleContentLoader next) {
        if (loader != next && reading != null) {
            reading.cancel(true);
            reading = null;
            queue.addFirst(current);
            current = null;
        }
        loader = next;
    }

    boolean canAdd() {
        var tracks = worker.snapshot().tracks();
        return !closed && loader != null && tracks != null &&
                tracks.tracks.size() + queue.size() + (current == null ? 0 : 1) < 48;
    }

    boolean submit(SubtitleConfiguration value, boolean activate, Consumer<TrackSelectionOverride> done) {
        if (!canAdd() || value == null) return false;
        queue.add(new Request(value, activate, done));
        return true;
    }

    SubtitleConfiguration configuration(String marker) {
        var doc = documents.get(marker);
        return doc == null ? null : doc.config;
    }

    private void finish(TrackSelectionOverride answer) {
        var completed = current;
        current = null;
        if (reading != null) reading.cancel(true);
        reading = null;
        if (installing != null && !installing.sidecar.installed()) documents.remove(installing.sidecar.tag());
        installing = null;
        activating = null;
        receipt = 0;
        if (completed != null && completed.done != null) completed.done.accept(answer);
    }

    private void publish(TrackSelectionOverride track) {
        if (track == null) { finish(null); return; }
        if (!current.activate || item.getSubtitleSelectionState().isPrimary(track)) { finish(track); return; }
        activating = track;
        receipt = item.activate(track, false);
        if (receipt == 0) finish(null);
    }

    private void advance() {
        if (current == null) {
            if (queue.isEmpty() || loader == null) return;
            current = queue.removeFirst();
            started = SystemClock.elapsedRealtime();
            var config = current.config;
            for (var doc : documents.values()) {
                if (doc.config.equals(config)) { publish(item.sidecar(doc.sidecar.tag())); return; }
            }
            var source = loader;
            final int id = ++token;
            reading = reader.submit(() -> {
                var text = source.load(media, config.uri, format(config).build());
                return new Document(config, text, new MpvPlaybackWorker.Sidecar(id, text));
            });
        } else if (SystemClock.elapsedRealtime() - started > 30_000) {
            finish(null);
        } else if (reading != null) {
            if (!reading.isDone()) return;
            try {
                installing = reading.get();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                finish(null);
                return;
            } catch (java.util.concurrent.ExecutionException | java.util.concurrent.CancellationException e) {
                finish(null);
                return;
            }
            reading = null;
            documents.put(installing.sidecar.tag(), installing);
            receipt = worker.addSidecar(installing.sidecar);
            if (receipt == 0) finish(null);
        } else if (worker.snapshot().confirmed() >= receipt) {
            if (activating != null) {
                finish(item.getSubtitleSelectionState().isPrimary(activating) ? activating : null);
            } else if (!installing.sidecar.installed()) {
                finish(null);
            } else {
                var track = item.sidecar(installing.sidecar.tag());
                if (track != null) publish(track);
            }
        }
    }

    void automatic(boolean value) {
        automatic = value;
        triedWith = null;
        lastSize = -1;
    }

    private void choose() {
        var state = item.getSubtitleSelectionState();
        if (!automatic || state.primarySelection == null || state.activeSecondarySelection != null ||
                state.secondaryPromotedToPrimary || (Objects.equals(triedWith, state.primarySelection) &&
                lastSize == state.secondaryCandidates.size())) return;
        triedWith = state.primarySelection;
        lastSize = state.secondaryCandidates.size();
        for (var choice : state.secondaryCandidates) {
            var track = item.selectedTrack(choice);
            if (track == null) continue;
            var config = track.codec.equals("fm593-vtt") ? configuration(track.title) : null;
            if (config != null && exclude.test(config)) continue;
            if (item.activate(choice, true) > 0) break;
        }
    }

    SubtitleTrackInfo info(TrackSelectionOverride choice) {
        var row = item.selectedTrack(choice);
        if (row == null || row.type != MpvTrackSnapshot.SUBTITLE) return null;
        var document = row.codec.equals("fm593-vtt") ? documents.get(row.title) : null;
        String mime = choice.mediaTrackGroup.getFormat(0).sampleMimeType;
        boolean bitmap = MimeTypes.APPLICATION_PGS.equals(mime) || MimeTypes.APPLICATION_DVBSUBS.equals(mime);
        int number = file != null && document == null ? item.origin(row.id) : -1;
        var mode = bitmap && number > 0 ? SubtitleTrackInfo.LiveOutput.BITMAP :
                !bitmap && MimeTypes.isText(mime) ? SubtitleTrackInfo.LiveOutput.TEXT : SubtitleTrackInfo.LiveOutput.NONE;
        if (mode == SubtitleTrackInfo.LiveOutput.NONE) number = -1;
        return new SubtitleTrackInfo(document == null ? null : document.config.uri,
                number, number > 0 ? mime : null, mode);
    }

    void history(boolean value) {
        history.enable(enabled = value);
        worker.sampleText(value || !watchers.isEmpty());
    }

    SubtitleContent content(TrackSelectionOverride choice) {
        var row = item.selectedTrack(choice);
        if (!enabled || row == null || row.type != MpvTrackSnapshot.SUBTITLE) return SubtitleContent.UNSUPPORTED;
        var document = row.codec.equals("fm593-vtt") ? documents.get(row.title) : null;
        if (document != null) return document.text;
        return history.content(file, choice.mediaTrackGroup.getFormat(0), row.id, info(choice));
    }

    boolean canRetry(Format format) { return history.retryable(format); }
    void retry(Format format) {
        if (!canRetry(format)) return;
        var selected = item.getSubtitleSelectionState();
        for (var track : new TrackSelectionOverride[]{selected.primarySelection, selected.activeSecondarySelection}) {
            if (track != null && format.equals(track.mediaTrackGroup.getFormat(0))) {
                history.retry(format);
                content(track);
                return;
            }
        }
    }

    private void record(MpvOpenSession.Line line) {
        if (line != null) history.record(line.track(), line.startUs(), line.endUs(), line.text());
    }

    void pulse() {
        if (closed) return;
        var status = worker.snapshot().phase();
        if (status == MpvPlaybackWorker.Phase.RETIRED || status == MpvPlaybackWorker.Phase.FAILED ||
                status == MpvPlaybackWorker.Phase.TRIMMED || status == MpvPlaybackWorker.Phase.ENDED) {
            close();
            return;
        }
        if (status == MpvPlaybackWorker.Phase.READY) {
            advance();
            if (closed) return;
            if (current == null && queue.isEmpty()) choose();
        }
        var text = worker.text();
        if (text != null && enabled) {
            record(text.primary());
            record(text.secondary());
        }
        if (!watchers.isEmpty()) for (var watch : List.copyOf(watchers))
            if (!closed && watchers.contains(watch)) watch.refresh(text);
    }

    private record Frame(CueGroup cues, long endUs) {}
    private final class Watch {
        final TrackSelectionOverride track;
        final Consumer<String> words;
        final Consumer<CueGroup> images;
        Future<?> task;
        java.util.concurrent.ArrayBlockingQueue<Frame> timed;
        Frame frame;
        long previous = Long.MIN_VALUE;
        String last;
        CueGroup shown;

        Watch(TrackSelectionOverride track, Consumer<String> words, Consumer<CueGroup> images) {
            this.track = track;
            this.words = words;
            this.images = images;
        }

        void refresh(MpvPlaybackWorker.Text text) {
            var row = item.selectedTrack(track);
            var state = item.getSubtitleSelectionState();
            boolean main = state.isPrimary(track), second = state.isActiveSecondary(track);
            boolean active = row != null && (main || second);
            if (words != null) {
                var line = text == null || !active ? null : main ? text.primary() : text.secondary();
                String now = row != null && line != null && line.track() == row.id ? line.text() : "";
                if (!now.equals(last)) { last = now; words.accept(now); }
                return;
            }

            var snapshot = worker.snapshot();
            if (!active || snapshot.clock() == null || snapshot.phase() != MpvPlaybackWorker.Phase.READY) {
                stop();
                show(CueGroup.EMPTY_TIME_ZERO);
                return;
            }
            var offset = snapshot.offsets();
            long positionUs = 1000 * (snapshot.clock().positionMs() -
                    (offset == null ? 0 : main ? offset.primaryMs : offset.secondaryMs));
            if (positionUs < previous) stop();
            previous = positionUs;
            if (task == null) {
                var details = info(track);
                if (details == null || details.liveOutput != SubtitleTrackInfo.LiveOutput.BITMAP) return;
                // A blocking local MKV scan, never the UI/MPV worker. Do not queue a whole movie of bitmaps.
                var output = new java.util.concurrent.ArrayBlockingQueue<Frame>(2);
                timed = output;
                task = bitmaps.submit(() -> {
                    MatroskaSubtitleFileReader.Presentation emit = (cues, start, end) -> {
                        if (end <= positionUs) return;
                        try {
                            output.put(new Frame(new CueGroup(cues, start), end));
                        } catch (InterruptedException retired) {
                            Thread.currentThread().interrupt();
                            throw new java.io.InterruptedIOException();
                        }
                    };
                    try {
                        if (MimeTypes.APPLICATION_PGS.equals(details.embeddedMimeType))
                            MatroskaSubtitleFileReader.readPgs(file, details.matroskaTrackNumber, emit);
                        else MatroskaSubtitleFileReader.readDvb(file, details.matroskaTrackNumber, emit);
                    } catch (IOException | RuntimeException unavailable) {
                        // Never synthesize unreadable image cues or substitute video pixels.
                        if (!Thread.currentThread().isInterrupted()) output.clear();
                    }
                });
            }
            for (int i = 0; i < 3 && (frame == null || positionUs >= frame.endUs); i++) {
                frame = timed.poll();
                if (frame == null) break;
            }
            show(frame != null && positionUs >= frame.cues.presentationTimeUs &&
                    positionUs < frame.endUs ? frame.cues : CueGroup.EMPTY_TIME_ZERO);
        }

        void show(CueGroup cues) {
            if (shown != cues) { shown = cues; images.accept(cues); }
        }

        void stop() {
            if (task != null) task.cancel(true);
            task = null;
            timed = null;
            frame = null;
            previous = Long.MIN_VALUE;
        }
    }

    private final ExecutorService bitmaps = Executors.newFixedThreadPool(2, r -> new Thread(r, "MPV-MKV-text"));

    private Runnable watch(Watch watch, SubtitleTrackInfo.LiveOutput expected) {
        var details = info(watch.track);
        if (closed || details == null || details.liveOutput != expected || watchers.size() >= 4)
            throw new IllegalStateException("Unavailable caption stream");
        watchers.add(watch);
        worker.sampleText(true);
        Runnable detach = () -> {
            if (watchers.remove(watch)) {
                watch.stop();
                worker.sampleText(enabled || !watchers.isEmpty());
            }
        };
        return () -> {
            if (owner.getLooper().isCurrentThread()) detach.run();
            else owner.post(detach);
        };
    }

    Runnable observe(TrackSelectionOverride selected, Consumer<String> listener) {
        return watch(new Watch(selected, Objects.requireNonNull(listener), null), SubtitleTrackInfo.LiveOutput.TEXT);
    }

    Runnable observeImages(TrackSelectionOverride selected, Consumer<CueGroup> listener) {
        return watch(new Watch(selected, null, Objects.requireNonNull(listener)), SubtitleTrackInfo.LiveOutput.BITMAP);
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        worker.sampleText(false);
        history.close();
        for (var watch : watchers) watch.stop();
        watchers.clear();
        reader.shutdownNow();
        bitmaps.shutdownNow();
        if (reading != null) reading.cancel(true);
        var pending = new ArrayList<Request>();
        if (current != null) pending.add(current);
        pending.addAll(queue);
        queue.clear();
        current = null;
        reading = null;
        installing = null;
        documents.clear();
        for (var request : pending)
            if (request.done != null) owner.post(() -> request.done.accept(null));
    }
}
