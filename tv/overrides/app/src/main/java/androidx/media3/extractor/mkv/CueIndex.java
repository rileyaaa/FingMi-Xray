package androidx.media3.extractor.mkv;

import android.net.Uri;
import androidx.media3.extractor.DefaultExtractorsFactory;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.ForwardingExtractor;
import androidx.media3.extractor.ForwardingExtractorOutput;
import androidx.media3.extractor.SeekMap;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/** Reuse actual Matroska seek maps only across validated windows of one playback item. */
public final class CueIndex {
    public final Uri uri;
    private final CueMapCache cache = new CueMapCache();

    public CueIndex(Uri uri) { this.uri = Objects.requireNonNull(uri); }

    public ExtractorsFactory extractors() { return new Windows(); }

    private final class Windows implements ExtractorsFactory {
        private final DefaultExtractorsFactory delegate = new DefaultExtractorsFactory();

        @Override public synchronized ExtractorsFactory experimentalSetTextTrackTranscodingEnabled(boolean enabled) {
            delegate.experimentalSetTextTrackTranscodingEnabled(enabled);
            return this;
        }

        @Override public synchronized ExtractorsFactory setSubtitleParserFactory(SubtitleParser.Factory factory) {
            delegate.setSubtitleParserFactory(factory);
            return this;
        }

        @Override public synchronized ExtractorsFactory experimentalSetCodecsToParseWithinGopSampleDependencies(int codecs) {
            delegate.experimentalSetCodecsToParseWithinGopSampleDependencies(codecs);
            return this;
        }

        @Override public synchronized ExtractorsFactory setParseHagcMetadata(boolean enabled) {
            delegate.setParseHagcMetadata(enabled);
            return this;
        }

        @Override public synchronized Extractor[] createExtractors() {
            return delegate.createExtractors();
        }

        @Override public synchronized Extractor[] createExtractors(Uri input, Map<String, List<String>> headers) {
            if (!uri.equals(input)) return delegate.createExtractors(input, headers);
            CueMapCache.Snapshot owner = cache.open(CueMapCache.strongTag(headers));
            Extractor[] all;
            try {
                if (owner.cached != null)
                    delegate.setMatroskaExtractorFlags(MatroskaExtractor.FLAG_DISABLE_SEEK_FOR_CUES);
                all = delegate.createExtractors(input, headers);
            } finally {
                delegate.setMatroskaExtractorFlags(0);
            }
            for (int i = 0; i < all.length; i++) {
                if (all[i].getUnderlyingImplementation() instanceof MatroskaExtractor)
                    all[i] = new Indexed(all[i], owner);
            }
            return all;
        }
    }

    private static final class Indexed extends ForwardingExtractor {
        private final CueMapCache.Snapshot owner;
        Indexed(Extractor actual, CueMapCache.Snapshot owner) {
            super(actual);
            this.owner = owner;
        }
        @Override public void init(ExtractorOutput output) {
            super.init(new ForwardingExtractorOutput(output) {
                @Override public void seekMap(SeekMap seekMap) {
                    super.seekMap(owner.observe(seekMap));
                }
            });
        }
    }
}
