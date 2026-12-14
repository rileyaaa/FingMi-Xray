package androidx.media3.exoplayer.text;

import androidx.media3.common.Format;
import androidx.media3.common.util.Consumer;
import androidx.media3.extractor.text.CuesWithTiming;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;

import java.util.Objects;

/** Forward Media3's exact groups unchanged. Reading the dialog never replays the video. */
public final class SubtitleTranscriptParserFactory implements SubtitleParser.Factory {
    private final SubtitleTranscript transcript;
    private final SubtitleParser.Factory factory;

    public SubtitleTranscriptParserFactory(SubtitleTranscript transcript) {
        this(transcript, new DefaultSubtitleParserFactory());
    }

    public SubtitleTranscriptParserFactory(SubtitleTranscript transcript, SubtitleParser.Factory factory) {
        this.transcript = Objects.requireNonNull(transcript);
        this.factory = Objects.requireNonNull(factory);
    }

    @Override public boolean supportsFormat(Format format) { return factory.supportsFormat(format); }

    @Override public int getCueReplacementBehavior(Format format) {
        return factory.getCueReplacementBehavior(format);
    }

    @Override public SubtitleParser create(Format format) {
        var decoder = factory.create(format);
        var store = transcript.collector(format);
        return store == null ? decoder : new RecordingParser(decoder, store);
    }

    private static final class RecordingParser implements SubtitleParser {
        private final SubtitleParser decoder;
        private final TranscriptBuffer buffer;

        RecordingParser(SubtitleParser decoder, TranscriptBuffer buffer) {
            this.decoder = decoder;
            this.buffer = buffer;
        }

        @Override public int getCueReplacementBehavior() { return decoder.getCueReplacementBehavior(); }
        @Override public void reset() { decoder.reset(); }

        @Override public void parse(byte[] data, int offset, int length, OutputOptions options,
                                    Consumer<CuesWithTiming> output) {
            decoder.parse(data, offset, length, options, group -> {
                output.accept(group);
                // Relative-to-sample and unset times cannot be made absolute without the container.
                for (var cue : group.cues)
                    buffer.add(group.startTimeUs, group.endTimeUs, cue.text, cue.bitmap != null);
            });
        }
    }
}
