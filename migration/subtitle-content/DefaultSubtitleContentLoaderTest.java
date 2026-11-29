// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import static org.junit.Assert.*;

import android.net.Uri;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.datasource.ByteArrayDataSource;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public final class DefaultSubtitleContentLoaderTest {
  private static final Uri FILE = Uri.parse("file:///fixture.srt");
  private static final MediaItem ITEM = MediaItem.fromUri("file:///movie.mkv");
  private static final String SRT = "1\n00:00:01,000 --> 00:00:02,500\nhello\n\n"
      + "2\n00:00:04,000 --> 00:00:05,000\n字幕\n\n";

  private static Format format(String mime) {
    return new Format.Builder().setSampleMimeType(mime).build();
  }

  private static SubtitleContent parse(String text, String mime) throws IOException {
    ByteArrayDataSource source = new ByteArrayDataSource(text.getBytes(StandardCharsets.UTF_8));
    SubtitleContent result = new DefaultSubtitleContentLoader(() -> source).load(ITEM, FILE, format(mime));
    assertNull(source.getUri());
    return result;
  }

  @Test public void realSubripTimingAndUnicode() throws IOException {
    SubtitleContent content = parse(SRT, MimeTypes.APPLICATION_SUBRIP);
    assertEquals(SubtitleContent.State.COMPLETE, content.state);
    assertEquals(2, content.entries.size());
    assertEquals(1000000L, content.entries.get(0).startTimeUs);
    assertEquals(2500000L, content.entries.get(0).endTimeUs);
    assertEquals("hello", content.entries.get(0).text);
    assertEquals("字幕", content.entries.get(1).text);
    assertFalse(content.entries.get(1).image);
  }

  @Test public void realWebvttAndSsaParsers() throws IOException {
    SubtitleContent vtt = parse("WEBVTT\n\n00:00:02.000 --> 00:00:03.000\nweb\n\n", MimeTypes.TEXT_VTT);
    assertEquals(SubtitleContent.State.COMPLETE, vtt.state);
    assertEquals(1, vtt.entries.size());
    assertEquals(2000000L, vtt.entries.get(0).startTimeUs);
    assertEquals("web", vtt.entries.get(0).text);
    SubtitleContent ssa = parse("[Script Info]\nScriptType: v4.00+\n[Events]\n"
        + "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "Dialogue: 0,0:00:03.00,0:00:04.00,Default,,0,0,0,,ass\\Nline\n", MimeTypes.TEXT_SSA);
    assertEquals(SubtitleContent.State.COMPLETE, ssa.state);
    assertEquals(1, ssa.entries.size());
    assertEquals(3000000L, ssa.entries.get(0).startTimeUs);
    assertEquals("ass\nline", ssa.entries.get(0).text);
  }

  @Test public void sourceMimeBeatsTranscodedTrackAndOpaqueUri() throws IOException {
    Uri opaque = Uri.parse("content://fixture/opaque");
    MediaItem item = ITEM.buildUpon().setSubtitleConfigurations(Collections.singletonList(
        new MediaItem.SubtitleConfiguration.Builder(opaque).setMimeType(MimeTypes.APPLICATION_SUBRIP).build())).build();
    Format transformed = new Format.Builder().setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES)
        .setCodecs(MimeTypes.APPLICATION_SUBRIP).build();
    DefaultSubtitleContentLoader loader = new DefaultSubtitleContentLoader(() -> new ByteArrayDataSource(uri -> {
      assertEquals(opaque, uri);
      return SRT.getBytes(StandardCharsets.UTF_8);
    }));
    assertEquals(2, loader.load(item, opaque, transformed).entries.size());
    assertEquals(2, loader.load(ITEM, opaque, transformed).entries.size());
  }

  @Test public void unsupportedDoesNotOpenAndOversizeCloses() throws IOException {
    AtomicInteger opens = new AtomicInteger();
    DefaultSubtitleContentLoader blocked = new DefaultSubtitleContentLoader(() -> {
      opens.incrementAndGet(); throw new AssertionError("unexpected source");
    });
    assertSame(SubtitleContent.UNSUPPORTED, blocked.load(ITEM, Uri.parse("ftp://fixture/a.srt"), format(MimeTypes.APPLICATION_SUBRIP)));
    assertSame(SubtitleContent.UNSUPPORTED, blocked.load(ITEM, FILE, format(MimeTypes.APPLICATION_PGS)));
    assertEquals(0, opens.get());
    ByteArrayDataSource large = new ByteArrayDataSource(new byte[4 * 1024 * 1024 + 1]);
    SubtitleContent result = new DefaultSubtitleContentLoader(() -> large).load(ITEM, FILE, format(MimeTypes.APPLICATION_SUBRIP));
    assertSame(SubtitleContent.TRUNCATED, result);
    assertNull(large.getUri());
  }

  @Test public void openFailureClosesAndInterruptedDoesNotOpen() throws IOException {
    ByteArrayDataSource failing = new ByteArrayDataSource(uri -> { throw new IOException("fixture"); });
    DefaultSubtitleContentLoader loader = new DefaultSubtitleContentLoader(() -> failing);
    try { loader.load(ITEM, FILE, format(MimeTypes.APPLICATION_SUBRIP)); fail(); }
    catch (IOException expected) { assertEquals("fixture", expected.getMessage()); }
    assertNull(failing.getUri());
    Thread.currentThread().interrupt();
    try { loader.load(ITEM, FILE, format(MimeTypes.APPLICATION_SUBRIP)); fail(); }
    catch (InterruptedIOException expected) { assertTrue(Thread.currentThread().isInterrupted()); }
    finally { Thread.interrupted(); }
    assertNull(failing.getUri());
  }
}
