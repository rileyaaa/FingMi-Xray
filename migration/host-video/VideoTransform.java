/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.common;

import androidx.annotation.Nullable;
import androidx.media3.common.util.UnstableApi;

/** Additional video-only scale and normalized pan, independent of source aspect ratio. */
@UnstableApi
public final class VideoTransform {
  public static final float MAX_SCALE = 10000f;
  public static final VideoTransform DEFAULT = new VideoTransform(1f, 1f, 0f, 0f);

  public final float scaleX;
  public final float scaleY;
  public final float panX;
  public final float panY;

  public VideoTransform(float scaleX, float scaleY, float panX, float panY) {
    if (!(scaleX > 0f && scaleX <= MAX_SCALE && scaleY > 0f && scaleY <= MAX_SCALE)
        || Float.isNaN(panX) || Float.isInfinite(panX)
        || Float.isNaN(panY) || Float.isInfinite(panY)) {
      throw new IllegalArgumentException("Invalid video transform");
    }
    this.scaleX = scaleX;
    this.scaleY = scaleY;
    this.panX = panX == 0f ? 0f : panX;
    this.panY = panY == 0f ? 0f : panY;
  }

  @Override public boolean equals(@Nullable Object other) {
    if (!(other instanceof VideoTransform)) return false;
    VideoTransform value = (VideoTransform) other;
    return scaleX == value.scaleX && scaleY == value.scaleY
        && panX == value.panX && panY == value.panY;
  }

  @Override public int hashCode() {
    int hash = Float.floatToIntBits(scaleX);
    hash = 31 * hash + Float.floatToIntBits(scaleY);
    hash = 31 * hash + Float.floatToIntBits(panX);
    return 31 * hash + Float.floatToIntBits(panY);
  }
}
