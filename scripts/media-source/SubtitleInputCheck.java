package androidx.media3.exoplayer.text;

import androidx.media3.common.C;
import androidx.media3.common.DataReader;
import androidx.media3.common.text.SubtitleContent;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicBoolean;

public final class SubtitleInputCheck {
    private static void check(boolean pass) {
        if (!pass) throw new AssertionError();
    }

    private static void reject(SubtitleFileInput input, DataReader data, long total) {
        try {
            input.read(data, total);
            throw new AssertionError("Read accepted");
        } catch (IOException expected) { }
    }

    public static void main(String[] args) throws Exception {
        byte[] bytes = Files.readAllBytes(Path.of(args[0]));
        var retired = new AtomicBoolean(false);
        var input = new SubtitleFileInput(retired::get);
        for (long length : new long[]{C.LENGTH_UNSET, bytes.length}) {
            var chunks = new ByteArrayInputStream(bytes);
            check(Arrays.equals(input.read((b, off, n) -> chunks.read(b, off, Math.min(n, 7)), length), bytes));
        }
        reject(input, new ByteArrayInputStream(bytes)::read, bytes.length + 1);
        reject(input, new ByteArrayInputStream(bytes)::read, bytes.length - 1);
        reject(input, (b, off, n) -> 0, C.LENGTH_UNSET);
        reject(input, (b, off, n) -> n + 1, C.LENGTH_UNSET);
        reject(input, (b, off, n) -> { throw new AssertionError(); }, Long.MAX_VALUE);
        reject(input, (b, off, n) -> n, C.LENGTH_UNSET);
        try {
            input.read((b, off, n) -> { retired.set(true); return -1; }, 0);
            throw new AssertionError("Retired read handed back bytes");
        } catch (InterruptedIOException expected) { }
        retired.set(false);
        input.append(1100, 2100, "B", false);
        input.append(1000, 4000, "A", false);
        input.append(1000, 2000, null, true);
        var good = input.snapshot();
        check(good.state == SubtitleContent.State.COMPLETE && good.entries.size() == 3);
        check(good.entries.get(0).endTimeUs == 4000 && good.entries.get(1).image &&
                good.entries.get(2).text.equals("B"));
        input.append(0, C.TIME_UNSET, "partial", false);
        check(input.snapshot().state == SubtitleContent.State.PARTIAL && good.entries.size() == 3);
        for (int i = 0; i < 20001; ++i) input.append(i, i + 1, "caption", false);
        var full = input.snapshot();
        check(full.state == SubtitleContent.State.TRUNCATED && full.entries.size() == 20000);
        retired.set(true);
        try {
            input.snapshot();
            throw new AssertionError("Retired cues published");
        } catch (InterruptedIOException expected) { }
        System.out.println("OPEN_CAPTION_INPUT known/unknown lengths, truncation, cancellation, overlapping cues, image and limits");
    }
}
