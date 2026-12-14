package androidx.media3.exoplayer.text;

import androidx.media3.common.C;
import androidx.media3.common.DataReader;
import androidx.media3.common.text.SubtitleContent;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.function.BooleanSupplier;

/** Open 593 external subtitle reader. Never selects a network client or opens a location. */
final class SubtitleFileInput {
    private static final int MAX_BYTES = 8 * 1024 * 1024;
    private static final int MAX_CUES = 20_000;
    private final BooleanSupplier cancelled;
    private final ArrayList<SubtitleContent.Entry> rows = new ArrayList<>();
    private boolean partial;
    private boolean full;

    SubtitleFileInput(BooleanSupplier cancelled) {
        this.cancelled = java.util.Objects.requireNonNull(cancelled);
    }

    void check() throws InterruptedIOException {
        if (Thread.currentThread().isInterrupted() || cancelled.getAsBoolean())
            throw new InterruptedIOException("Subtitle source retired");
    }

    byte[] read(DataReader source, long declared) throws IOException {
        check();
        if (declared < C.LENGTH_UNSET || declared > MAX_BYTES)
            throw new IOException("Invalid subtitle size");
        byte[] buffer = new byte[8192];
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        while (true) {
            check();
            int count = source.read(buffer, 0, buffer.length);
            check();
            if (count == C.RESULT_END_OF_INPUT) break;
            if (count <= 0 || count > buffer.length || bytes.size() > MAX_BYTES - count ||
                    (declared != C.LENGTH_UNSET && count > declared - bytes.size()))
                throw new IOException("Invalid subtitle read");
            bytes.write(buffer, 0, count);
        }
        if (declared != C.LENGTH_UNSET && declared != bytes.size())
            throw new IOException("Incomplete subtitle file");
        return bytes.toByteArray();
    }

    void append(long startUs, long endUs, CharSequence text, boolean image) {
        if (full) return;
        if (startUs < 0 || endUs <= startUs) {
            partial = true;
            return;
        }
        if (!image && (text == null || text.toString().trim().isEmpty())) return;
        if (rows.size() == MAX_CUES) {
            full = true;
            return;
        }
        rows.add(new SubtitleContent.Entry(startUs, endUs, text == null ? "" : text.toString(), image));
    }

    SubtitleContent snapshot() throws InterruptedIOException {
        check();
        rows.sort(Comparator.comparingLong(row -> row.startTimeUs));
        var state = full ? SubtitleContent.State.TRUNCATED
                : partial ? SubtitleContent.State.PARTIAL : SubtitleContent.State.COMPLETE;
        check();
        return new SubtitleContent(rows, state);
    }
}
