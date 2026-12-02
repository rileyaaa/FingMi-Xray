// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.Objects;
import java.util.Optional;
import java.util.concurrent.Executor;

/** Delivers native log events only to the registration and native session that received them. */
public final class MpvLogDelivery {
  public interface Listener {
    void onLogMessage(String prefix, int level, String text);
  }

  private static final class Registration {
    final int maxLevel;
    final Executor executor;
    final Listener listener;

    Registration(int maxLevel, Executor executor, Listener listener) {
      this.maxLevel = maxLevel;
      this.executor = Objects.requireNonNull(executor);
      this.listener = Objects.requireNonNull(listener);
    }
  }

  private static final class State {
    final Object session;
    final boolean observing;
    final Optional<Registration> registration;

    State(Object session, boolean observing, Optional<Registration> registration) {
      this.session = session;
      this.observing = observing;
      this.registration = registration;
    }
  }

  private volatile State state = new State(new Object(), false, Optional.empty());

  synchronized Object start() {
    State old = state;
    Object session = new Object();
    state = new State(session, true, old.registration);
    return session;
  }

  synchronized void stop() {
    State old = state;
    state = new State(new Object(), false, old.registration);
  }

  synchronized void set(int maxLevel, Executor executor, Listener listener) {
    State old = state;
    state = new State(old.session, old.observing,
        Optional.of(new Registration(maxLevel, executor, listener)));
  }

  synchronized void clear() {
    State old = state;
    state = new State(old.session, old.observing, Optional.empty());
  }

  boolean isCurrent(Object session) {
    State observed = state;
    return observed.observing && observed.session == session;
  }

  void emit(Object session, String prefix, int level, String text) {
    State observed = state;
    if (!observed.observing || observed.session != session || !observed.registration.isPresent()) {
      return;
    }
    Registration registration = observed.registration.get();
    if (level > registration.maxLevel || text.isEmpty()) {
      return;
    }
    registration.executor.execute(() -> {
      // The application's looper serializes registration, removal and release with delivery.
      if (state == observed) {
        registration.listener.onLogMessage(prefix, level, text);
      }
    });
  }
}
