package com.fingmi593.tv;

import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.WebvttWriter;

import java.io.IOException;
import java.io.StringWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Locale;

public final class SubtitleTextCheck {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    public static void main(String[] args) throws IOException {
        Locale.setDefault(Locale.forLanguageTag("ar-EG"));
        var entries = new ArrayList<SubtitleContent.Entry>();
        entries.add(new SubtitleContent.Entry(37000, 241999, "台灣 & 港澳\r\n\r\n<測試> -->\n第二行", false));
        entries.add(new SubtitleContent.Entry(250310, 250311, "短", false));
        entries.add(new SubtitleContent.Entry(360000123000L, 360001123000L, "長", false));
        var value = new SubtitleContent(entries, SubtitleContent.State.COMPLETE);
        entries.clear();
        check(value.entries.size() == 3 && value.entries.get(0).endTimeUs == 241999);
        try {
            value.entries.clear();
            throw new AssertionError("mutated subtitle snapshot");
        } catch (UnsupportedOperationException immutable) { }
        var target = new StringWriter();
        var writer = new WebvttWriter(target);
        for (var entry : value.entries) writer.writeCue(entry.startTimeUs, entry.endTimeUs, entry.text);
        var actual = target.toString();
        check(actual.startsWith("WEBVTT\n\n00:00:00.037 --> 00:00:00.241\n台灣 &amp; 港澳\n" +
                "&lt;測試&gt; --&gt;\n第二行\n\n"));
        check(actual.contains("100:00:00.123 --> 100:00:01.123\n"));
        for (var bad : new long[][]{{-1, 2}, {4, 3}, {5, 5}}) {
            try {
                writer.writeCue(bad[0], bad[1], "invalid");
                throw new AssertionError("accepted timing");
            } catch (IOException expected) { }
        }
        check(target.toString().equals(actual));
        Files.writeString(Path.of(args[0]), actual);
    }
}
