// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.libass;

import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Set;

/** Owns the native states of initialized extractors, not URI or MediaItem slots. */
final class LibassNativeOwner implements AutoCloseable {
  private final LibassConfiguration configuration;
  private final Set<LibassMediaState> states = Collections.newSetFromMap(new IdentityHashMap<>());
  private boolean closed;

  LibassNativeOwner(LibassConfiguration configuration) { this.configuration = configuration; }
  LibassMediaState newState() { return new LibassMediaState(configuration); }
  synchronized boolean open(LibassMediaState state) {
    if (closed || !state.isOpen()) { state.close(); return false; }
    if (!states.add(state)) throw new IllegalStateException("Native extractor initialized twice");
    return true;
  }
  synchronized boolean contains(LibassMediaState state) { return !closed && states.contains(state); }
  synchronized void retire(LibassMediaState state) { states.remove(state); state.close(); }
  @Override public synchronized void close() {
    if (closed) return;
    closed = true;
    for (LibassMediaState state : states) state.close();
    states.clear();
  }
}
