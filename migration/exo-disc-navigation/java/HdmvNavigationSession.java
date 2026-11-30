// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import java.io.Closeable;
import java.io.File;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.Objects;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

/** A genuine local libbluray HDMV session. It neither decodes nor renders video. */
public final class HdmvNavigationSession implements Closeable {
  public enum Action { MENU, POPUP, UP, DOWN, LEFT, RIGHT, SELECT }
  public static final int READ_LIMIT = 6144;
  private static final int EVENT_PLAYLIST_STOP = 22;
  private static final int EVENT_DISCONTINUITY = 23;
  private static final int EVENT_SEEK = 24;
  private final AtomicLong handle;
  private final Object readLock = new Object();
  private final Object activity = new Object();
  private final Object menuLock = new Object();
  private final AtomicReference<HdmvMenuFrame> latestMenuFrame = new AtomicReference<>();
  private final File source;
  private final int[] nativeEvent = new int[2];

  static { System.loadLibrary("fingmi_disc"); }

  public HdmvNavigationSession(File source) throws IOException {
    Objects.requireNonNull(source, "source");
    File absolute = source.getAbsoluteFile();
    File canonical = source.getCanonicalFile();
    if (!absolute.equals(canonical) || (!canonical.isFile() && !canonical.isDirectory())) {
      throw new IOException("DISC_CANONICAL_LOCAL_INPUT_REQUIRED");
    }
    this.source = canonical;
    this.handle = new AtomicLong();
    long id = open0(canonical.getPath().getBytes(StandardCharsets.UTF_8));
    if (id <= 0) throw new IOException("DISC_OPEN_FAILED");
    this.handle.set(id);
  }

  public File getSource() { return source; }
  public static String getBackendVersion() { return version0(); }
  public boolean isClosed() { return handle.get() == 0; }

  /** Exactly one event from the same native read, not a menu-success inference. */
  public ReadResult read(byte[] target) throws IOException {
    Objects.requireNonNull(target, "target");
    if (target.length < READ_LIMIT) throw new IllegalArgumentException("read buffer must be >=6144");
    synchronized (readLock) {
      long id = current();
      int count = read0(id, target, READ_LIMIT, nativeEvent);
      if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
      return new ReadResult(count, nativeEvent[0], nativeEvent[1]);
    }
  }

  /** True means native command acceptance only. UO restrictions remain upstream's. */
  public boolean send(Action action, long presentationTimeUs) throws IOException {
    return sendAtSourcePts(action, presentationTimeUs == -1 ? -1 : to90k(presentationTimeUs));
  }

  /** Command uses the actual source MPEG PTS, not player position. */
  public boolean sendAtSourcePts(Action action, long pts90k) throws IOException {
    Objects.requireNonNull(action, "action");
    long id = current();
    boolean accepted = action0(id, action.ordinal(), pts90k == -1 ? -1 : requirePts(pts90k));
    if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
    synchronized (activity) { activity.notifyAll(); }
    return accepted;
  }

  /** Interruptible wait after a zero-byte read. Never spin on BD_EVENT_IDLE. */
  public void awaitActivity() throws IOException {
    synchronized (activity) {
      current();
      try { activity.wait(20); }
      catch (InterruptedException e) {
        Thread.currentThread().interrupt();
        throw new InterruptedIOException("DISC_READ_INTERRUPTED");
      }
      current();
    }
  }

  /** Source MPEG PTS (90 kHz), never normalized player/playlist position. */
  public void updateSourceClock(long pts90k) throws IOException {
    long id = current();
    clock0(id, requirePts(pts90k));
    if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
  }

  /** Complete IG frame due on that source clock; null means no new frame. */
  public HdmvMenuFrame pollMenuFrame(long pts90k) throws IOException {
    synchronized (menuLock) {
      long id = current();
      int[] frame = menuFrame0(id, pts90k == -1 ? -1 : requirePts(pts90k));
      if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
      if (frame == null) return null;
      HdmvMenuFrame next = new HdmvMenuFrame(this, frame);
      latestMenuFrame.set(next);
      if (handle.get() != id) {
        latestMenuFrame.compareAndSet(next, null);
        throw new InterruptedIOException("DISC_SESSION_RETIRED");
      }
      return next;
    }
  }

  /** Coordinates in the actual disc graphics space, not window coordinates. */
  public boolean sendPointer(long pts90k, int x, int y, boolean click) throws IOException {
    long id = current();
    boolean accepted = pointer0(id, requirePts(pts90k), x, y, click);
    if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
    return accepted;
  }

  void invalidateMenuFrame() { latestMenuFrame.set(null); }

  void discardPresentation() throws IOException {
    synchronized (menuLock) {
      long id = current();
      invalidateMenuFrame();
      discardPresentation0(id);
      if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
    }
  }

  /** Native checked playlist-time seek; never substitute a raw byte seek. */
  boolean seekPlaylistTimeUs(long timeUs) throws IOException {
    long id = current();
    invalidateMenuFrame();
    boolean accepted = seek0(id, to90k(timeUs));
    if (handle.get() != id) throw new InterruptedIOException("DISC_SESSION_RETIRED");
    return accepted;
  }

  boolean isCurrentMenuFrame(HdmvMenuFrame frame) { return !isClosed() && latestMenuFrame.get() == frame; }

  private static long requirePts(long pts) {
    if (pts < 0 || pts >= (1L << 33)) throw new IllegalArgumentException("invalid MPEG source PTS");
    return pts;
  }

  private long current() throws IOException {
    long id = handle.get();
    if (id <= 0) throw new InterruptedIOException("DISC_SESSION_CLOSED");
    return id;
  }

  private static long to90k(long us) {
    if (us < 0) throw new IllegalArgumentException("negative playback time");
    // Overflow-safe integer conversion; floor once, not once per millisecond.
    return (us / 100) * 9 + (us % 100) * 9 / 100;
  }

  @Override public void close() {
    long id = handle.getAndSet(0);
    latestMenuFrame.set(null);
    synchronized (activity) { activity.notifyAll(); }
    if (id != 0) close0(id);
  }

  public static final class ReadResult {
    public final int bytes;
    public final int event;
    public final int parameter;
    ReadResult(int bytes, int event, int parameter) {
      this.bytes = bytes; this.event = event; this.parameter = parameter;
    }
    public boolean requiresDemuxReset() {
      return event == EVENT_PLAYLIST_STOP || event == EVENT_DISCONTINUITY || event == EVENT_SEEK;
    }
  }

  private static native String version0();
  private static native long open0(byte[] path) throws IOException;
  private static native int read0(long handle, byte[] target, int length, int[] event) throws IOException;
  private static native boolean action0(long handle, int action, long pts90k) throws IOException;
  private static native int[] menuFrame0(long handle, long pts90k) throws IOException;
  private static native void clock0(long handle, long pts90k) throws IOException;
  private static native boolean pointer0(long handle, long pts90k, int x, int y, boolean click) throws IOException;
  private static native void discardPresentation0(long handle) throws IOException;
  private static native boolean seek0(long handle, long playlistTicks90k) throws IOException;
  private static native void close0(long handle);
}
