// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.io.File;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.function.Consumer;

/** Native-session script ownership; all calls run on the player application looper. */
public final class MpvScriptRequests {
  public interface LoadCallback {
    void onLoaded(boolean success, long clientId);
  }

  interface LoadQueue {
    boolean enqueue(long requestId, String resultKey, String[] command);
  }

  interface CommandQueue {
    boolean enqueue(long requestId, String[] command);
  }

  private final Map<Long, LoadCallback> loads = new HashMap<>();
  private final Map<Long, Long> unloads = new HashMap<>();
  private final Set<Long> owned = new HashSet<>();
  private Object session;

  void start() {
    end();
    session = new Object();
  }

  void end() {
    session = null;
    loads.clear();
    unloads.clear();
    owned.clear();
  }

  Object sessionToken() {
    return session;
  }

  private boolean canSubmit(long requestId) {
    return session != null && requestId > 0 && !loads.containsKey(requestId)
        && !unloads.containsKey(requestId);
  }

  boolean load(long requestId, String path, LoadCallback callback, LoadQueue queue) {
    if (!canSubmit(requestId) || callback == null || path == null
        || path.indexOf('\0') >= 0 || !new File(path).isAbsolute()) {
      return false;
    }
    loads.put(requestId, callback);
    boolean accepted = false;
    try {
      accepted = queue.enqueue(requestId, "client_id", new String[] {"load-script", path});
      return accepted;
    } finally {
      if (!accepted) loads.remove(requestId);
    }
  }

  boolean unload(long requestId, Object owner, long clientId, CommandQueue queue) {
    if (owner == null || owner != session || !canSubmit(requestId)
        || !owned.contains(clientId) || unloads.containsValue(clientId)) {
      return false;
    }
    unloads.put(requestId, clientId);
    boolean accepted = false;
    try {
      accepted = queue.enqueue(requestId, new String[] {"unload-script", Long.toString(clientId)});
      return accepted;
    } finally {
      if (!accepted) unloads.remove(requestId);
    }
  }

  /** A successful load receipt grants ownership, not script initialization or readiness. */
  boolean reply(long requestId, int error, long result, Consumer<Boolean> receipt) {
    if (session == null) return false;
    LoadCallback load = loads.remove(requestId);
    if (load != null) {
      boolean success = error >= 0 && result > 0 && owned.add(result);
      receipt.accept(success);
      // Register before notifying: a replaced TV runner may unload this client immediately.
      load.onLoaded(success, success ? result : 0);
      return true;
    }
    Long clientId = unloads.remove(requestId);
    if (clientId == null) return false;
    boolean success = error >= 0;
    if (success) owned.remove(clientId);
    // A failed unload keeps the owned ID retryable. A positive reply is not a join.
    receipt.accept(success);
    return true;
  }
}
