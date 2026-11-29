// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.media;

import android.net.Uri;
import androidx.annotation.Nullable;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.ProgressiveIsoCache;
import is.xyz.mpv.MPVLib;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;

/** One app-owned, read-only ISO transport registration, not a disc navigator. */
@UnstableApi
public final class MpvDiscStream implements AutoCloseable {
  private static final int WINDOW = 128 * 1024;
  private final DataSource.Factory factory;
  private final Uri source;
  private final String key = "media3iso://" + UUID.randomUUID() + "/disc.iso";
  private final Set<Cursor> cursors = new HashSet<>();
  private boolean retired;

  private MpvDiscStream(DataSource.Factory factory, Uri source) {
    this.factory = factory;
    this.source = source;
  }

  /** Same explicit MIME/extension recognition; leave non-HTTP and ordinary playback alone. */
  static boolean matches(Uri uri, boolean forceIso) {
    String scheme = uri.getScheme();
    if (!uri.isHierarchical() || !("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))) {
      return false;
    }
    String path = uri.getEncodedPath();
    return forceIso || (path != null && path.toLowerCase(Locale.ROOT).endsWith(".iso"));
  }

  static MpvDiscStream register(DataSource.Factory factory, Uri source) {
    MpvDiscStream stream = new MpvDiscStream(factory, source);
    MPVLib.registerStream(stream.key, stream::open);
    return stream;
  }

  Uri uri() {
    return Uri.parse(key);
  }

  @Nullable
  private MPVLib.Stream open() {
    Cursor cursor;
    synchronized (this) {
      if (retired) return null;
      cursor = new Cursor();
      cursors.add(cursor);
    }
    // Never hold the registration lock during open/read/close. Native may
    // probe Blu-ray and DVD with separate cursors, or cancel on another thread.
    if (cursor.probe()) return cursor;
    cursor.close();
    return null;
  }

  @Override
  public synchronized void close() {
    if (retired) return;
    retired = true;
    MPVLib.unregisterStream(key);
    for (Cursor cursor : cursors) cursor.cancel();
    // Native owns close_fn. Do not concurrently close a DataSource in use.
    cursors.clear();
  }

  private synchronized void remove(Cursor cursor) {
    cursors.remove(cursor);
  }

  private final class Cursor implements MPVLib.Stream {
    private volatile boolean cancelled;
    private long length = -1;
    private long position;
    private long windowStart = -1;
    private int windowLength;
    @Nullable private byte[] window;

    // Use the same per-factory ISO range namespace for the length probe and
    // sector bytes. Never read an ordinary shared URL-keyed cache for this path.
    private DataSource newSource() {
      return ProgressiveIsoCache.createSectorDataSource(factory, source);
    }

    synchronized boolean probe() {
      if (cancelled) return false;
      try {
        DataSource data = newSource();
        try {
          if (cancelled) return false;
          length = data.open(new DataSpec.Builder().setUri(source).build());
        } finally {
          data.close();
        }
        return !cancelled && length > 0;
      } catch (IOException | RuntimeException e) {
        return false;
      }
    }

    @Override
    public synchronized int read(ByteBuffer target) {
      if (cancelled || length <= 0 || target.isReadOnly()) return -1;
      if (!target.hasRemaining() || position == length) return 0;
      try {
        if (window == null || windowStart < 0 || position < windowStart
            || position - windowStart >= windowLength) {
          fillWindow();
        }
        if (cancelled) return -1;
        int offset = (int) (position - windowStart);
        int count = Math.min(target.remaining(), windowLength - offset);
        if (count <= 0) return -1;
        int targetStart = target.position();
        target.put(window, offset, count);
        if (cancelled) {
          target.position(targetStart);
          return -1; // Native ignores the buffer on error.
        }
        position += count;
        return count;
      } catch (IOException | RuntimeException e) {
        // Errors and short upstream data are not native EOF. No cursor advance
        // or partially published window on failure. A later read may retry.
        windowStart = -1;
        windowLength = 0;
        return -1;
      }
    }

    private void fillWindow() throws IOException {
      long start = position / WINDOW * WINDOW;
      int wanted = (int) Math.min(WINDOW, length - start);
      if (cancelled || wanted <= 0) throw new IOException("ISO stream unavailable");
      if (window == null) window = new byte[WINDOW];
      windowStart = -1;
      windowLength = 0;
      DataSource data = newSource();
      try {
        if (cancelled) throw new IOException("ISO stream cancelled");
        data.open(new DataSpec.Builder().setUri(source).setPosition(start).setLength(wanted).build());
        int total = 0;
        while (total < wanted) {
          if (cancelled) throw new IOException("ISO stream cancelled");
          int read = data.read(window, total, wanted - total);
          if (read <= 0 || read > wanted - total) throw new IOException("ISO range incomplete");
          total += read;
        }
      } finally {
        data.close();
      }
      if (cancelled) throw new IOException("ISO stream cancelled");
      windowStart = start;
      windowLength = wanted;
    }

    @Override
    public synchronized long seek(long offset) {
      if (cancelled || length <= 0 || offset < 0 || offset > length) return -1;
      position = offset;
      return offset;
    }

    @Override
    public synchronized long size() {
      return cancelled ? -1 : length;
    }

    @Override
    public void cancel() {
      // Generic Media3 DataSource has no concurrent cancel contract. Discard
      // late I/O and return errors; the active call retains its configured
      // upstream timeout. Do not race close() against open()/read().
      cancelled = true;
    }

    @Override
    public synchronized void close() {
      cancel();
      window = null;
      windowStart = -1;
      windowLength = 0;
      remove(this);
    }
  }
}
