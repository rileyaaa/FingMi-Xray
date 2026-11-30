// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player.mpv;

import java.util.function.BiConsumer;

/** Existing TV Motion choices; never substitute the target rate for display refresh. */
final class MotionStartupOptions {
  static void apply(int fps, BiConsumer<String, String> preInit, BiConsumer<String, String> appOwned) {
    if (fps == 0) return; // Disabled TV Motion leaves user-owned MPV options alone.
    if (fps != 60 && fps != 120) throw new IllegalArgumentException("Unsupported Motion FPS: " + fps);
    write(preInit, fps);
    write(appOwned, fps);
  }
  private static void write(BiConsumer<String, String> writer, int fps) {
    writer.accept("motion-interpolation", Integer.toString(fps));
    writer.accept("video-sync", "display-resample");
    writer.accept("display-fps-override", "0");
  }
  private MotionStartupOptions() {}
}
