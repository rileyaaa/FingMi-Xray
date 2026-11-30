// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import android.net.Uri;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.datasource.BaseDataSource;
import androidx.media3.datasource.DataSpec;
import java.io.File;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.Objects;

/**
 * Exo transport for one explicit HDMV navigation session. Not a stock-ISO replacement.
 * A controller must own the sink, demux resets, menu overlays and the presentation clock.
 * Until that controller is implemented, this class must not replace IsoMediaSource.
 */
public final class HdmvNavigationDataSource extends BaseDataSource {
  public interface EventSink {
    /** Loader thread. The consumer must reject callbacks from a retired source. */
    void onEvent(HdmvNavigationDataSource owner, HdmvNavigationSession.ReadResult event)
        throws IOException;
  }

  private final File authorizedSource;
  private final EventSink sink;
  private final M2tsPacketReader packets = new M2tsPacketReader();
  private final byte[] input = new byte[HdmvNavigationSession.READ_LIMIT];
  @Nullable private HdmvNavigationSession session;
  @Nullable private Uri uri;
  @Nullable private IOException terminalError;
  private boolean consumed;
  private boolean started;
  private int offset, count;
  private long remaining;

  public HdmvNavigationDataSource(File authorizedSource, EventSink sink) {
    super(false);
    this.authorizedSource = Objects.requireNonNull(authorizedSource, "authorizedSource");
    this.sink = Objects.requireNonNull(sink, "sink");
  }

  @Override public long open(DataSpec spec) throws IOException {
    if (consumed) throw new IOException("DISC_SOURCE_ONE_SHOT");
    consumed = true;
    transferInitializing(spec);
    if (!Uri.fromFile(authorizedSource.getAbsoluteFile()).equals(spec.uri))
      throw new IOException("DISC_SOURCE_URI_MISMATCH");
    if (spec.position != 0) throw new IOException("DISC_BYTE_SEEK_REQUIRES_NAVIGATION_HANDOFF");
    remaining = spec.length;
    if (remaining < 0 && remaining != C.LENGTH_UNSET)
      throw new IOException("DISC_INVALID_REQUEST_LENGTH");
    session = new HdmvNavigationSession(authorizedSource);
    uri = spec.uri;
    started = true;
    try { transferStarted(spec); }
    catch (RuntimeException | Error e) {
      session.close();
      throw e;
    }
    return remaining;
  }

  @Override public int read(byte[] output, int outOffset, int length) throws IOException {
    if (outOffset < 0 || length < 0 || outOffset > output.length || length > output.length - outOffset)
      throw new IndexOutOfBoundsException();
    if (length == 0) return 0;
    if (terminalError != null) throw terminalError;
    HdmvNavigationSession active = session;
    if (!started || active == null || active.isClosed())
      throw new InterruptedIOException("DISC_SOURCE_CLOSED");
    if (remaining == 0) return C.RESULT_END_OF_INPUT;
    int requested = remaining == C.LENGTH_UNSET ? length : (int) Math.min(length, remaining);
    try {
      while (true) {
        if (active.isClosed()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
        int bytes = packets.drain(output, outOffset, requested);
        if (bytes > 0) {
          if (remaining != C.LENGTH_UNSET) remaining -= bytes;
          bytesTransferred(bytes);
          return bytes;
        }
        if (offset < count) {
          offset += packets.push(input, offset, count - offset);
          continue;
        }
        HdmvNavigationSession.ReadResult result = active.read(input);
        offset = 0;
        count = result.bytes;
        if (result.event != 0) sink.onEvent(this, result);
        if (active.isClosed()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
        if (result.requiresDemuxReset()) {
          packets.reset();
          throw new DiscontinuityException(result.event, result.parameter);
        }
        // A zero-byte native read is an event/idle boundary, never invented EOF.
        if (count == 0) active.awaitActivity();
      }
    } catch (IOException e) {
      terminalError = e;
      active.close();
      throw e;
    } catch (RuntimeException | Error e) {
      active.close();
      throw e;
    }
  }

  public boolean send(HdmvNavigationSession.Action action, long presentationTimeUs) throws IOException {
    HdmvNavigationSession active = session;
    if (active == null) throw new IOException("DISC_SOURCE_NOT_OPEN");
    return active.send(action, presentationTimeUs);
  }

  @Nullable @Override public Uri getUri() { return uri; }

  @Override public void close() {
    HdmvNavigationSession old = session;
    session = null;
    if (old != null) old.close();
    uri = null;
    offset = count = 0;
    packets.reset();
    if (started) {
      started = false;
      transferEnded();
    }
  }

  public static final class DiscontinuityException extends IOException {
    private static final long serialVersionUID = 1L;
    public final int event, parameter;
    DiscontinuityException(int event, int parameter) {
      super("DISC_NATIVE_DEMUX_RESET_REQUIRED");
      this.event = event;
      this.parameter = parameter;
    }
  }
}
