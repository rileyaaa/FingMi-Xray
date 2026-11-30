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
import java.util.concurrent.atomic.AtomicBoolean;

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
  // cancel() may be invoked by the source owner while the loader is reading.
  // Packet buffers and transfer callbacks remain exclusively loader-owned.
  private final AtomicBoolean cancelled = new AtomicBoolean();
  @Nullable private volatile HdmvNavigationSession session;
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
    if (cancelled.get()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    transferInitializing(spec);
    if (!Uri.fromFile(authorizedSource.getAbsoluteFile()).equals(spec.uri))
      throw new IOException("DISC_SOURCE_URI_MISMATCH");
    if (spec.position != 0) throw new IOException("DISC_BYTE_SEEK_REQUIRES_NAVIGATION_HANDOFF");
    remaining = spec.length;
    if (remaining < 0 && remaining != C.LENGTH_UNSET)
      throw new IOException("DISC_INVALID_REQUEST_LENGTH");
    HdmvNavigationSession opened = new HdmvNavigationSession(authorizedSource);
    session = opened;
    if (cancelled.get()) {
      opened.close();
      throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    }
    uri = spec.uri;
    started = true;
    try { transferStarted(spec); }
    catch (RuntimeException | Error e) {
      opened.close();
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
    if (!started || active == null || active.isClosed() || cancelled.get())
      throw new InterruptedIOException("DISC_SOURCE_CLOSED");
    if (remaining == 0) return C.RESULT_END_OF_INPUT;
    int requested = remaining == C.LENGTH_UNSET ? length : (int) Math.min(length, remaining);
    try {
      while (true) {
        if (active.isClosed()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
        int bytes = packets.drain(output, outOffset, requested);
        if (bytes > 0) {
          if (remaining != C.LENGTH_UNSET) remaining -= bytes;
          if (cancelled.get() || active.isClosed())
            throw new InterruptedIOException("DISC_SOURCE_RETIRED");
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
    if (cancelled.get()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    if (active == null) throw new IOException("DISC_SOURCE_NOT_OPEN");
    return active.send(action, presentationTimeUs);
  }

  /** These controls are valid only for the current open VM, never a replacement source. */
  public void updateSourceClock(long pts90k) throws IOException { controlSession().updateSourceClock(pts90k); }
  @Nullable public HdmvMenuFrame pollMenuFrame(long pts90k) throws IOException {
    HdmvMenuFrame frame = controlSession().pollMenuFrame(pts90k);
    if (frame != null && !ownsMenuFrame(frame)) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    return frame;
  }
  public boolean sendAtSourcePts(HdmvNavigationSession.Action action, long pts90k) throws IOException {
    return controlSession().sendAtSourcePts(action, pts90k);
  }
  public boolean sendPointer(long pts90k, int x, int y, boolean click) throws IOException {
    return controlSession().sendPointer(pts90k, x, y, click);
  }
  public boolean ownsMenuFrame(HdmvMenuFrame frame) {
    HdmvNavigationSession active = session;
    return !cancelled.get() && active != null && frame != null && frame.belongsTo(active);
  }
  private HdmvNavigationSession controlSession() throws IOException {
    HdmvNavigationSession active = session;
    if (cancelled.get()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    if (active == null) throw new IOException("DISC_SOURCE_NOT_OPEN");
    return active;
  }

  @Nullable @Override public Uri getUri() { return uri; }

  /** Retire from the controlling thread, without touching loader-owned buffers/listeners. */
  public void cancel() {
    cancelled.set(true);
    HdmvNavigationSession old = session;
    if (old != null) old.close();
  }

  /** Loader-thread close (also permits reentrant close from EventSink). */
  @Override public void close() {
    cancel();
    session = null;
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
