// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.libass;

import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Function;

/** The actual native frame consumer, shared by the player and the desktop JNI contract. */
final class LibassNativeRender<O> {
  private LibassRouteIndex.Route<O> lastRoute;
  private LibassMediaState lastState;
  private Object lastPeriod;
  void clear() { lastRoute = null; lastState = null; lastPeriod = null; }

  LibassFrame render(LibassRouteIndex.Route<O> route, Object period, long periodPositionUs,
      long textOffsetUs, int slot, int width, int height, int storageWidth, int storageHeight,
      float fontScale, float bottom, Function<O, LibassMediaState> resolve,
      Consumer<LibassMediaState> onFailure) {
    if (route == null || period == null) { clear(); return null; }
    long timeUs = LibassRouteIndex.nativeTime(periodPositionUs, route.childOffsetUs, textOffsetUs);
    if (timeUs == LibassRouteIndex.UNSET) { clear(); return null; }
    LibassFrame frame = route.use(source -> {
      LibassMediaState state = resolve.apply(source);
      if (state == null || !state.isOpen()) return null;
      try {
        state.setFrameSize(width, height, storageWidth, storageHeight);
        state.setFontScale(fontScale);
        state.setBottomPositionFraction(slot, bottom);
        String key = route.embedded ? route.rawId : LibassMediaState.externalKey(route.rawId);
        boolean force = lastRoute != route || lastState != state || !Objects.equals(lastPeriod, period);
        LibassFrame result = state.renderSelected(slot, key, timeUs, force);
        if (result != null) { lastRoute = route; lastState = state; lastPeriod = period; }
        return result;
      } catch (RuntimeException | LinkageError failure) {
        onFailure.accept(state); return null;
      }
    });
    if (frame == null) clear();
    return frame;
  }
}
