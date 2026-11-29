/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.common;

import androidx.annotation.Nullable;
import androidx.media3.common.util.UnstableApi;

/** Complete, unclipped host geometry for one Android video/OSD binding. */
@UnstableApi
public final class VideoGeometry {
  public final int viewportWidth, viewportHeight, left, top, right, bottom;
  public final double subtitleAspect;

  private VideoGeometry(int vw, int vh, int l, int t, int r, int b, double aspect) {
    viewportWidth = vw;
    viewportHeight = vh;
    left = l;
    top = t;
    right = r;
    bottom = b;
    subtitleAspect = aspect;
  }

  /** The actual View scale/translation is retained; only native pre-cropping is delegated. */
  @Nullable
  public static VideoGeometry fromView(int vw, int vh, int x, int y, int w, int h,
      float sx, float sy, float tx, float ty) {
    if (vw <= 0 || vh <= 0 || w <= 0 || h <= 0 || !(sx > 0) || !(sy > 0)) return null;
    double l = x + (double) w * (1d - sx) / 2d + tx;
    double t = y + (double) h * (1d - sy) / 2d + ty;
    double r = l + (double) w * sx;
    double b = t + (double) h * sy;
    if (!coordinate(l) || !coordinate(t) || !coordinate(r) || !coordinate(b)) return null;
    long il = Math.round(l), it = Math.round(t), ir = Math.round(r), ib = Math.round(b);
    if (ir <= il || ib <= it || !integer(ir-il) || !integer(ib-it)
        || !integer(vw-il) || !integer(vh-it) || !integer(vw-ir) || !integer(vh-ib)) return null;
    return new VideoGeometry(vw, vh, (int) il, (int) it, (int) ir, (int) ib, (double) w/h);
  }

  private static boolean coordinate(double v) { return v >= Integer.MIN_VALUE && v <= Integer.MAX_VALUE; }
  private static boolean integer(long v) { return v >= Integer.MIN_VALUE && v <= Integer.MAX_VALUE; }

  @Override public boolean equals(@Nullable Object other) {
    if (!(other instanceof VideoGeometry)) return false;
    VideoGeometry g = (VideoGeometry) other;
    return viewportWidth == g.viewportWidth && viewportHeight == g.viewportHeight
        && left == g.left && top == g.top && right == g.right && bottom == g.bottom
        && subtitleAspect == g.subtitleAspect;
  }
  @Override public int hashCode() {
    int hash = viewportWidth;
    for (int v : new int[]{viewportHeight, left, top, right, bottom}) hash = 31*hash+v;
    long bits = Double.doubleToLongBits(subtitleAspect);
    return 31*hash+(int)(bits^(bits>>>32));
  }

  /** Optional player contract. Both output object identities belong to the caller. */
  public interface Output {
    void setVideoGeometry(Object videoOutput, Object osdOutput, @Nullable VideoGeometry geometry,
        @Nullable Runnable wakeup);
    boolean isVideoGeometrySubmitted(Object videoOutput, Object osdOutput, VideoGeometry geometry);
  }
}
