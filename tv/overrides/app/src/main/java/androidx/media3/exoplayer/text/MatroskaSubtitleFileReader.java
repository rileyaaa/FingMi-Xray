package androidx.media3.exoplayer.text;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.DataReader;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.util.ParsableByteArray;
import androidx.media3.extractor.DefaultExtractorInput;
import androidx.media3.extractor.DiscardingTrackOutput;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.PositionHolder;
import androidx.media3.extractor.SeekMap;
import androidx.media3.extractor.TrackOutput;
import androidx.media3.extractor.mkv.MatroskaExtractor;
import androidx.media3.extractor.text.CuesWithTiming;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;
import java.io.EOFException;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;

/** Read an explicitly selected TrackNumber from the same local file used for TV translation. */
public final class MatroskaSubtitleFileReader implements ExtractorOutput, TrackOutput {
    public interface Presentation {
        void onCues(List<Cue> cues, long startUs, long endUs) throws IOException;
    }

    public static byte[] readAss(Uri uri, int number) throws IOException {
        var reader = new MatroskaSubtitleFileReader(number, MimeTypes.TEXT_SSA, null);
        reader.read(uri);
        if (reader.ass == null) throw new IOException("Missing ASS track");
        return reader.ass.finish();
    }

    public static SubtitleContent readText(Uri uri, int number, String mime) throws IOException {
        if (!MimeTypes.isText(mime) || MimeTypes.TEXT_SSA.equals(mime)) throw new IOException("Expected plain subtitles");
        var reader = new MatroskaSubtitleFileReader(number, mime, null);
        reader.read(uri);
        var contents = reader.text.snapshot();
        if (contents.state != SubtitleContent.State.COMPLETE || contents.entries.isEmpty())
            throw new IOException("No complete embedded text");
        return contents;
    }

    public static boolean supportsBitmapMimeType(String mime) {
        return MimeTypes.APPLICATION_PGS.equals(mime) || MimeTypes.APPLICATION_DVBSUBS.equals(mime);
    }

    public static void readBitmap(Uri uri,int number,String mime,Presentation output) throws IOException {
        if (MimeTypes.APPLICATION_PGS.equals(mime)) readPgs(uri,number,output);
        else if (MimeTypes.APPLICATION_DVBSUBS.equals(mime)) readDvb(uri,number,output);
        else throw new IOException("Unsupported embedded bitmap subtitle");
    }

    public static void readPgs(Uri uri, int number, Presentation output) throws IOException {
        new MatroskaSubtitleFileReader(number, MimeTypes.APPLICATION_PGS, Objects.requireNonNull(output)).read(uri);
    }

    public static void readDvb(Uri uri, int number, Presentation output) throws IOException {
        new MatroskaSubtitleFileReader(number, MimeTypes.APPLICATION_DVBSUBS, Objects.requireNonNull(output)).read(uri);
    }

    private final int track;
    private final String mime;
    private final SubtitleFileInput text = new SubtitleFileInput(() -> false);
    private final DiscardingTrackOutput discard = new DiscardingTrackOutput();
    private final EmbeddedWindows<List<Cue>> display;
    private final byte[] scratch = new byte[8192];
    private byte[] sample = new byte[0];
    private int used, count;
    private long bytes, duration = C.TIME_UNSET;
    private boolean selected;
    private EmbeddedAss ass;
    private SubtitleParser parser;

    private MatroskaSubtitleFileReader(int number, String mimeType, Presentation output) throws IOException {
        if (number <= 0) throw new IOException("Invalid Matroska TrackNumber");
        track = number;
        mime = Objects.requireNonNull(mimeType);
        display = output == null ? null : new EmbeddedWindows<>(output::onCues);
    }

    private void read(Uri uri) throws IOException {
        if ((uri.getScheme() != null && !"file".equalsIgnoreCase(uri.getScheme()))
                || (uri.getAuthority() != null && !uri.getAuthority().isEmpty()) || uri.getPath() == null)
            throw new IOException("Only local Matroska files can be translated");
        File file = new File(uri.getPath());
        if (!file.isFile() || !file.isAbsolute()) throw new IOException("Local Matroska file unavailable");
        var extractor = new MatroskaExtractor(SubtitleParser.Factory.UNSUPPORTED,
                MatroskaExtractor.FLAG_DISABLE_SEEK_FOR_CUES | MatroskaExtractor.FLAG_EMIT_RAW_SUBTITLE_DATA);
        try (var stream = new FileInputStream(file)) {
            var input = new DefaultExtractorInput(stream::read, 0, stream.getChannel().size());
            PositionHolder request = new PositionHolder();
            extractor.init(this);
            for (;;) {
                text.check();
                int result = extractor.read(input, request);
                if (result == Extractor.RESULT_END_OF_INPUT) break;
                if (result != Extractor.RESULT_CONTINUE) throw new IOException("Unexpected non-linear subtitle extraction");
            }
            if (!selected || used != 0 || count == 0) throw new IOException("Incomplete embedded subtitles");
            if (display != null) display.finish(duration);
        } catch (UncheckedIOException error) {
            throw error.getCause();
        } catch (RuntimeException error) {
            throw new IOException("Cannot read Matroska subtitles", error);
        } finally {
            extractor.release();
        }
    }

    @Override public TrackOutput track(int id, int type) {
        if (id != track) return discard;
        if (selected || type != C.TRACK_TYPE_TEXT) throw new IllegalArgumentException("Invalid subtitle identity");
        selected = true;
        return this;
    }
    @Override public void endTracks() {
        if (!selected) throw new IllegalArgumentException("Subtitle track not found");
    }
    @Override public void seekMap(SeekMap map) {
        if (map.getDurationUs() > 0) duration = map.getDurationUs();
    }
    @Override public void durationUs(long us) {
        if (us > 0) duration = us;
    }

    @Override public void format(Format format) {
        if (!mime.equals(format.sampleMimeType)) throw new IllegalArgumentException("Subtitle format changed");
        if (ass != null || parser != null) return; // Later chapter/attachment metadata.
        if (MimeTypes.TEXT_SSA.equals(mime)) {
            if (format.initializationData.size() != 2) throw new IllegalArgumentException("Missing subtitle header");
            try { ass = new EmbeddedAss(format.initializationData.get(1)); }
            catch (IOException e) { throw new UncheckedIOException(e); }
        } else {
            var factory = new DefaultSubtitleParserFactory();
            if (!factory.supportsFormat(format)) throw new IllegalArgumentException("Unsupported embedded format");
            parser = factory.create(format);
        }
    }

    private void reserve(int length, int part) {
        if (part != SAMPLE_DATA_PART_MAIN || length < 0 || length > 8 * 1024 * 1024 - used ||
                (bytes += length) > 256L * 1024 * 1024) throw new IllegalArgumentException("Subtitle sample outside limits");
        if (used + length > sample.length)
            sample = Arrays.copyOf(sample, Math.min(8 * 1024 * 1024, Math.max(sample.length * 2, used + length)));
    }

    @Override public int sampleData(DataReader source, int length, boolean allowEnd, int part) throws IOException {
        int read = source.read(scratch, 0, Math.min(scratch.length, length));
        if (read == C.RESULT_END_OF_INPUT) {
            if (allowEnd) return read;
            throw new EOFException();
        }
        reserve(read, part);
        System.arraycopy(scratch, 0, sample, used, read);
        used += read;
        return read;
    }

    @Override public void sampleData(ParsableByteArray source, int length, int part) {
        reserve(length, part);
        source.readBytes(sample, used, length);
        used += length;
    }

    @Override public void sampleMetadata(long timeUs, int flags, int size, int offset, CryptoData encryption) {
        if (timeUs < 0 || encryption != null || size <= 0 || offset < 0 || size != used - offset || ++count > 20000)
            throw new IllegalArgumentException("Incomplete or unsupported subtitle sample");
        try {
            if (ass != null) ass.accept(Arrays.copyOf(sample, size), timeUs);
            else parser.parse(sample, 0, size, SubtitleParser.OutputOptions.allCues(), group -> {
                try { consume(group, timeUs); }
                catch (IOException e) { throw new UncheckedIOException(e); }
            });
            System.arraycopy(sample, size, sample, 0, offset);
            used = offset;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private void consume(CuesWithTiming group, long timeUs) throws IOException {
        long relative = group.startTimeUs == C.TIME_UNSET ? 0 : group.startTimeUs;
        if (relative < 0 || relative > Long.MAX_VALUE - timeUs) throw new IOException("Bad subtitle clock");
        long start = timeUs + relative;
        if (display != null) {
            display.accept(group.cues.isEmpty() ? null : group.cues, start, group.durationUs);
        } else {
            if (group.durationUs <= 0 || group.durationUs > Long.MAX_VALUE - start)
                throw new IOException("Missing text cue end");
            for (Cue cue : group.cues) text.append(start, start + group.durationUs, cue.text, cue.bitmap != null);
        }
    }
}
