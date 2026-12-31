package androidx.media3.exoplayer.libass;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.util.Consumer;
import androidx.media3.exoplayer.text.SubtitleTranscript;
import androidx.media3.exoplayer.text.SubtitleTranscriptParserFactory;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.ForwardingExtractor;
import androidx.media3.extractor.ForwardingExtractorOutput;
import androidx.media3.extractor.ForwardingTrackOutput;
import androidx.media3.extractor.TrackOutput;
import androidx.media3.extractor.mkv.MatroskaExtractor;
import androidx.media3.extractor.text.CuesWithTiming;
import androidx.media3.extractor.text.SubtitleParser;

import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Keep AndroidX's normal cue and transcript output as fallback. For a Matroska
 * sample, only the synchronous TrackOutput callback can resolve its absolute PTS. */
final class AssTranscode implements SubtitleParser.Factory {
    private final SubtitleTranscript transcript;
    private final SubtitleParser.Factory parsers;
    private final HashMap<String, AssTimeline> rows = new HashMap<>();
    private final HashMap<String, Object> owners = new HashMap<>();
    private record Pending(String id, AssTimeline ref, byte[] chunk, long duration) {}
    private final ThreadLocal<Pending> pending = new ThreadLocal<>();

    AssTranscode(SubtitleTranscript transcript) {
        this.transcript = transcript;
        parsers = new SubtitleTranscriptParserFactory(transcript);
    }

    androidx.media3.common.MediaItem item() { return transcript.mediaItem(); }

    synchronized AssTimeline find(String id) { return rows.get(id); }

    synchronized void remove(String id) {
        rows.remove(id);
        owners.remove(id);
    }

    private synchronized void bind(String id, Object owner, AssTimeline row, boolean newOwner) {
        if (newOwner) {
            if (!owners.containsKey(id) && owners.size() >= 16) return;
            owners.put(id, owner);
        }
        if (owners.get(id) != owner) return;
        if (row == null) rows.remove(id); else rows.put(id, row);
    }

    @Override public boolean supportsFormat(Format f) { return parsers.supportsFormat(f); }
    @Override public int getCueReplacementBehavior(Format f) { return parsers.getCueReplacementBehavior(f); }
    @Override public SubtitleParser create(Format f) {
        SubtitleParser delegate = parsers.create(f);
        if (!MimeTypes.TEXT_SSA.equals(f.sampleMimeType) || f.id == null || f.id.isBlank()) return delegate;
        byte[] header = f.initializationData.size() == 2 ? f.initializationData.get(1) : null;
        if (header != null && (header.length == 0 || header.length > 1024 * 1024)) return delegate;
        return new Parser(f.id, delegate, header == null ? null : new AssTimeline(header, true));
    }

    private final class Parser implements SubtitleParser {
        private final String id;
        private final SubtitleParser normal;
        private final AssTimeline stream;

        Parser(String id, SubtitleParser normal, AssTimeline stream) {
            this.id = id;
            this.normal = normal;
            this.stream = stream;
            bind(id, this, stream, true);
        }

        @Override public int getCueReplacementBehavior() { return normal.getCueReplacementBehavior(); }
        @Override public void reset() { normal.reset(); }
        @Override public void parse(byte[] data, int offset, int length, OutputOptions options,
                                    Consumer<CuesWithTiming> out) {
            if (stream == null) {
                normal.parse(data, offset, length, options, out);
                bind(id, this, length <= 0 || length > 16 * 1024 * 1024 ? null :
                        new AssTimeline(Arrays.copyOfRange(data, offset, offset + length), false), false);
                return;
            }
            byte[] bytes = AssTimeline.chunk(data, offset, length);
            normal.parse(data, offset, length, options, group -> {
                if (bytes == null || group.durationUs <= 0) { out.accept(group); return; }
                var previous = pending.get();
                pending.set(new Pending(id, stream, bytes, group.durationUs));
                try { out.accept(group); }
                finally { if (previous == null) pending.remove(); else pending.set(previous); }
            });
        }
    }

    private final class ObservedTrack extends ForwardingTrackOutput {
        private final int number;
        private String id;

        ObservedTrack(TrackOutput target, int number) {
            super(target);
            this.number = number;
        }

        @Override public void format(Format format) {
            super.format(format);
            id = format.id;
            if (number > 0 && id != null && !id.isBlank() && transcript.getExternalSubtitle(format) == null)
                transcript.registerMatroskaTrack(format, number);
        }

        @Override public void sampleMetadata(long at, int flags, int size, int offset, CryptoData crypto) {
            super.sampleMetadata(at, flags, size, offset, crypto);
            Pending p = pending.get();
            if (crypto == null && p != null && p.id.equals(id)) p.ref.add(p.chunk, at, p.duration);
        }
    }

    private final class ObservedOutput extends ForwardingExtractorOutput {
        private final Map<Integer, ObservedTrack> taps = new HashMap<>();
        ObservedOutput(ExtractorOutput output) { super(output); }
        @Override public TrackOutput track(int id, int type) {
            if (type != C.TRACK_TYPE_TEXT) return super.track(id, type);
            return taps.computeIfAbsent(id, key -> new ObservedTrack(super.track(id, type), id));
        }
    }

    private final class ObservedExtractor extends ForwardingExtractor {
        ObservedExtractor(Extractor inner) { super(inner); }
        @Override public void init(ExtractorOutput output) { super.init(new ObservedOutput(output)); }
    }

    final class Factory implements ExtractorsFactory {
        private final ExtractorsFactory base;
        Factory(ExtractorsFactory factory) {
            base = factory.setSubtitleParserFactory(AssTranscode.this);
        }
        private Extractor[] wrap(Extractor[] input) {
            Extractor[] output = new Extractor[input.length];
            for (int i = 0; i < input.length; ++i)
                output[i] = input[i].getUnderlyingImplementation() instanceof MatroskaExtractor ?
                        new ObservedExtractor(input[i]) : input[i];
            return output;
        }
        @Override public Extractor[] createExtractors() { return wrap(base.createExtractors()); }
        @Override public Extractor[] createExtractors(Uri uri, Map<String, List<String>> headers) {
            return wrap(base.createExtractors(uri, headers));
        }
        @Override public ExtractorsFactory setSubtitleParserFactory(SubtitleParser.Factory value) {
            base.setSubtitleParserFactory(value);
            return this;
        }
        @Override public ExtractorsFactory experimentalSetTextTrackTranscodingEnabled(boolean value) {
            base.experimentalSetTextTrackTranscodingEnabled(value);
            return this;
        }
        @Override public ExtractorsFactory experimentalSetCodecsToParseWithinGopSampleDependencies(int value) {
            base.experimentalSetCodecsToParseWithinGopSampleDependencies(value);
            return this;
        }
        @Override public ExtractorsFactory setParseHagcMetadata(boolean value) {
            base.setParseHagcMetadata(value);
            return this;
        }
    }
}
