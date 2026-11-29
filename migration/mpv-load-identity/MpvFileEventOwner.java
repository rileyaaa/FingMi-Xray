// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import is.xyz.mpv.MPVLib.MpvEvent;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Application-looper-only ownership candidate; no URI or current-property inference. */
public final class MpvFileEventOwner {
  private static final int MAX_EARLY_EVENTS = 64;
  private final List<Event> early = new ArrayList<>();
  private long requestId;
  private long entryId;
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

    public Event(int kind, long entryId, int reason, int error, String errorString) {
      this.kind = kind;
      this.entryId = entryId;
      this.reason = reason;
      this.error = error;
      this.errorString = errorString;
    }
  }

  /** Call before submitting the real request ID; a newer request retires all previous events. */
  public void begin(long id) {
    if (id <= 0) throw new IllegalArgumentException("invalid request ID");
    invalidate();
    requestId = id;
    awaitingReply = true;
  }

  /** Cancellation, shutdown or native queue overflow: require a fresh request. */
  public void invalidate() {
    early.clear();
    requestId = 0;
    entryId = 0;
    awaitingReply = false;
    started = false;
    loaded = false;
    ended = false;
  }

  /** Bind exclusively from this request's loadfile command result, then replay in event order. */
  public List<Event> acknowledge(long id, int error, long entry) {
    if (!awaitingReply || id != requestId) return Collections.emptyList();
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

  /** Event objects must be captured before posting to this looper. */
  public List<Event> event(Event event) {
    if (requestId == 0 || event.entryId <= 0 || !isLifecycle(event.kind)) {
      return Collections.emptyList();
    }
    if (awaitingReply) {
      if (early.size() == MAX_EARLY_EVENTS) {
        invalidate();
      } else {
        early.add(event);
      }
      return Collections.emptyList();
    }
    return accept(event) ? Collections.singletonList(event) : Collections.emptyList();
  }

  private boolean accept(Event event) {
    if (event.entryId != entryId || ended) return false;
    if (event.kind == MpvEvent.MPV_EVENT_START_FILE && !started) {
      started = true;
      return true;
    }
    if (event.kind == MpvEvent.MPV_EVENT_FILE_LOADED && started && !loaded) {
      loaded = true;
      return true;
    }
    if (event.kind == MpvEvent.MPV_EVENT_END_FILE && started) {
      ended = true;
      return true;
    }
    return false;
  }

  private static boolean isLifecycle(int kind) {
    return kind == MpvEvent.MPV_EVENT_START_FILE
        || kind == MpvEvent.MPV_EVENT_FILE_LOADED
        || kind == MpvEvent.MPV_EVENT_END_FILE;
  }
}
