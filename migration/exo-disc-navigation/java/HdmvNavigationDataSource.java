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

  @Nullable private final HdmvNavigationOwner owner;
  private final Object standaloneControl = new Object();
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
  private boolean dataDelivered;
  private final AtomicBoolean consumed = new AtomicBoolean();
  private boolean closing;
  private boolean started;
  private int offset, count;
  private long remaining;

  public HdmvNavigationDataSource(File authorizedSource, EventSink sink) {
    this(null, authorizedSource, sink);
  }

  HdmvNavigationDataSource(@Nullable HdmvNavigationOwner owner, File authorizedSource, EventSink sink) {
    super(false);
    this.owner = owner;
    this.authorizedSource = Objects.requireNonNull(authorizedSource, "authorizedSource");
    this.sink = Objects.requireNonNull(sink, "sink");
  }

  @Override public synchronized long open(DataSpec spec) throws IOException {
    if (!consumed.compareAndSet(false, true)) throw new IOException("DISC_SOURCE_ONE_SHOT");
    if (cancelled.get()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    try { transferInitializing(spec); }
    catch (RuntimeException | Error failure) {
      failTransferCallback(failure);
      throw failure;
    }
    if (!Uri.fromFile(authorizedSource.getAbsoluteFile()).equals(spec.uri))
      throw new IOException("DISC_SOURCE_URI_MISMATCH");
    if (spec.position != 0) throw new IOException("DISC_BYTE_SEEK_REQUIRES_NAVIGATION_HANDOFF");
    remaining = spec.length;
    if (remaining < 0 && remaining != C.LENGTH_UNSET)
      throw new IOException("DISC_INVALID_REQUEST_LENGTH");
    if (owner != null && remaining != C.LENGTH_UNSET)
      throw new IOException("DISC_PERIOD_REQUIRES_UNBOUNDED_STREAM");
    HdmvNavigationSession opened = owner == null ? new HdmvNavigationSession(authorizedSource)
        : owner.sessionFor(this);
    session = opened;
    if (cancelled.get()) {
      if (owner == null) opened.close();
      throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    }
    uri = spec.uri;
    started = true;
    try { transferStarted(spec); }
    catch (RuntimeException | Error e) {
      fail(opened, e);
      throw e;
    }
    requireLive(opened);
    return remaining;
  }

  @Override public synchronized int read(byte[] output, int outOffset, int length) throws IOException {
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
        requireLive(active);
        int bytes = packets.drain(output, outOffset, requested);
        if (bytes > 0) {
          if (remaining != C.LENGTH_UNSET) remaining -= bytes;
          if (cancelled.get() || active.isClosed())
            throw new InterruptedIOException("DISC_SOURCE_RETIRED");
          dataDelivered = true;
          bytesTransferred(bytes);
          requireLive(active);
          return bytes;
        }
        if (offset < count) {
          offset += packets.push(input, offset, count - offset);
          continue;
        }
        HdmvNavigationSession.ReadResult result = active.read(input);
        offset = 0;
        count = result.bytes;
        requireLive(active);
        if (owner != null && owner.observe(this, result, dataDelivered) != null) {
          packets.reset();
          throw new DiscontinuityException(result.event, result.parameter);
        }
        if (result.event != 0) sink.onEvent(this, result);
        requireLive(active);
        if (owner == null && result.requiresDemuxReset()) {
          packets.reset();
          throw new DiscontinuityException(result.event, result.parameter);
        }
        // A zero-byte native read is an event/idle boundary, never invented EOF.
        if (count == 0) active.awaitActivity();
      }
    } catch (IOException e) {
      terminalError = e;
      fail(active, e);
      throw e;
    } catch (RuntimeException | Error e) {
      fail(active, e);
      throw e;
    }
  }

  public boolean send(HdmvNavigationSession.Action action, long presentationTimeUs) throws IOException {
    synchronized (controlLock()) {
      HdmvNavigationSession active = controlSession();
      boolean accepted = active.send(action, presentationTimeUs);
      requireLive(active);
      return accepted;
    }
  }

  /** These controls are valid only for the current open VM and demux generation. */
  public void updateSourceClock(long pts90k) throws IOException {
    synchronized (controlLock()) { controlSession().updateSourceClock(pts90k); }
  }
  @Nullable public HdmvMenuFrame pollMenuFrame(long pts90k) throws IOException {
    synchronized (controlLock()) {
      HdmvMenuFrame frame = controlSession().pollMenuFrame(pts90k);
      if (frame != null && !ownsMenuFrame(frame)) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
      return frame;
    }
  }
  public boolean sendAtSourcePts(HdmvNavigationSession.Action action, long pts90k) throws IOException {
    synchronized (controlLock()) {
      HdmvNavigationSession active = controlSession();
      boolean accepted = active.sendAtSourcePts(action, pts90k);
      requireLive(active);
      return accepted;
    }
  }
  public boolean sendPointer(long pts90k, int x, int y, boolean click) throws IOException {
    synchronized (controlLock()) {
      HdmvNavigationSession active = controlSession();
      boolean accepted = active.sendPointer(pts90k, x, y, click);
      requireLive(active);
      return accepted;
    }
  }
  public boolean ownsMenuFrame(HdmvMenuFrame frame) {
    HdmvNavigationSession active = session;
    return !cancelled.get() && active != null && frame != null && frame.belongsTo(active)
        && (owner == null || owner.isCurrentTransport(this));
  }
  private Object controlLock() { return owner == null ? standaloneControl : owner; }
  private HdmvNavigationSession controlSession() throws IOException {
    HdmvNavigationSession active = session;
    if (cancelled.get()) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    if (active == null) throw new IOException("DISC_SOURCE_NOT_OPEN");
    requireLive(active);
    return active;
  }
  private void requireLive(HdmvNavigationSession active) throws IOException {
    if (cancelled.get() || active.isClosed() || (owner != null && !owner.isCurrentTransport(this)))
      throw new InterruptedIOException("DISC_SOURCE_RETIRED");
  }
  private void fail(HdmvNavigationSession active, Throwable failure) {
    if (owner == null) active.close();
    else owner.failed(this, failure);
  }

  boolean isCancelled() { return cancelled.get(); }
  void retireFromOwner() { cancelled.set(true); }

  @Nullable @Override public Uri getUri() { return uri; }

  /** Retire from the controlling thread, without touching loader-owned buffers/listeners. */
  public void cancel() {
    cancelled.set(true);
    HdmvNavigationSession old = session;
    if (owner == null && old != null) old.close();
  }

  /** Loader-thread close (also permits reentrant close from EventSink). */
  @Override public synchronized void close() {
    if (closing) return;
    closing = true;
    consumed.set(true);
    cancel();
    session = null;
    uri = null;
    offset = count = 0;
    packets.reset();
    try {
      if (started) {
        started = false;
        transferEnded();
      }
    } catch (RuntimeException | Error failure) {
      // BaseDataSource.transferEnded() invokes listeners before clearing
      // its transfer state. A throwing listener is not a successful release.
      // Never let a pending transition reuse the VM after this failure.
      failTransferCallback(failure);
      throw failure;
    }
    if (owner != null) owner.loaderClosed(this);
  }

  /** Listener failures must never authorize reuse of a pending navigation VM. */
  private void failTransferCallback(Throwable failure) {
    if (owner != null) {
      try { owner.failed(this, failure); }
      catch (RuntimeException | Error cleanup) {
        if (cleanup != failure) failure.addSuppressed(cleanup);
      }
    }
  }

  /**
   * Called after MediaSource.releasePeriod. Never waits on an active loader
   * or runs its transfer callbacks. The CAS also covers never-opened periods.
   */
  public void periodReleased() {
    cancel();
    if (owner != null) {
      if (consumed.compareAndSet(false, true)) owner.loaderClosed(this);
      owner.periodReleased(this);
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
