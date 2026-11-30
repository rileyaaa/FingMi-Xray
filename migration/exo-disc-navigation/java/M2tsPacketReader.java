// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import java.io.IOException;

/** Lossless 192-byte M2TS -> 188-byte TS framing; never drops corruption silently. */
final class M2tsPacketReader {
  private final byte[] packet = new byte[192];
  private int inputBytes;
  private int outputIndex = 192;

  int push(byte[] input, int offset, int length) throws IOException {
    bounds(input.length, offset, length);
    if (outputIndex < 192) throw new IllegalStateException("unconsumed packet");
    int count = Math.min(length, 192 - inputBytes);
    System.arraycopy(input, offset, packet, inputBytes, count);
    inputBytes += count;
    if (inputBytes == 192) {
      if ((packet[4] & 255) != 0x47) throw new IOException("DISC_M2TS_SYNC_LOST");
      inputBytes = 0;
      outputIndex = 4;
    }
    return count;
  }

  int drain(byte[] output, int offset, int length) {
    bounds(output.length, offset, length);
    int count = Math.min(length, 192 - outputIndex);
    System.arraycopy(packet, outputIndex, output, offset, count);
    outputIndex += count;
    return count;
  }

  void finish() throws IOException {
    if (inputBytes != 0) throw new IOException("DISC_TRUNCATED_M2TS_PACKET");
  }

  private static void bounds(int size, int offset, int length) {
    if (offset < 0 || length < 0 || offset > size || length > size - offset)
      throw new IndexOutOfBoundsException();
  }

  void reset() { inputBytes = 0; outputIndex = 192; }
}
