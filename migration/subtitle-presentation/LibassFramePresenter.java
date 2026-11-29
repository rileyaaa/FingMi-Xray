/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

/** One display slot. A null raster requests ordinary cues; an empty raster owns a blank native slot. */
public final class LibassFramePresenter {
  private final int maxPixels;
  private int width, height;
  private Raster current;

  public LibassFramePresenter(int maxPixels) {
    if (maxPixels <= 0) throw new IllegalArgumentException("maxPixels");
    this.maxPixels = maxPixels;
  }

  public void clear() { current = null; width = height = 0; }

  public Raster update(LibassFrame frame, int w, int h) {
    if (frame == null || w <= 0 || h <= 0 || (long) w * h > maxPixels) {
      clear(); return null;
    }
    if (width != w || height != h) clear();
    if (!frame.changed) return current;
    clear();
    // Clip all coordinates in long before conversion; retain native image order.
    int left = w, top = h, right = 0, bottom = 0;
    for (LibassImage image : frame.images) {
      if (image == null || image.width <= 0 || image.height <= 0
          || (long) image.width * image.height != image.getBitmapInternal().length) return null;
      int x = Math.max(0, image.x), y = Math.max(0, image.y);
      int r = (int) Math.min(w, (long) image.x + image.width);
      int b = (int) Math.min(h, (long) image.y + image.height);
      if (x >= r || y >= b) continue;
      left = Math.min(left, x); top = Math.min(top, y);
      right = Math.max(right, r); bottom = Math.max(bottom, b);
    }
    if (left >= right || top >= bottom) {
      current = new Raster(0, 0, 0, 0, new int[0]);
    } else {
      int rw = right - left, rh = bottom - top;
      int[] pixels = new int[rw * rh];
      for (LibassImage image : frame.images) {
        int x0 = Math.max(left, image.x), y0 = Math.max(top, image.y);
        int x1 = (int) Math.min(right, (long) image.x + image.width);
        int y1 = (int) Math.min(bottom, (long) image.y + image.height);
        if (x0 >= x1 || y0 >= y1) continue;
        byte[] coverage = image.getBitmapInternal();
        int rgb = image.color >>> 8, opacity = 255 - (image.color & 255);
        for (int y = y0; y < y1; y++) {
          int from = (int) (((long) y - image.y) * image.width + (long) x0 - image.x);
          int to = (y - top) * rw + x0 - left;
          for (int x = x0; x < x1; x++, from++, to++) {
            int alpha = ((coverage[from] & 255) * opacity + 127) / 255;
            pixels[to] = over(pixels[to], rgb, alpha);
          }
        }
      }
      current = new Raster(left, top, rw, rh, pixels);
    }
    width = w; height = h;
    return current;
  }

  // Straight ARGB (Android Bitmap.setPixels input); source-over with integer rounding.
  static int over(int dest, int rgb, int alpha) {
    if (alpha == 0) return dest;
    if (alpha == 255) return 0xff000000 | rgb;
    int da = dest >>> 24;
    int weight = da * (255 - alpha), denominator = alpha * 255 + weight;
    int result = ((denominator + 127) / 255) << 24;
    for (int shift = 0; shift <= 16; shift += 8) {
      int value = (((rgb >>> shift) & 255) * alpha * 255
          + ((dest >>> shift) & 255) * weight + denominator / 2) / denominator;
      result |= value << shift;
    }
    return result;
  }

  public static final class Raster {
    public final int left, top, width, height;
    private final int[] pixels;
    Raster(int left, int top, int width, int height, int[] pixels) {
      this.left = left; this.top = top; this.width = width; this.height = height;
      this.pixels = pixels;
    }
    public int[] copyArgb() { return pixels.clone(); }
  }
}
