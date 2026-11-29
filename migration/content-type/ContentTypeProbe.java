// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source;

import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.function.BooleanSupplier;

/** Bounded, read-only manifest identification for ambiguous HTTP media. */
final class ContentTypeProbe {
  static final int MAX_BYTES = 4096;
  static final String HLS = "application/x-mpegURL";
  static final String DASH = "application/dash+xml";
  static final String SS = "application/vnd.ms-sstr+xml";

  static String manifestMime(String value) {
    if (value == null) return null;
    String mime = value.split(";", 2)[0].trim().toLowerCase(Locale.ROOT);
    switch (mime) {
      case "application/x-mpegurl":
      case "application/vnd.apple.mpegurl":
      case "audio/mpegurl":
      case "audio/x-mpegurl": return HLS;
      case "application/dash+xml": return DASH;
      case "application/vnd.ms-sstr+xml": return SS;
      default: return null;
    }
  }

  static boolean ambiguousMime(String value) {
    if (value == null || value.trim().isEmpty()) return true;
    String mime = value.split(";", 2)[0].trim().toLowerCase(Locale.ROOT);
    return mime.equals("application/octet-stream") || mime.equals("binary/octet-stream")
        || mime.equals("text/plain") || mime.equals("application/xml") || mime.equals("text/xml");
  }

  private static String header(Map<String, List<String>> headers) {
    String result = null;
    for (Map.Entry<String, List<String>> entry : headers.entrySet()) {
      if (!"Content-Type".equalsIgnoreCase(entry.getKey()) || entry.getValue() == null) continue;
      for (String value : entry.getValue()) {
        String mime = manifestMime(value);
        if (mime == null || (result != null && !result.equals(mime))) return null;
        result = mime;
      }
    }
    return result;
  }

  private static void checkCanceled(BooleanSupplier canceled) throws InterruptedIOException {
    if (canceled.getAsBoolean()) throw new InterruptedIOException("Media type probe canceled");
  }

  static String read(InputStream input, Map<String, List<String>> headers, BooleanSupplier canceled)
      throws IOException {
    checkCanceled(canceled);
    String mime = header(headers);
    if (mime != null) return mime;
    byte[] bytes = new byte[MAX_BYTES];
    int size = 0;
    while (size < bytes.length) {
      checkCanceled(canceled);
      int request = Math.min(512, bytes.length - size);
      int count = input.read(bytes, size, request);
      checkCanceled(canceled);
      if (count == -1) break;
      if (count <= 0 || count > request) throw new IOException("Invalid media probe read");
      size += count;
      mime = sniff(bytes, size);
      if (mime != null) return mime;
    }
    return null;
  }

  private static String sniff(byte[] bytes, int size) {
    String text;
    if (size >= 2 && ((bytes[0] == (byte) 0xff && bytes[1] == (byte) 0xfe)
        || (bytes[0] == (byte) 0xfe && bytes[1] == (byte) 0xff))) {
      text = new String(bytes, 0, size & ~1, StandardCharsets.UTF_16);
    } else {
      text = new String(bytes, 0, size, StandardCharsets.UTF_8);
    }
    int start = skipWhitespace(text, text.startsWith("\ufeff") ? 1 : 0);
    if (text.startsWith("#EXTM3U", start)) {
      int end = start + 7;
      if (end >= text.length() || (text.charAt(end) != '\n' && text.charAt(end) != '\r')) return null;
      // Ordinary M3U channel lists are not necessarily HLS manifests.
      for (String line : text.substring(end).split("\\r?\\n")) {
        int colon = line.indexOf(':');
        // These tags distinguish actual HLS master/media playlists; do not
        // accept an arbitrary #EXT-X- prefix from an incomplete read.
        if (colon > 0) {
          String tag = line.substring(0, colon);
          if (tag.equals("#EXT-X-STREAM-INF") || tag.equals("#EXT-X-I-FRAME-STREAM-INF")
              || tag.equals("#EXT-X-TARGETDURATION") || tag.equals("#EXT-X-MEDIA")
              || tag.equals("#EXT-X-MEDIA-SEQUENCE")) return HLS;
        }
      }
      return null;
    }
    // Only inspect the first XML root; never resolve entities, DTDs or external resources.
    while (true) {
      if (text.startsWith("<?xml", start) && start + 5 < text.length()
          && Character.isWhitespace(text.charAt(start + 5))) {
        int end = text.indexOf("?>", start + 5);
        if (end < 0) return null;
        start = skipWhitespace(text, end + 2);
      } else if (text.startsWith("<!--", start)) {
        int end = text.indexOf("-->", start + 4);
        if (end < 0) return null;
        start = skipWhitespace(text, end + 3);
      } else break;
    }
    if (root(text, start, "MPD")) return DASH;
    if (root(text, start, "SmoothStreamingMedia")) return SS;
    return null;
  }

  private static int skipWhitespace(String text, int index) {
    while (index < text.length()) {
      char ch = text.charAt(index);
      if (ch != ' ' && ch != '\t' && ch != '\r' && ch != '\n') break;
      index++;
    }
    return index;
  }

  private static boolean root(String text, int start, String name) {
    int end = start + 1 + name.length();
    if (!text.startsWith("<" + name, start) || end >= text.length()) return false;
    char ch = text.charAt(end);
    return ch == '>' || ch == '/' || ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n';
  }
}
