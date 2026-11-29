// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;

/** Reads a complete bounded subtitle sample, never a silently clipped sample. */
final class SubtitleFileBytes {
  static void checkInterrupted() throws InterruptedIOException {
    if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException("Subtitle read interrupted");
  }

  // null indicates over budget. Ownership and closing remain with the caller.
  static byte[] read(InputStream input, int limit) throws IOException {
    if (limit <= 0 || limit == Integer.MAX_VALUE) throw new IllegalArgumentException("byte budget");
    ByteArrayOutputStream output = new ByteArrayOutputStream(Math.min(limit, 8192));
    byte[] buffer = new byte[8192];
    while (true) {
      checkInterrupted();
      int count = input.read(buffer, 0, Math.min(buffer.length, limit - output.size() + 1));
      checkInterrupted();
      if (count == -1) return output.toByteArray();
      if (count <= 0 || count > Math.min(buffer.length, limit - output.size() + 1)) {
        throw new IOException("Invalid subtitle read result");
      }
      if (count > limit - output.size()) return null;
      output.write(buffer, 0, count);
    }
  }
}
