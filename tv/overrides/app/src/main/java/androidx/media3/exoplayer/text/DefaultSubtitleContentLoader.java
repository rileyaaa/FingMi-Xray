package androidx.media3.exoplayer.text;

import android.net.Uri;

import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;

import java.io.IOException;
import java.util.Objects;
import java.util.function.BooleanSupplier;

/** Reads side-loaded captions using only the MediaItem's preselected TV source factory. */
public final class DefaultSubtitleContentLoader {
    private final DataSource.Factory sources;
    private final BooleanSupplier cancelled;

    public DefaultSubtitleContentLoader(DataSource.Factory sources) {
        this(sources, () -> false);
    }

    public DefaultSubtitleContentLoader(DataSource.Factory sources, BooleanSupplier cancelled) {
        this.sources = Objects.requireNonNull(sources);
        this.cancelled = Objects.requireNonNull(cancelled);
    }

    public static boolean supportsMimeType(String mimeType) {
        return mimeType != null && new DefaultSubtitleParserFactory().supportsFormat(
                new Format.Builder().setSampleMimeType(mimeType).build());
    }

    public byte[] readFile(Uri uri) throws IOException {
        return read(new SubtitleFileInput(cancelled), uri);
    }

    private byte[] read(SubtitleFileInput input, Uri uri) throws IOException {
        input.check();
        DataSpec spec = new DataSpec(Objects.requireNonNull(uri));
        DataSource source = sources.createDataSource();
        try {
            input.check();
            return input.read(source, source.open(spec));
        } finally {
            source.close(); // Media3 requires close even after a failed open
        }
    }

    public SubtitleContent load(MediaItem item, Uri uri, Format format) throws IOException {
        Objects.requireNonNull(item);
        var parserFactory = new DefaultSubtitleParserFactory();
        var input = new SubtitleFileInput(cancelled);
        input.check();
        if (!parserFactory.supportsFormat(format)) return SubtitleContent.UNSUPPORTED;
        byte[] contents = read(input, uri);
        input.check();
        try {
            SubtitleParser parser = parserFactory.create(format);
            // Keep overlapping groups. The legacy timeline path may truncate them.
            parser.parse(contents, SubtitleParser.OutputOptions.allCues(), group -> {
                if (cancelled.getAsBoolean() || Thread.currentThread().isInterrupted())
                    throw new java.util.concurrent.CancellationException();
                for (Cue cue : group.cues)
                    input.append(group.startTimeUs, group.endTimeUs, cue.text, cue.bitmap != null);
            });
        } catch (java.util.concurrent.CancellationException retired) {
            throw new java.io.InterruptedIOException("Subtitle source retired");
        } catch (RuntimeException malformed) {
            throw new IOException("Cannot parse external subtitles");
        }
        return input.snapshot();
    }
}
