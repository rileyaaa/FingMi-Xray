// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

public final class ContentTypeProbeContract {
  private static int checks;
  private static final Map<String, List<String>> EMPTY = Collections.emptyMap();
  private static void check(boolean condition) {
    if (!condition) throw new AssertionError("check " + (checks + 1));
    checks++;
  }
  private static byte[] utf8(String text) { return text.getBytes(StandardCharsets.UTF_8); }
  private static String probe(String text) throws IOException {
    return ContentTypeProbe.read(new ByteArrayInputStream(utf8(text)), EMPTY, () -> false);
  }
  private static String probe(byte[] data, Map<String, List<String>> headers) throws IOException {
    return ContentTypeProbe.read(new ByteArrayInputStream(data), headers, () -> false);
  }
  private static final class ShortReads extends ByteArrayInputStream {
    private final int chunk;
    int read;
    ShortReads(byte[] bytes, int chunk) { super(bytes); this.chunk = chunk; }
    @Override public synchronized int read(byte[] buffer, int offset, int length) {
      int count = super.read(buffer, offset, Math.min(chunk, length));
      if (count > 0) read += count;
      return count;
    }
  }
  private static Map<String, List<String>> header(String... types) {
    return Collections.singletonMap("cOnTeNt-TyPe", Arrays.asList(types));
  }
  private static void await(CountDownLatch latch) throws InterruptedException {
    if (!latch.await(5, TimeUnit.SECONDS)) throw new AssertionError("latch timeout");
  }
  public static void main(String[] args) throws Exception {
    check(ContentTypeProbe.HLS.equals(ContentTypeProbe.manifestMime(" APPLICATION/VND.APPLE.MPEGURL ; charset=utf-8")));
    check(ContentTypeProbe.HLS.equals(ContentTypeProbe.manifestMime("audio/x-mpegurl")));
    check(ContentTypeProbe.DASH.equals(ContentTypeProbe.manifestMime("application/dash+xml")));
    check(ContentTypeProbe.SS.equals(ContentTypeProbe.manifestMime("Application/Vnd.Ms-Sstr+Xml")));
    check(ContentTypeProbe.manifestMime("video/mp4") == null);
    check(ContentTypeProbe.ambiguousMime(null));
    check(ContentTypeProbe.ambiguousMime("  "));
    check(ContentTypeProbe.ambiguousMime("application/octet-stream; foo=bar"));
    check(ContentTypeProbe.ambiguousMime("text/plain"));
    check(!ContentTypeProbe.ambiguousMime("video/mp4"));
    check(!ContentTypeProbe.ambiguousMime("image/png"));
    check(!ContentTypeProbe.ambiguousMime("application/x-mpegURL"));
    check(ContentTypeProbe.HLS.equals(probe("#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\nsegment.ts\n")));
    check(ContentTypeProbe.HLS.equals(probe("\ufeff#EXTM3U\r\n#EXT-X-STREAM-INF:BANDWIDTH=900000\r\nchild.m3u8\r\n")));
    check(ContentTypeProbe.HLS.equals(probe("#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO\n")));
    check(probe("#EXTM3U\n#EXTINF:-1,Channel\nhttp://example.invalid/stream\n") == null);
    check(probe("#EXTM3UX\n#EXT-X-TARGETDURATION:6\n") == null);
    check(probe("#EXTM3U\n#EXT-X-TARGETDUR") == null);
    check(probe("#EXTM3U\n#EXT-X-UNKNOWN:6\n") == null);
    check(probe("prefix #EXTM3U\n#EXT-X-TARGETDURATION:6\n") == null);
    check(ContentTypeProbe.DASH.equals(probe("<?xml version=\"1.0\"?>\n<!-- comment -->\n<MPD xmlns=\"urn:mpeg:dash:schema:mpd:2011\">")));
    check(ContentTypeProbe.DASH.equals(probe("<MPD/>")));
    check(ContentTypeProbe.SS.equals(probe("\ufeff<SmoothStreamingMedia MajorVersion=\"2\">")));
    check(ContentTypeProbe.DASH.equals(probe("<?xml version=\"1.0\"?><MPD>".getBytes(StandardCharsets.UTF_16), EMPTY)));
    check(probe("<MPD") == null);
    check(probe("<MPDFoo/>") == null);
    check(probe("<html><MPD/></html>") == null);
    check(probe("<!-- <MPD/> --> <other/>") == null);
    check(probe("<!DOCTYPE MPD SYSTEM \"file:///fixture\"><MPD/>") == null);
    check(probe("<!-- never closed <MPD/>") == null);
    check(probe(new byte[] {0, 0, 0, 20, 'f', 't', 'y', 'p'}, EMPTY) == null);
    check(ContentTypeProbe.HLS.equals(probe(new byte[0], header("application/vnd.apple.mpegurl"))));
    check(ContentTypeProbe.DASH.equals(probe(new byte[0], header("application/dash+xml; charset=UTF-8", "APPLICATION/DASH+XML"))));
    check(probe(new byte[0], header("application/dash+xml", "application/x-mpegURL")) == null);
    check(probe(new byte[0], header("application/dash+xml", "text/html")) == null);
    Map<String, List<String>> conflicting = new LinkedHashMap<>();
    conflicting.put("Content-Type", Collections.singletonList("application/dash+xml"));
    conflicting.put("content-type", Collections.singletonList("application/x-mpegurl"));
    check(ContentTypeProbe.HLS.equals(probe(utf8("#EXTM3U\n#EXT-X-TARGETDURATION:6\n"), conflicting)));
    ShortReads zero = new ShortReads(new byte[8192], 3);
    check(ContentTypeProbe.SS.equals(ContentTypeProbe.read(zero, header("application/vnd.ms-sstr+xml"), () -> false)) && zero.read == 0);
    ShortReads split = new ShortReads(utf8("<?xml version=\"1.0\"?><MPD>"), 1);
    check(ContentTypeProbe.DASH.equals(ContentTypeProbe.read(split, EMPTY, () -> false)) && split.read == 26);
    byte[] longUnknown = new byte[8192]; Arrays.fill(longUnknown, (byte) ' ');
    byte[] suffix = utf8("<MPD/>"); System.arraycopy(suffix, 0, longUnknown, 4096, suffix.length);
    ShortReads bounded = new ShortReads(longUnknown, 37);
    check(ContentTypeProbe.read(bounded, EMPTY, () -> false) == null && bounded.read == 4096);
    try { ContentTypeProbe.read(new InputStream() {
      @Override public int read() { return 0; }
      @Override public int read(byte[] b, int off, int len) { return 0; }
    }, EMPTY, () -> false); throw new AssertionError("zero read accepted"); }
    catch (IOException expected) { check(!(expected instanceof InterruptedIOException)); }
    try { ContentTypeProbe.read(new ByteArrayInputStream(new byte[0]), header("application/dash+xml"), () -> true);
      throw new AssertionError("canceled header accepted"); }
    catch (InterruptedIOException expected) { checks++; }
    AtomicBoolean canceled = new AtomicBoolean(); CountDownLatch entered = new CountDownLatch(1), release = new CountDownLatch(1);
    FutureTask<Boolean> late = new FutureTask<>(() -> {
      try {
        ContentTypeProbe.read(new InputStream() {
          @Override public int read() { throw new AssertionError("single-byte read"); }
          @Override public int read(byte[] b, int off, int len) throws IOException {
            entered.countDown();
            try { await(release); } catch (InterruptedException e) { throw new IOException(e); }
            byte[] data = utf8("<MPD/>"); System.arraycopy(data, 0, b, off, data.length); return data.length;
          }
        }, EMPTY, canceled::get);
        return false;
      } catch (InterruptedIOException expected) { return true; }
    });
    Thread worker = new Thread(late, "probe-cancellation-fixture"); worker.start();
    try { await(entered); canceled.set(true); release.countDown(); check(late.get(5, TimeUnit.SECONDS)); }
    finally { release.countDown(); worker.join(5000); }
    check(!worker.isAlive());
    System.out.println("PASS_CONTENT_TYPE_PROBE_LOCAL " + checks + " BOUNDED_IO_NOT_ANDROID_SOURCE");
  }
}
