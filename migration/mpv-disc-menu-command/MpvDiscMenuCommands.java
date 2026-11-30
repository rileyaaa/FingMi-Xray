// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import androidx.media3.common.DiscMenuController;
import androidx.media3.common.DiscMenuState;
import java.util.function.BiFunction;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** Application-looper-only commands and real open receipts for the loaded entry. */
final class MpvDiscMenuCommands {
  static final long OPEN_TIMEOUT_MS = 10000;
  interface Queue { boolean submit(String[] command, Consumer<Boolean> reply); }
  interface Timer {
    boolean post(Runnable task, long delayMs);
    void remove(Runnable task);
  }

  static Timer timer(BiFunction<Runnable, Long, Boolean> post, Consumer<Runnable> remove) {
    return new TimerAdapter(post, remove);
  }

  private static final class TimerAdapter implements Timer {
    final BiFunction<Runnable, Long, Boolean> post;
    final Consumer<Runnable> remove;
    TimerAdapter(BiFunction<Runnable, Long, Boolean> post, Consumer<Runnable> remove) {
      this.post = post;
      this.remove = remove;
    }
    @Override public boolean post(Runnable task, long delayMs) { return post.apply(task, delayMs); }
    @Override public void remove(Runnable task) { remove.accept(task); }
  }

  private final MpvFileEventOwner owner;
  private final MpvDiscMenuState nativeState;
  private final Supplier<String> read;
  private Open pending;
  private Object epoch = new Object();

  MpvDiscMenuCommands(MpvFileEventOwner owner, MpvDiscMenuState nativeState, Supplier<String> read) {
    this.owner = owner;
    this.nativeState = nativeState;
    this.read = read;
  }

  DiscMenuState get() {
    DiscMenuState state = nativeState.get();
    return owns(pending)
        ? new DiscMenuState(state.availability, DiscMenuState.PHASE_OPENING, true) : state;
  }

  boolean open(String action, DiscMenuController.OpenCallback callback,
      Queue queue, Timer timer, Runnable changed) {
    long entry = owner.loadedEntryId();
    if (!opens(action) || callback == null || entry <= 0
        || nativeState.get().availability != DiscMenuState.AVAILABILITY_AVAILABLE) return false;
    cancel();
    Open request = new Open(owner.currentRequest(), entry, callback, timer, changed);
    request.timeout = () -> timeout(request);
    pending = request;
    if (!timer.post(request.timeout, OPEN_TIMEOUT_MS)) {
      pending = null;
      return false;
    }
    if (!queue.submit(command(action, -1, -1, entry), ok -> reply(request, ok))) {
      if (pending == request) cancel();
      return false;
    }
    return true;
  }

  boolean sendAction(String action, Queue queue) {
    long entry = owner.loadedEntryId();
    if (entry <= 0 || !active() || !key(action)) return false;
    return queue.submit(command(action, -1, -1, entry), null);
  }

  boolean sendPointer(boolean click, double x, double y, Queue queue) {
    long entry = owner.loadedEntryId();
    if (entry <= 0 || !active() || !(x >= 0 && x <= 1 && y >= 0 && y <= 1)) return false;
    return queue.submit(command(click ? "mouse-click" : "mouse-move", x, y, entry), null);
  }

  boolean active() { return get().phase == DiscMenuState.PHASE_ACTIVE; }

  void cancelIfStale() {
    if (pending != null && !owns(pending)) cancel();
  }

  void cancel() {
    Open old = pending;
    pending = null;
    epoch = new Object();
    if (old != null) old.timer.remove(old.timeout);
  }

  void onStateChanged() {
    cancelIfStale();
    Open request = pending;
    if (request != null && request.accepted && nativeState.get().phase == DiscMenuState.PHASE_ACTIVE) {
      finish(request, DiscMenuController.OpenResult.OPENED);
    }
  }

  private void reply(Open request, boolean accepted) {
    if (!owns(request)) return;
    if (!accepted) {
      finish(request, DiscMenuController.OpenResult.UNAVAILABLE);
      return;
    }
    request.accepted = true;
    // Native acceptance does not imply the menu is visible. Read the current VM.
    nativeState.refresh(read);
    if (owns(request)) onStateChanged();
  }

  private void timeout(Open request) {
    if (!owns(request)) return;
    if (request.accepted) {
      nativeState.refresh(read);
      if (owns(request)) onStateChanged();
    }
    if (owns(request)) finish(request, DiscMenuController.OpenResult.TIMED_OUT);
  }

  private void finish(Open request, DiscMenuController.OpenResult result) {
    if (!owns(request)) return;
    cancel(); // Clear before publishing; a state listener may replace the media or open again.
    Object completed = epoch;
    request.changed.run();
    if (epoch == completed && owner.isCurrentRequest(request.load)
        && owner.isLoadedEntry(request.entry)) request.callback.onResult(result);
  }

  private boolean owns(Open request) {
    return request != null && pending == request && owner.isCurrentRequest(request.load)
        && owner.isLoadedEntry(request.entry);
  }

  private static String[] command(String action, double x, double y, long entry) {
    return new String[] {"discnav-for-entry", action, Double.toString(x), Double.toString(y), Long.toString(entry)};
  }

  private static boolean opens(String action) {
    return "menu".equals(action) || "title-menu".equals(action) || "popup".equals(action);
  }

  private static boolean key(String action) {
    return "up".equals(action) || "down".equals(action) || "left".equals(action)
        || "right".equals(action) || "select".equals(action) || "prev".equals(action);
  }

  private static final class Open {
    final long load, entry;
    final DiscMenuController.OpenCallback callback;
    final Timer timer;
    final Runnable changed;
    Runnable timeout;
    boolean accepted;
    Open(long load, long entry, DiscMenuController.OpenCallback callback, Timer timer, Runnable changed) {
      this.load = load;
      this.entry = entry;
      this.callback = callback;
      this.timer = timer;
      this.changed = changed;
    }
  }
}
