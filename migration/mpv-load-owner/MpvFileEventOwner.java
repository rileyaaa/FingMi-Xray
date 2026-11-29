// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import is.xyz.mpv.MPVLib.MpvEndFileReason;
import is.xyz.mpv.MPVLib.MpvEvent;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Application-looper-only ownership of the actual native loadfile request. */
public final class MpvFileEventOwner {
  private static final int MAX_EARLY_EVENTS = 64;
  private final List<Event> early = new ArrayList<>();
  private long requestId;
  private long entryId;
  private long redirectFirst;
  private int redirectCount;
  private boolean awaitingReply;
  private boolean started;
  private boolean loaded;
  private boolean ended;

  public static final class Event {
    public final int kind;
    public final long entryId;
    public final int reason;
    public final int error;
    public final String errorString;
    private final long insertId;
    private final int insertCount;
    private final Runnable delivery;

    public Event(int kind, long entryId, int reason, int error, String errorString,
        long insertId, int insertCount, Runnable delivery) {
      this.kind = kind;
      this.entryId = entryId;
      this.reason = reason;
      this.error = error;
      this.errorString = errorString;
      this.insertId = insertId;
      this.insertCount = insertCount;
      this.delivery = delivery;
    }

    void deliver() { delivery.run(); }
  }

  public void begin(long id) {
    if (id <= 0) throw new IllegalArgumentException("invalid request ID");
    invalidate();
    requestId = id;
    awaitingReply = true;
  }

  public void invalidate() {
    early.clear();
    requestId = 0;
    entryId = 0;
    redirectFirst = 0;
    redirectCount = 0;
    awaitingReply = false;
    started = false;
    loaded = false;
    ended = false;
  }

  long currentRequest() { return requestId; }

  boolean isCurrentRequest(long id) { return id != 0 && id == requestId; }

  boolean isAwaiting(long id) { return awaitingReply && isCurrentRequest(id); }

  boolean hasActiveRequest() { return requestId != 0 && !ended; }

  boolean isLoadedEntry(long id) {
    return hasActiveRequest() && !awaitingReply && loaded && id > 0 && entryId == id;
  }

  public List<Event> acknowledge(long id, int error, long entry) {
    if (!isAwaiting(id)) return Collections.emptyList();
    if (error < 0 || entry <= 0) {
      invalidate();
      return Collections.emptyList();
    }
    awaitingReply = false;
    entryId = entry;
    List<Event> accepted = new ArrayList<>();
    for (Event event : early) {
      if (accept(event)) accepted.add(event);
    }
    early.clear();
    return Collections.unmodifiableList(accepted);
  }

  public List<Event> event(Event event) {
    if (requestId == 0 || event.entryId <= 0 || !isOwnedEvent(event.kind)) {
      return Collections.emptyList();
    }
    if (awaitingReply) {
      if (early.size() == MAX_EARLY_EVENTS) invalidate();
      else early.add(event);
      return Collections.emptyList();
    }
    return accept(event) ? Collections.singletonList(event) : Collections.emptyList();
  }

  private boolean accept(Event event) {
    if (ended) return false;
    // Only a matched native REDIRECT authorizes this range. The observed START
    // selects the exact child; do not attach an arbitrary next START or URI.
    if (redirectCount > 0 && event.kind == MpvEvent.MPV_EVENT_START_FILE
        && event.entryId >= redirectFirst && event.entryId - redirectFirst < redirectCount) {
      entryId = event.entryId;
      redirectFirst = 0;
      redirectCount = 0;
    }
    if (event.entryId != entryId) return false;
    if (event.kind == MpvEvent.MPV_EVENT_START_FILE && !started) {
      started = true;
      return true;
    }
    if (event.kind == MpvEvent.MPV_EVENT_FILE_LOADED && started && !loaded) {
      loaded = true;
      return true;
    }
    if (event.kind == MpvEvent.MPV_EVENT_SEEK) return started;
    if (event.kind == MpvEvent.MPV_EVENT_PLAYBACK_RESTART) return loaded;
    if (event.kind == MpvEvent.MPV_EVENT_END_FILE && started) {
      if (event.reason == MpvEndFileReason.MPV_END_FILE_REASON_REDIRECT && event.error >= 0
          && event.insertId > entryId && event.insertCount > 0
          && event.insertId <= Long.MAX_VALUE - (event.insertCount - 1L)) {
        redirectFirst = event.insertId;
        redirectCount = event.insertCount;
        entryId = 0;
        started = false;
        loaded = false;
        return false; // A proven playlist substitution is not the logical item's EOF.
      }
      ended = true;
      return true;
    }
    return false;
  }

  private static boolean isOwnedEvent(int kind) {
    return kind == MpvEvent.MPV_EVENT_START_FILE
        || kind == MpvEvent.MPV_EVENT_FILE_LOADED
        || kind == MpvEvent.MPV_EVENT_END_FILE
        || kind == MpvEvent.MPV_EVENT_SEEK
        || kind == MpvEvent.MPV_EVENT_PLAYBACK_RESTART;
  }
}
