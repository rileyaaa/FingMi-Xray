// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;

/** UI-thread IG painter for the exact current disc source. No player switching. */
public final class HdmvMenuCanvas {
  private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
  private HdmvMenuFrame cachedFrame;
  private HdmvMenuFrame.Matrix cachedMatrix;
  private Bitmap cachedBitmap;

  /**
   * Draw into the actual video viewport supplied by the view owner. Graphics
   * dimensions and matrix must come from this source, not the screen size.
   * True means the visible pixels were submitted to this Canvas; it is not
   * a physical-display acknowledgement or a DiscMenuController OPENED result.
   */
  public boolean draw(Canvas canvas, RectF viewport, int graphicsWidth, int graphicsHeight,
      HdmvNavigationDataSource source, HdmvMenuFrame frame, HdmvMenuFrame.Matrix matrix) {
    if (source == null || !source.ownsMenuFrame(frame) || !frame.hasVisiblePixels()) {
      clear(); return false;
    }
    if (graphicsWidth <= 0 || graphicsHeight <= 0 || (long)frame.x + frame.width > graphicsWidth
        || (long)frame.y + frame.height > graphicsHeight || !validViewport(viewport)) {
      clear(); throw new IllegalArgumentException("invalid disc graphics viewport");
    }
    if (frame != cachedFrame || matrix != cachedMatrix) {
      clear();
      cachedBitmap = Bitmap.createBitmap(frame.toArgb(matrix), frame.width, frame.height, Bitmap.Config.ARGB_8888);
      cachedFrame = frame;
      cachedMatrix = matrix;
    }
    if (!source.ownsMenuFrame(frame)) { clear(); return false; }
    float sx = viewport.width() / graphicsWidth, sy = viewport.height() / graphicsHeight;
    RectF dest = new RectF(viewport.left + frame.x * sx, viewport.top + frame.y * sy,
        viewport.left + (frame.x + frame.width) * sx, viewport.top + (frame.y + frame.height) * sy);
    canvas.drawBitmap(cachedBitmap, null, dest, paint);
    // The caller must still reject late draw results when changing media.
    return source.ownsMenuFrame(frame);
  }

  private static boolean validViewport(RectF r) {
    return r != null && Float.isFinite(r.left) && Float.isFinite(r.top)
        && Float.isFinite(r.right) && Float.isFinite(r.bottom)
        && Float.isFinite(r.width()) && Float.isFinite(r.height()) && r.width() > 0 && r.height() > 0;
  }

  /** Retire on view/source replacement. Do not recycle a Bitmap used by a display list. */
  public void clear() { cachedBitmap = null; cachedFrame = null; cachedMatrix = null; }
}
