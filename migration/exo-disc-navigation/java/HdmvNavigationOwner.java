// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import java.io.Closeable;
import java.io.File;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.Objects;
import java.util.concurrent.Executor;

/**
 * Owns one real disc VM across separately released, single-use demux transports.
 * A transition is an identity token, not permission to replay a stale byte offset.
 * The playback owner must release the previous MediaPeriod, then rebuild at zero
 * with a fresh extractor and the exact transition. No automatic native reopen.
 */
public final class HdmvNavigationOwner implements Closeable {
  private static final int TITLE = 5, PLAYLIST = 6;
  private final HdmvNavigationSession session;
  private HdmvNavigationDataSource active;
  private Transition pending;
  private boolean initialIssued, closed;
  private boolean loaderClosed, periodReleased;
  private boolean seenTitle, seenPlaylist;
  private int title, playlist;

  public HdmvNavigationOwner(File authorizedSource) throws IOException {
    session = new HdmvNavigationSession(authorizedSource);
  }

  public File getSource() { return session.getSource(); }
  public synchronized boolean isClosed() { return closed; }

  public synchronized HdmvNavigationDataSource initialTransport(HdmvNavigationDataSource.EventSink sink)
      throws IOException {
    requireOpen();
    if (initialIssued) throw new IOException("DISC_INITIAL_PERIOD_ALREADY_ISSUED");
    active = new HdmvNavigationDataSource(this, session.getSource(), sink);
    initialIssued = true;
    return active;
  }

  /** Check again on the consuming thread, not merely when posting a callback. */
  public synchronized boolean isCurrentTransport(HdmvNavigationDataSource source) {
    return !closed && active == source && pending == null && source != null && !source.isCancelled();
  }

  /** Deliver queued events only while their exact transport still owns the VM. */
  public HdmvNavigationDataSource.EventSink eventSink(Executor executor, EventListener listener) {
    Objects.requireNonNull(executor, "executor");
    Objects.requireNonNull(listener, "listener");
    return (source, event) -> executor.execute(() -> deliver(source, event, listener));
  }

  private synchronized void deliver(HdmvNavigationDataSource source,
      HdmvNavigationSession.ReadResult event, EventListener listener) {
    // Listener runs on the supplied serial consumer executor. It must not
    // wait for the loader or call back into a synchronous player release.
    if (isCurrentTransport(source)) listener.onEvent(source, event);
  }

  public interface EventListener {
    void onEvent(HdmvNavigationDataSource source, HdmvNavigationSession.ReadResult event);
  }

  public synchronized Transition getPendingTransition() { return pending; }

  public synchronized boolean isRebuildReady(Transition token) {
    return !closed && token != null && pending == token && active == null;
  }

  /**
   * Retire the loader first. The seek is executed only after its final close;
   * it uses playlist-relative time, not a renderer PTS or a TS byte offset.
   */
  public synchronized Transition requestSeek(HdmvNavigationDataSource source, long playlistTimeUs)
      throws IOException {
    if (playlistTimeUs < 0) throw new IllegalArgumentException("negative playlist time");
    requireCurrent(source);
    return transition(source, -1, 0, playlistTimeUs);
  }

  public synchronized HdmvNavigationDataSource rebuildTransport(Transition token,
      HdmvNavigationDataSource.EventSink sink) throws IOException {
    requireOpen();
    if (token == null || pending != token) throw new IOException("DISC_STALE_TRANSITION");
    if (active != null) throw new IOException("DISC_PREVIOUS_PERIOD_NOT_RELEASED");
    Objects.requireNonNull(sink, "sink");
    try {
      // Pending IG snapshots from the retired extractor cannot be reused on
      // a different clock. Keep the VM/work plane; require a fresh flush.
      session.discardPresentation();
      if (token.isSeek() && !session.seekPlaylistTimeUs(token.playlistTimeUs))
        throw new IOException("DISC_NATIVE_SEEK_REJECTED");
    } catch (IOException | RuntimeException | Error failure) {
      // The old extractor has been retired. Without a proved new position,
      // continuing from the old read head would silently skip buffered media.
      close();
      throw failure;
    }
    active = new HdmvNavigationDataSource(this, session.getSource(), sink);
    loaderClosed = periodReleased = false;
    pending = null;
    return active;
  }

  synchronized HdmvNavigationSession sessionFor(HdmvNavigationDataSource source) throws IOException {
    requireCurrent(source);
    return session;
  }

  /** Called by the single loader immediately after the actual bd_read_ext result. */
  synchronized Transition observe(HdmvNavigationDataSource source,
      HdmvNavigationSession.ReadResult event, boolean dataDelivered) throws IOException {
    requireCurrent(source);
    boolean titleChange = false, playlistChange = false;
    if (event.event == TITLE) {
      titleChange = seenTitle && title != event.parameter;
      if (titleChange) seenPlaylist = false;
      seenTitle = true;
      title = event.parameter;
    } else if (event.event == PLAYLIST) {
      playlistChange = seenPlaylist && playlist != event.parameter;
      seenPlaylist = true;
      playlist = event.parameter;
    }
    boolean reset = event.requiresDemuxReset();
    // A native read may return a jump event with bytes. The public API does
    // not say which side of the jump every byte belongs to. Do not drop them,
    // replay them in another period, or pretend this is a successful handoff.
    if ((titleChange || playlistChange || reset) && event.bytes != 0)
      throw new IOException("DISC_AMBIGUOUS_RESET_PAYLOAD");
    // Initial/queued reset events are harmless to a fresh, empty extractor.
    // An actual title change still needs a new logical period even before AV.
    if (titleChange || (dataDelivered && (playlistChange || reset)))
      return transition(source, event.event, event.parameter, -1);
    return null;
  }

  private Transition transition(HdmvNavigationDataSource source, int event, int parameter,
      long playlistTimeUs) {
    pending = Transition.create(event, parameter, playlistTimeUs);
    session.invalidateMenuFrame();
    source.retireFromOwner();
    return pending;
  }

  synchronized void failed(HdmvNavigationDataSource source, Throwable failure) {
    if (active != source || closed) return;
    if (pending != null && (failure instanceof HdmvNavigationDataSource.DiscontinuityException
        || failure instanceof InterruptedIOException)) return;
    close();
  }

  /** Invoked after the loader's transfer-end callback and buffer retirement. */
  synchronized void loaderClosed(HdmvNavigationDataSource source) {
    if (active != source) return;
    loaderClosed = true;
    finishRelease();
  }

  /** A closed DataSource alone is not a released MediaPeriod. */
  synchronized void periodReleased(HdmvNavigationDataSource source) {
    if (active != source) return;
    periodReleased = true;
    finishRelease();
  }

  private void finishRelease() {
    if (!loaderClosed || !periodReleased) return;
    active = null;
    if (pending == null) close();
  }

  private void requireOpen() throws IOException {
    if (closed || session.isClosed()) throw new InterruptedIOException("DISC_OWNER_CLOSED");
  }

  private void requireCurrent(HdmvNavigationDataSource source) throws IOException {
    requireOpen();
    if (!isCurrentTransport(source)) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
  }

  @Override public synchronized void close() {
    if (closed) return;
    closed = true;
    pending = null;
    if (active != null) active.retireFromOwner();
    active = null;
    session.close();
  }

  public static final class Transition {
    /** Actual native event/parameter; event -1 is an explicit seek request. */
    public final int event, parameter;
    public final long playlistTimeUs;
    private Transition(int event, int parameter, long playlistTimeUs) {
      this.event = event; this.parameter = parameter; this.playlistTimeUs = playlistTimeUs;
    }
    static Transition create(int event, int parameter, long playlistTimeUs) {
      return new Transition(event, parameter, playlistTimeUs);
    }
    public boolean isSeek() { return event == -1; }
  }
}
