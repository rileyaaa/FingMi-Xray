package androidx.media3.common.text;

import java.io.IOException;
import java.io.Writer;
import java.util.Locale;
import java.util.Objects;

/** Plain translated cues, not user-supplied WebVTT markup. The caller owns the writer. */
public final class WebvttWriter {
    private final Writer output;

    public WebvttWriter(Writer output) throws IOException {
        this.output = Objects.requireNonNull(output);
        output.write("WEBVTT\n\n");
    }

    public void writeCue(long startTimeUs, long endTimeUs, String text) throws IOException {
        if (startTimeUs < 0 || endTimeUs <= startTimeUs) throw new IOException("Invalid cue timing");
        long start = startTimeUs / 1000;
        long end = endTimeUs / 1000;
        if (end == start) ++end;
        StringBuilder payload = new StringBuilder();
        for (String line : text.replace("\r\n", "\n").replace('\r', '\n').split("\n")) {
            if (line.isBlank()) continue; // an empty WebVTT line ends the entire cue
            if (payload.length() != 0) payload.append('\n');
            payload.append(line.replace('\0', '\uFFFD').replace("&", "&amp;")
                    .replace("<", "&lt;").replace(">", "&gt;"));
        }
        if (payload.length() == 0) throw new IOException("Empty subtitle text");
        output.write(time(start) + " --> " + time(end) + "\n" + payload + "\n\n");
    }

    private static String time(long ms) {
        return String.format(Locale.ROOT, "%02d:%02d:%02d.%03d",
                ms / 3600000, ms / 60000 % 60, ms / 1000 % 60, ms % 1000);
    }
}
