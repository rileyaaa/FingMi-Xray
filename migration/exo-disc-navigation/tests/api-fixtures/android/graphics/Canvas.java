// SPDX-License-Identifier: GPL-3.0-only
package android.graphics;
/** Recording API fixture, not an Android display. */
public final class Canvas {
  public int calls;
  public Bitmap bitmap;
  public RectF destination;
  public void drawBitmap(Bitmap b,Rect src,RectF dst,Paint paint){calls++;bitmap=b;destination=dst;}
}
