/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

/** Application-thread ownership of callbacks for one actual view, not a media URI. */
final class SubtitleViewEpoch {
  private Object owner;
  private long revision;
  private boolean attached, closed;

  void bind(Object view) {
    if (view == null || closed || owner != null) throw new IllegalStateException("binding");
    owner = view;
    attached = false;
    revision++;
  }

  boolean owns(Object view) { return owner != null && owner == view && !closed; }
  boolean active(Object view) { return owns(view) && attached; }
  long ticket() { return revision; }
  boolean accepts(Object view, long ticket) { return active(view) && revision == ticket; }

  void attach(Object view, boolean value) {
    if (owns(view) && attached != value) { attached = value; revision++; }
  }

  void reset(Object view) { if (owns(view)) revision++; }

  void unbind(Object view) {
    if (owns(view)) { owner = null; attached = false; revision++; }
  }

  void close() { owner = null; attached = false; closed = true; revision++; }

  static boolean nativeAllowed(boolean libraryAvailable, boolean canvas, boolean forcedStyle,
      boolean explicitFont) {
    // No exact face/forced-style JNI exists yet. Do not silently ignore the setting.
    return libraryAvailable && canvas && !forcedStyle && !explicitFont;
  }
}
