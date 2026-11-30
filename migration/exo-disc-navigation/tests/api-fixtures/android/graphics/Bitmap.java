// SPDX-License-Identifier: GPL-3.0-only
package android.graphics;
public final class Bitmap {
  public enum Config { ARGB_8888 }
  public final int[] pixels;
  public final int width, height;
  private Bitmap(int[] data, int w, int h) { pixels=data.clone();width=w;height=h; }
  public static Bitmap createBitmap(int[] data,int w,int h,Config config) {
    if(config!=Config.ARGB_8888 || data.length!=w*h) throw new AssertionError("bitmap shape");
    return new Bitmap(data,w,h);
  }
}
