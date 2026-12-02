// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.media;

import android.net.Uri;
import android.os.Bundle;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.util.Util;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import is.xyz.mpv.MPVLib;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/** Exact-request, read-only ordinary HTTP(S) file transport. No child-URL resolver. */
final class MpvProgressiveStream implements MpvStreamRegistration {
  private static final int MAX_READ = 64 * 1024;
  private static final Set<String> EXTENSIONS = new HashSet<>(Arrays.asList(
      "mp4", "mkv", "webm", "mov", "avi", "flv", "ts", "m2ts", "m4v",
      "mp3", "m4a", "flac", "wav", "ogg", "opus", "aac", "ac3", "eac3"));
  private static final Set<String> EXCLUDED = new HashSet<>(Arrays.asList(
      "iso", "m3u", "m3u8", "mpd", "ism", "isml", "pls", "cue"));
  private final DataSource.Factory factory;
  private final Uri source;
  private final Map<String, String> headers;
  private final String key;
  private final Set<Cursor> cursors = new HashSet<>();
  private boolean retired;

  private MpvProgressiveStream(DataSource.Factory factory, Uri source,
      Map<String, String> headers, String extension) {
    this.factory = factory;
    this.source = source;
    this.headers = Collections.unmodifiableMap(new LinkedHashMap<>(headers));
    key = "media3http://" + UUID.randomUUID() + "/media." + extension;
  }

  @Nullable
  static String extension(Uri uri, @Nullable String mime) {
    String scheme = uri.getScheme();
    if (!uri.isHierarchical() || uri.getHost() == null || uri.getUserInfo() != null
        || !("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))
        || Util.inferContentTypeForUriAndMimeType(uri, mime) != C.CONTENT_TYPE_OTHER)
      return null;
    String type = mime == null ? "" : mime.toLowerCase(Locale.ROOT);
    String byMime;
    switch (type) {
      case "": case "application/octet-stream": byMime = null; break;
      case "video/mp4": byMime = "mp4"; break;
      case "video/x-matroska": byMime = "mkv"; break;
      case "video/webm": byMime = "webm"; break;
      case "video/quicktime": byMime = "mov"; break;
      case "video/x-msvideo": byMime = "avi"; break;
      case "video/x-flv": byMime = "flv"; break;
      case "video/mp2t": byMime = "ts"; break;
      case "audio/mpeg": byMime = "mp3"; break;
      case "audio/mp4": byMime = "m4a"; break;
      case "audio/flac": case "audio/x-flac": byMime = "flac"; break;
      case "audio/wav": case "audio/x-wav": byMime = "wav"; break;
      case "audio/ogg": byMime = "ogg"; break;
      case "audio/opus": byMime = "opus"; break;
      case "audio/aac": byMime = "aac"; break;
      case "audio/ac3": byMime = "ac3"; break;
      case "audio/eac3": byMime = "eac3"; break;
      default: return null;
    }
    String path = uri.getLastPathSegment();
    int dot = path == null ? -1 : path.lastIndexOf('.');
    String ext = dot < 0 ? "" : path.substring(dot + 1).toLowerCase(Locale.ROOT);
    if (EXCLUDED.contains(ext)) return null;
    return EXTENSIONS.contains(ext) ? ext : byMime;
  }

  @Nullable
  static MpvProgressiveStream register(DataSource.Factory factory, Uri uri, MediaItem item) {
    if (item.localConfiguration == null || item.localConfiguration.drmConfiguration != null)
      return null;
    String ext = extension(uri, item.localConfiguration.mimeType);
    if (ext == null) return null;
    Map<String, String> headers = new LinkedHashMap<>();
    Bundle extras = item.requestMetadata.extras;
    if (extras != null) {
      for (String name : extras.keySet()) {
        String value = extras.getString(name);
        if (value != null && !value.isEmpty()) headers.put(name, value);
      }
    }
    MpvProgressiveStream registration = new MpvProgressiveStream(factory, uri, headers, ext);
    MPVLib.registerStream(registration.key, registration::open);
    return registration;
  }

  @Override public Uri uri() { return Uri.parse(key); }

  @Nullable private MPVLib.Stream open() {
    Cursor cursor;
    synchronized (this) {
      if (retired) return null;
      cursor = new Cursor();
      cursors.add(cursor);
    }
    if (cursor.start()) return cursor;
    cursor.close();
    return null;
  }

  @Override public void close() {
    Cursor[] pending;
    synchronized (this) {
      if (retired) return;
      retired = true;
      pending = cursors.toArray(new Cursor[0]);
      cursors.clear();
    }
    // Retire idle data now; active I/O owns its final close in endIo().
    // A later native close is harmless and must not be needed to free data.
    for (Cursor cursor : pending) cursor.close();
    MPVLib.unregisterStream(key);
  }

  private synchronized void remove(Cursor cursor) { cursors.remove(cursor); }

  private final class Cursor implements MPVLib.Stream {
    private volatile boolean cancelled;
    private volatile boolean closed;
    private boolean busy;
    @Nullable private DataSource activeRequest;
    @Nullable private DataSource data;
    private volatile long length = C.LENGTH_UNSET;
    private long position;
    private final byte[] buffer = new byte[MAX_READ];

    Cursor() {} // Avoid a synthetic private-constructor bridge on Java 8.

    private synchronized boolean beginIo() {
      if (cancelled || closed || busy) return false;
      busy = true;
      return true;
    }

    private void endIo() {
      DataSource retiredData = null;
      synchronized (this) {
        activeRequest = null;
        if (cancelled || closed) {
          retiredData = data;
          data = null;
        }
        busy = false;
      }
      closeSource(retiredData);
    }

    private synchronized boolean publishRequest(DataSource request) {
      if (cancelled || closed) return false;
      activeRequest = request;
      return true;
    }

    boolean start() {
      if (!beginIo()) return false;
      try { return openAt(0); }
      finally { endIo(); }
    }

    private boolean openAt(long offset) {
      if (cancelled || closed || offset < 0) return false;
      DataSource candidate = null;
      try {
        candidate = factory.createDataSource();
        if (!publishRequest(candidate)) return false;
        long remaining = candidate.open(new DataSpec.Builder().setUri(source)
            .setPosition(offset).setHttpRequestHeaders(headers).build());
        // Never turn a mislabeled playlist into a private child-URL resolver.
        for (Map.Entry<String, java.util.List<String>> h : candidate.getResponseHeaders().entrySet()) {
          if (!"content-type".equalsIgnoreCase(h.getKey()) || h.getValue() == null) continue;
          for (String value : h.getValue()) {
            if (value == null) continue;
            String type = value.toLowerCase(Locale.ROOT);
            if (type.contains("mpegurl") || type.contains("dash+xml")
                || type.contains("scpls") || type.contains("smoothstreaming"))
              throw new IOException("Not a single-file media response");
          }
        }
        if (cancelled || remaining < C.LENGTH_UNSET
            || (remaining >= 0 && offset > Long.MAX_VALUE - remaining))
          return false;
        long total = remaining == C.LENGTH_UNSET ? C.LENGTH_UNSET : offset + remaining;
        if (length != C.LENGTH_UNSET && total != C.LENGTH_UNSET && total != length)
          return false;
        DataSource old = data;
        if (total != C.LENGTH_UNSET) length = total;
        data = candidate;
        candidate = null;
        position = offset;
        closeSource(old);
        return !cancelled;
      } catch (IOException | RuntimeException e) {
        return false;
      } finally {
        closeSource(candidate);
      }
    }

    private void closeSource(@Nullable DataSource source) {
      if (source != null) try { source.close(); } catch (IOException | RuntimeException ignored) {}
    }

    private void closeData() {
      DataSource old = data;
      data = null;
      closeSource(old);
    }

    @Override public int read(ByteBuffer target) {
      if (target.isReadOnly() || !beginIo()) return -1;
      try { return readOwned(target); }
      finally { endIo(); }
    }

    private int readOwned(ByteBuffer target) {
      if (!target.hasRemaining() || (length != C.LENGTH_UNSET && position == length)) return 0;
      if (data == null && !openAt(position)) return -1;
      try {
        int wanted = Math.min(target.remaining(), buffer.length);
        if (length != C.LENGTH_UNSET) wanted = (int) Math.min(wanted, length - position);
        if (wanted <= 0) return -1;
        if (!publishRequest(data)) return -1;
        int count = data.read(buffer, 0, wanted);
        if (cancelled) return -1;
        if (count == C.RESULT_END_OF_INPUT) {
          if (length == C.LENGTH_UNSET || position == length) return 0;
          closeData();
          return -1;
        }
        if (count <= 0 || count > wanted || position > Long.MAX_VALUE - count) {
          closeData();
          return -1;
        }
        int initial = target.position();
        target.put(buffer, 0, count);
        if (cancelled) {
          target.position(initial);
          return -1;
        }
        position += count;
        return count;
      } catch (IOException | RuntimeException e) {
        closeData();
        return -1;
      }
    }

    @Override public long seek(long offset) {
      if (offset < 0 || !beginIo()) return -1;
      try {
        if (offset == position) return offset;
        if (length != C.LENGTH_UNSET && offset > length) return -1;
        if (length != C.LENGTH_UNSET && offset == length) {
          closeData();
          position = offset;
          return offset;
        }
        return openAt(offset) ? offset : -1;
      } finally { endIo(); }
    }

    @Override public long size() { return cancelled || closed ? -1 : length; }

    private void cancelRequest(@Nullable DataSource request) {
      if (request instanceof MpvStreamRegistration.CancellableSource) {
        try { ((MpvStreamRegistration.CancellableSource) request).cancelRequest(); }
        catch (RuntimeException ignored) {}
      }
    }

    @Override public void cancel() {
      DataSource request;
      synchronized (this) {
        cancelled = true;
        request = activeRequest;
      }
      cancelRequest(request);
    }

    @Override public void close() {
      DataSource request;
      DataSource retiredData = null;
      synchronized (this) {
        if (closed) return;
        closed = true;
        cancelled = true;
        request = activeRequest;
        // An active I/O operation releases its own DataSource in endIo().
        if (!busy) {
          retiredData = data;
          data = null;
        }
      }
      cancelRequest(request);
      closeSource(retiredData);
      remove(this);
    }
  }
}
