package androidx.media3.exoplayer.libass;

import android.os.Handler;
import android.os.Looper;
import androidx.media3.common.MediaItem;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.text.SubtitleFontFile;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.ExoPlaybackException;
import androidx.media3.exoplayer.ForwardingRenderer;
import androidx.media3.exoplayer.NoSampleRenderer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.text.SubtitleTranscript;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.text.SubtitleParser;

import java.lang.ref.WeakReference;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;

/** One Exo playback session; source identity is intentionally stricter than URL equality. */
public final class LibassPlaybackSession implements AutoCloseable {
    public interface Output {
        void show(ByteBuffer primary, ByteBuffer secondary, int width, int height);
    }

    public static final class SourceFactory {
        private final MediaComponents components;
        private SourceFactory(MediaComponents components) { this.components = components; }
        public androidx.media3.exoplayer.source.DefaultMediaSourceFactory create(androidx.media3.datasource.DataSource.Factory inputs) {
            return new androidx.media3.exoplayer.source.DefaultMediaSourceFactory(inputs,components.extractorsFactory)
                    .setSubtitleParserFactory(components.subtitleParserFactory);
        }
        public SubtitleParser.Factory subtitleParserFactory() { return components.subtitleParserFactory; }
    }

    public androidx.media3.exoplayer.source.MediaSource createMediaSource(MediaItem item, ExtractorsFactory extractors,
            androidx.media3.exoplayer.text.SubtitleTranscriptSession transcripts,
            java.util.function.Function<SourceFactory,androidx.media3.exoplayer.source.MediaSource> create) {
        SubtitleTranscript transcript = new SubtitleTranscript(item);
        MediaComponents components = createMediaComponentsForSource(extractors,transcript);
        return transcripts.bindToSource(create.apply(new SourceFactory(components)),transcript);
    }

    public static final class MediaComponents {
        public final ExtractorsFactory extractorsFactory;
        public final SubtitleParser.Factory subtitleParserFactory;
        private final SubtitleTranscript transcript;
        private final AssTranscode parser;

        private MediaComponents(ExtractorsFactory base, SubtitleTranscript transcript) {
            this.transcript = transcript;
            parser = new AssTranscode(transcript);
            extractorsFactory = parser.new Factory(base);
            subtitleParserFactory = parser;
        }

        public void replaceExternalSubtitle(MediaItem.SubtitleConfiguration from, MediaItem.SubtitleConfiguration to) {
            transcript.replaceExternalSubtitle(from, to);
            parser.remove(from.id);
        }
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final AtomicBoolean posted = new AtomicBoolean();
    private final AssFrames frames;
    private final LibassConfiguration config;
    private final ArrayList<WeakReference<AssTranscode>> bindings = new ArrayList<>();
    private final AssFrames.Output sink = this::deliver;
    private AssTranscode preloading;
    private MediaItem preload;
    private LibassSubtitleController controller;
    private Output output;
    private int width, height;
    private float scale = 1, primaryBottom, secondaryBottom = .90f;
    private boolean forced, primaryVisible = true, secondaryVisible = true;
    private SubtitleFontFile font;
    private volatile SubtitleOffsets delay = SubtitleOffsets.ZERO;
    private volatile boolean closed;
    private final boolean installed;

    public LibassPlaybackSession(LibassConfiguration config) {
        this.config = Objects.requireNonNull(config);
        frames = new AssFrames(config, main::post);
        boolean found;
        try {
            Class.forName(AssCanvas.class.getName(), true, AssCanvas.class.getClassLoader());
            found = true;
        } catch (ClassNotFoundException | LinkageError missing) {
            found = false;
        }
        installed = found;
    }

    public boolean isAvailable() { return installed && !closed; }

    public synchronized MediaComponents createMediaComponentsForSource(ExtractorsFactory base, SubtitleTranscript src) {
        if (closed) throw new IllegalStateException("Closed");
        MediaComponents components = new MediaComponents(base, src);
        bindings.removeIf(ref -> ref.get() == null);
        bindings.add(new WeakReference<>(components.parser));
        if (src.mediaItem() == preload) preloading = components.parser;
        return components;
    }

    private synchronized AssTranscode source(MediaItem item) {
        if (item == null) return null;
        AssTranscode active = null;
        for (var ref : bindings) {
            var parser = ref.get();
            if (parser != null && parser.item() == item) {
                if (active != null && active != parser) return null;
                active = parser;
            }
        }
        return active;
    }

    public synchronized void setPreloadMediaItem(MediaItem value) {
        preload = value;
        preloading = value == null ? null : source(value);
    }

    void bind(LibassSubtitleController next) {
        frames.detach();
        controller = next;
        refresh();
    }

    public void setOutput(Output next, int w, int h) {
        frames.detach();
        output = next;
        if (w <= 0 || h <= 0) { width = height = 0; return; }
        double factor = Math.min(1, Math.sqrt(config.maxPixels / ((double) w * h)));
        width = Math.max(1, (int) (w * factor));
        height = Math.max(1, (int) (h * factor));
        refresh();
    }

    public void setFont(SubtitleFontFile font, boolean forceStockStyle) {
        this.font = font;
        forced = forceStockStyle;
        refresh();
    }

    public void setVisibility(boolean primary, boolean secondary) {
        primaryVisible = primary;
        secondaryVisible = secondary;
        refresh();
    }

    private static float fraction(float x) {
        if (!Float.isFinite(x)) throw new IllegalArgumentException("Non-finite position");
        return Math.max(0f, Math.min(1f, x));
    }

    public void setBottomPositionFraction(float position) { primaryBottom = fraction(position); refresh(); }
    public void setSecondaryBottomPositionFraction(float position) { secondaryBottom = fraction(position); refresh(); }

    public void setFontScale(float value, boolean update) {
        if (!(value > 0 && value <= 16)) throw new IllegalArgumentException("Invalid font scale");
        scale = value;
        if (update) refresh();
    }

    public void setSubtitleOffsets(SubtitleOffsets value) {
        if (value.primaryMs < -300000 || value.primaryMs > 300000 ||
                value.secondaryMs < -300000 || value.secondaryMs > 300000)
            throw new IllegalArgumentException("Offset beyond the TV limit");
        delay = value;
        refresh();
    }

    public SubtitleOffsets getSubtitleOffsets() { return delay; }

    /** The ordinary subtitle renderer still supplies cue text, translations and fallback.
     * Apply the independent clocks here too, not just on the native output. */
    public Renderer timedText(Renderer delegate, boolean secondary) { return new Timed(delegate, secondary); }

    private final class Timed extends ForwardingRenderer {
        private final boolean secondary;
        Timed(Renderer renderer, boolean secondary) { super(renderer); this.secondary = secondary; }
        private long time(long input) {
            return input - (secondary ? delay.secondaryMs : delay.primaryMs) * 1000;
        }
        @Override public void render(long at, long elapsed) throws ExoPlaybackException {
            super.render(time(at), elapsed);
        }
        @Override public long getDurationToProgressUs(long at, long elapsed) {
            return super.getDurationToProgressUs(time(at), elapsed);
        }
    }

    private void request() {
        if (!closed && posted.compareAndSet(false, true)) main.post(() -> {
            posted.set(false);
            render();
        });
    }

    public Renderer createClockRenderer() { return new Clock(); }
    private final class Clock extends NoSampleRenderer {
        private long previous = Long.MIN_VALUE;
        @Override public String getName() { return "TV-ASS-clock"; }
        @Override public void render(long at, long elapsed) {
            if (at < previous || previous == Long.MIN_VALUE || at - previous >= 33333) {
                previous = at;
                request();
            }
        }
        @Override protected void onPositionReset(long position, boolean joining, boolean keyFrame) {
            previous = Long.MIN_VALUE;
            request();
        }
    }

    private static AssTimeline lane(AssTranscode source, TrackSelectionOverride selection) {
        if (selection == null || selection.trackIndices.size() != 1) return null;
        return source.find(selection.mediaTrackGroup.getFormat(selection.trackIndices.get(0)).id);
    }

    void refresh() {
        if (closed) return;
        frames.invalidate();
        request();
    }

    private void deliver(ByteBuffer a, ByteBuffer b, int w, int h) {
        if (output != null) output.show(a, b, w, h);
    }

    private void render() {
        if (closed) return;
        if (controller == null || output == null || forced || width == 0 || height == 0) {
            frames.detach();
            return;
        }
        AssTranscode source = source(controller.media());
        if (source == null) { frames.detach(); return; }
        SubtitleSelectionState state = controller.getSubtitleSelectionState();
        AssTimeline a = primaryVisible ? lane(source, state.primarySelection) : null;
        AssTimeline b = secondaryVisible ? lane(source, state.activeSecondarySelection) : null;
        if (a == null && b == null) { frames.detach(); return; }
        frames.render(new AssFrames.Scene(a, b, font, width, height, scale, primaryBottom,
                secondaryBottom, delay.primaryMs, delay.secondaryMs), controller.position(), sink);
    }

    @Override public synchronized void close() {
        if (closed) return;
        closed = true;
        frames.close();
        bindings.clear();
        preload = null;
        preloading = null;
        output = null;
        controller = null;
    }
}
