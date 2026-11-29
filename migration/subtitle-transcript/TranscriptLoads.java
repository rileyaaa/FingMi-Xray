// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;
import java.util.HashMap;
import java.util.Map;
import java.util.Iterator;
import java.util.Set;
import java.util.Objects;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** The actual async loader and publication boundary. No Android or network dependency. */
final class TranscriptLoads implements AutoCloseable {
  private static final int MAX_TRACKS = 8;
  private final ThreadPoolExecutor workers = new ThreadPoolExecutor(2, 2, 0L,
      TimeUnit.MILLISECONDS, new ArrayBlockingQueue<>(4), task -> {
        Thread thread = new Thread(task, "subtitle-transcript");
        thread.setDaemon(true);
        return thread;
      });
  private final Map<String, Slot> slots = new HashMap<>();
  private Object owner;
  private boolean enabled, closed;

  synchronized void activate(Object next) {
    if (closed || owner == next) return;
    cancelAll();
    owner = next;
  }

  synchronized void setEnabled(boolean next) {
    if (closed || enabled == next) return;
    enabled = next;
    if (!next) cancelAll();
  }

  synchronized SubtitleContent get(Object source, String key, long offsetMs,
      Callable<SubtitleContent> read) {
    if (!accepts(source)) return SubtitleContent.UNSUPPORTED;
    Objects.requireNonNull(key);
    Objects.requireNonNull(read);
    Slot slot = slots.get(key);
    if (slot == null) {
      if (slots.size() >= MAX_TRACKS) return SubtitleContent.TRUNCATED;
      slot = new Slot();
      slots.put(key, slot);
      final Slot ticket = slot;
      FutureTask<Void> task = new FutureTask<>(() -> {
        SubtitleContent value;
        try {
          value = read.call();
          if (value == null || value.state == SubtitleContent.State.LOADING) value = SubtitleContent.ERROR;
        } catch (Exception error) {
          value = SubtitleContent.ERROR;
        }
        publish(source, key, ticket, value);
        return null;
      });
      slot.task = task;
      try {
        workers.execute(task);
      } catch (RejectedExecutionException error) {
        slot.task = null;
        slot.raw = SubtitleContent.ERROR;
      }
    }
    return slot.content(offsetMs);
  }

  synchronized boolean canRetry(Object source, String key) {
    Slot slot = accepts(source) ? slots.get(key) : null;
    return slot != null && slot.raw.state == SubtitleContent.State.ERROR;
  }

  synchronized void retry(Object source, String key) {
    if (canRetry(source, key)) slots.remove(key);
  }

  // Called under the same lock as invalidate/close. A cancelled Callable is
  // allowed to ignore interrupts; its result is still rejected by slot identity.
  private synchronized void publish(Object source, String key, Slot ticket, SubtitleContent result) {
    if (!accepts(source) || slots.get(key) != ticket) return;
    ticket.raw = result;
    ticket.task = null;
  }

  private boolean accepts(Object source) { return !closed && enabled && source != null && owner == source; }

  synchronized void retain(Object source, Set<String> keys) {
    if (!accepts(source)) return;
    Iterator<Map.Entry<String, Slot>> iterator = slots.entrySet().iterator();
    while (iterator.hasNext()) {
      Map.Entry<String, Slot> entry = iterator.next();
      if (!keys.contains(entry.getKey())) {
        cancel(entry.getValue());
        iterator.remove();
      }
    }
  }

  private void cancel(Slot slot) {
    if (slot.task != null) {
      slot.task.cancel(true);
      workers.remove(slot.task);
    }
  }

  private void cancelAll() {
    for (Slot slot : slots.values()) cancel(slot);
    slots.clear();
  }

  @Override public synchronized void close() {
    if (closed) return;
    closed = true;
    cancelAll();
    owner = null;
    workers.shutdownNow();
  }

  private static final class Slot {
    SubtitleContent raw = SubtitleContent.LOADING;
    FutureTask<Void> task;
    SubtitleContent lastRaw, shifted;
    long lastOffset;
    SubtitleContent content(long offset) {
      if (lastRaw != raw || lastOffset != offset) {
        shifted = raw.offsetByMs(offset);
        lastRaw = raw;
        lastOffset = offset;
      }
      return shifted;
    }
  }
}
