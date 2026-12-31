package androidx.media3.exoplayer.text;

import android.net.Uri;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.text.SubtitleContent;
import java.util.HashMap;

/** Partial MPV events and retryable file reads share the same bounds as Exo. One occurrence only. */
public final class MpvCaptionHistory implements AutoCloseable {
    private final HashMap<Integer, TranscriptBuffer> history = new HashMap<>();
    private final TranscriptBuffer.Budget budget = new TranscriptBuffer.Budget();
    private final TranscriptLoads<Format> files = new TranscriptLoads<>();
    private boolean enabled;

    public void enable(boolean value) {
        enabled = value;
        files.changeOwner(value ? this : null);
    }

    public void record(int id, long startUs, long endUs, String text) {
        if (enabled) history.computeIfAbsent(id, k -> new TranscriptBuffer(budget))
                .add(startUs, endUs, text, false);
    }

    public SubtitleContent content(Uri file, Format format, int id, SubtitleTrackInfo info) {
        if (!enabled || info == null) return SubtitleContent.UNSUPPORTED;
        String mime = info.embeddedMimeType;
        if (file != null && (MimeTypes.TEXT_VTT.equals(mime) || MimeTypes.APPLICATION_SUBRIP.equals(mime)))
            return files.content(this, format,
                    () -> MatroskaSubtitleFileReader.readText(file, info.matroskaTrackNumber, mime));
        var buffer = history.get(id);
        return buffer == null ? SubtitleContent.UNSUPPORTED : buffer.snapshot();
    }

    public boolean retryable(Format format) { return enabled && format != null && files.retryable(this, format); }
    public void retry(Format format) { if (retryable(format)) files.retry(this, format); }

    @Override public void close() {
        enabled = false;
        files.close();
        history.clear();
    }
}
