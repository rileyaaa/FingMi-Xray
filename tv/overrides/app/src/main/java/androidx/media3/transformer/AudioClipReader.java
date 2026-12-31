package androidx.media3.transformer;

import android.content.Context;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.common.util.Clock;
import androidx.media3.datasource.DataSourceBitmapLoader;
import androidx.media3.exoplayer.audio.TeeAudioProcessor;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.trackselection.DefaultTrackSelector;
import java.io.Closeable;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Objects;
import java.util.function.Consumer;

/** A single cancellable, playback-scoped audio window, owned by the TV translation handler. */
public final class AudioClipReader implements Closeable {
    private final Context context;
    private final MediaSource.Factory sources;
    private final int sampleRate;
    private final int bitrate;
    private final TrackSelectionOverride selected;
    private final Looper looper;
    private Transformer running;
    private File target;
    private boolean used;
    private boolean closed;

    public AudioClipReader(Context context, MediaSource.Factory sources, int sampleRate,
                           int bitrate, TrackSelectionOverride selected) throws IOException {
        this.context = context.getApplicationContext();
        this.sources = Objects.requireNonNull(sources);
        this.sampleRate = sampleRate;
        this.bitrate = bitrate;
        this.selected = Objects.requireNonNull(selected);
        looper = Looper.myLooper();
        if (looper == null || selected.getType() != C.TRACK_TYPE_AUDIO || selected.trackIndices.size() != 1
                || sampleRate < 8000 || sampleRate > 192000 || (bitrate != C.LENGTH_UNSET && bitrate <= 0))
            throw new IOException("Invalid audio clip setup");
    }

    public static final class Source {
        private MediaItem owner;
        private androidx.media3.extractor.mkv.CueIndex cues;
        public synchronized MediaSource.Factory createFactory(androidx.media3.datasource.DataSource.Factory data, MediaItem item) {
            if (item.localConfiguration == null) throw new IllegalArgumentException("Missing clip source");
            if (owner != item) {
                owner = item;
                cues = new androidx.media3.extractor.mkv.CueIndex(item.localConfiguration.uri);
            }
            var extractors = cues.extractors();
            return new androidx.media3.exoplayer.source.ContentTypeResolvingMediaSource.Factory(
                    input -> new androidx.media3.exoplayer.source.DefaultMediaSourceFactory(input,extractors),data);
        }
    }

    public static TrackSelectionOverride getPlaybackAudioTrack(androidx.media3.common.Player player, MediaItem item,
            java.util.function.Function<android.net.Uri,android.net.Uri> resolve) {
        if (player == null || item == null || !supports(item) ||
                !player.isCommandAvailable(androidx.media3.common.Player.COMMAND_GET_CURRENT_MEDIA_ITEM) ||
                !player.isCommandAvailable(androidx.media3.common.Player.COMMAND_GET_TRACKS) ||
                player.isCurrentMediaItemLive() || player.isPlayingAd() ||
                !java.util.Objects.equals(player.getCurrentMediaItem(),item) ||
                !androidx.media3.exoplayer.hls.HlsPlaybackTimeline.canRead(player,item)) return null;
        android.net.Uri uri = resolve.apply(item.localConfiguration.uri);
        if (uri == null || uri.getScheme() == null) return null;
        var choice = androidx.media3.common.util.TrackSelectionUtil.getFirstSelectedTrack(player.getCurrentTracks(),C.TRACK_TYPE_AUDIO);
        if (choice != null && player instanceof androidx.media3.mpvplayer.MpvPlayer mpv && mpv.isExternalAudioTrack(choice)) return null;
        return choice;
    }

    public static MediaItem resolveClipItem(androidx.media3.common.Player player, MediaItem item, androidx.media3.common.Format format) {
        if (!supports(item) || !java.util.Objects.equals(player.getCurrentMediaItem(),item))
            throw new IllegalArgumentException("Stale audio clip source");
        var selected = androidx.media3.common.util.TrackSelectionUtil.getFirstSelectedTrack(player.getCurrentTracks(),C.TRACK_TYPE_AUDIO);
        if (selected == null || !format.equals(androidx.media3.common.util.TrackSelectionMatcher.getFormat(selected)))
            throw new IllegalArgumentException("Audio clip track changed");
        return item;
    }

    public static boolean supports(MediaItem item) {
        MediaItem.LocalConfiguration local = item.localConfiguration;
        if (local == null || local.drmConfiguration != null || local.adsConfiguration != null
                || local.imageDurationMs != C.TIME_UNSET || item.clippingConfiguration.relativeToLiveWindow
                || item.clippingConfiguration.relativeToDefaultPosition) return false;
        return local.mimeType == null || !(MimeTypes.isImage(local.mimeType) || MimeTypes.isText(local.mimeType));
    }

    public void export(MediaItem item, long startMs, long endMs, Consumer<File> success, Consumer<Exception> failure) {
        start(item, startMs, endMs, null, success, failure);
    }

    public void readPcm(MediaItem item, long startMs, long endMs, TeeAudioProcessor.AudioBufferSink sink,
                        Runnable done, Consumer<Exception> failure) {
        start(item, startMs, endMs, Objects.requireNonNull(sink), file -> done.run(), failure);
    }

    private void start(MediaItem item, long startMs, long endMs, TeeAudioProcessor.AudioBufferSink sink,
                       Consumer<File> success, Consumer<Exception> failure) {
        if (closed || used || looper != Looper.myLooper()) throw new IllegalStateException("Invalid audio reader owner");
        used = true;
        if (!supports(item)) {
            failure.accept(new IOException("Unsupported media item for speech window"));
            return;
        }
        try {
            ClipRange clip = new ClipRange(item.clippingConfiguration.startPositionUs,
                    item.clippingConfiguration.endPositionUs, startMs, endMs);
            MediaItem audio = item.buildUpon().setSubtitleConfigurations(Collections.emptyList())
                    .setClippingConfiguration(new MediaItem.ClippingConfiguration.Builder()
                            .setStartPositionUs(clip.fromUs).setEndPositionUs(clip.untilUs).build()).build();
            ArrayList<AudioProcessor> effects = new ArrayList<>();
            effects.add(new ClipMonoProcessor(sampleRate));
            if (sink != null) effects.add(new TeeAudioProcessor(sink));
            EditedMediaItem edit = new EditedMediaItem.Builder(audio).setRemoveVideo(true)
                    .setEffects(new Effects(effects, Collections.emptyList())).build();
            DefaultAssetLoaderFactory loader = new DefaultAssetLoaderFactory(context,
                    new DefaultDecoderFactory.Builder(context).build(), Clock.DEFAULT, sources,
                    new DataSourceBitmapLoader.Builder(context).build(), app -> {
                        DefaultTrackSelector selector = new DefaultTrackSelector(app);
                        selector.setParameters(selector.buildUponParameters()
                                .setConstrainAudioChannelCountToDeviceCapabilities(false)
                                .setForceHighestSupportedBitrate(true).setOverrideForType(selected));
                        return selector;
                    });
            Transformer.Builder builder = new Transformer.Builder(context).setLooper(looper)
                    .setAssetLoaderFactory(loader).setAudioMimeType(MimeTypes.AUDIO_AAC)
                    .addListener(new Transformer.Listener() {
                        @Override public void onCompleted(Composition composition, ExportResult result) {
                            if (closed || running == null) return;
                            running = null;
                            if (sink == null && (target == null || target.length() == 0)) {
                                discard();
                                failure.accept(new IOException("Missing speech audio output"));
                            } else {
                                success.accept(target);
                            }
                        }

                        @Override public void onError(Composition composition, ExportResult result, ExportException error) {
                            if (closed || running == null) return;
                            running = null;
                            discard();
                            failure.accept(error);
                        }
                    });
            if (sink == null && bitrate != C.LENGTH_UNSET) {
                builder.setEncoderFactory(new DefaultEncoderFactory.Builder(context)
                        .setRequestedAudioEncoderSettings(new AudioEncoderSettings.Builder().setBitrate(bitrate).build())
                        .build());
            }
            if (sink == null) target = File.createTempFile("speech-", ".m4a", context.getCacheDir());
            running = sink == null ? builder.build() : ExperimentalAnalyzerModeFactory.buildAnalyzer(context, builder.build());
            // Analyzer mode uses Media3's NoWriteMuxer. No second on-disk copy of PCM.
            running.start(edit, target == null ? "" : target.getAbsolutePath());
        } catch (IOException | RuntimeException error) {
            if (closed) return;
            close();
            failure.accept(error);
        }
    }

    private void discard() {
        if (target != null) {
            target.delete();
            target = null;
        }
    }

    @Override public void close() {
        if (closed) return;
        if (looper != Looper.myLooper()) throw new IllegalStateException("Wrong audio reader owner");
        closed = true;
        try {
            if (running != null) running.cancel();
        } finally {
            running = null;
            discard();
        }
    }
}
