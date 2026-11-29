/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.view.View;
import android.widget.FrameLayout;
import androidx.annotation.Nullable;
import androidx.media3.exoplayer.libass.LibassFrame;
import androidx.media3.exoplayer.libass.LibassFramePresenter;
import androidx.media3.ui.SubtitleView;

/** Actual view children: ordinary secondary cues and two independent native raster slots. */
final class LibassSubtitleLayer extends FrameLayout {
  static final int MAX_PIXELS = 1920 * 1080; // Fixed TV session limit; never allocate a 4K raster.
  final SubtitleView primary, secondary;
  private final NativeSlot primaryNative, secondaryNative;

  LibassSubtitleLayer(SubtitleView primary) {
    super(primary.getContext());
    this.primary = primary;
    secondary = new SubtitleView(getContext());
    secondary.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
    primaryNative = new NativeSlot(getContext());
    secondaryNative = new NativeSlot(getContext());
    addView(secondary, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    addView(primaryNative, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    addView(secondaryNative, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    setClickable(false);
    setFocusable(false);
    primary.addView(this, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
  }

  void setViewport(Rect viewport) {
    secondary.setVideoViewport(viewport.left, viewport.top, viewport.right, viewport.bottom);
  }

  void present(@Nullable LibassFrame first, @Nullable LibassFrame second, Rect viewport,
      int width, int height) {
    primary.setOrdinaryCuesSuppressed(primaryNative.update(first, viewport, width, height));
    secondary.setOrdinaryCuesSuppressed(secondaryNative.update(second, viewport, width, height));
  }

  void clearNative() {
    primaryNative.clear();
    secondaryNative.clear();
    primary.setOrdinaryCuesSuppressed(false);
    secondary.setOrdinaryCuesSuppressed(false);
  }

  void clear(boolean first, boolean second) {
    // Do not expose a hidden previous cue during a boundary transition.
    if (first) primary.clearCuesImmediately();
    if (second) secondary.clearCuesImmediately();
    clearNative();
  }

  void remove() {
    clear(true, true);
    primary.removeView(this);
  }

  static final class NativeSlot extends View {
    private final LibassFramePresenter presenter = new LibassFramePresenter(MAX_PIXELS);
    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final Rect viewport = new Rect();
    private final RectF destination = new RectF();
    @Nullable private LibassFramePresenter.Raster raster;
    @Nullable private Bitmap bitmap;
    private int frameWidth, frameHeight;

    NativeSlot(Context context) {
      super(context);
      setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
      setClickable(false);
      setFocusable(false);
    }

    boolean update(@Nullable LibassFrame frame, Rect bounds, int width, int height) {
      LibassFramePresenter.Raster next = presenter.update(frame, width, height);
      boolean geometryChanged = !viewport.equals(bounds) || frameWidth != width || frameHeight != height;
      if (next != raster) {
        // A submitted hardware canvas may still own the old Bitmap. Drop the
        // reference instead of recycling it while the render thread can use it.
        bitmap = next == null || next.width == 0 || next.height == 0 ? null :
            Bitmap.createBitmap(next.copyArgb(), next.width, next.height, Bitmap.Config.ARGB_8888);
        raster = next;
        geometryChanged = true;
      }
      viewport.set(bounds);
      frameWidth = width;
      frameHeight = height;
      if (geometryChanged) invalidate();
      // A changed, empty native frame still owns this slot.
      return next != null;
    }

    void clear() {
      presenter.clear();
      raster = null;
      bitmap = null;
      viewport.setEmpty();
      frameWidth = frameHeight = 0;
      invalidate();
    }

    @Override protected void onDraw(Canvas canvas) {
      super.onDraw(canvas);
      if (raster == null || bitmap == null || frameWidth <= 0 || frameHeight <= 0 || viewport.isEmpty()) return;
      float sx = (float) viewport.width() / frameWidth, sy = (float) viewport.height() / frameHeight;
      destination.set(viewport.left + raster.left * sx, viewport.top + raster.top * sy,
          viewport.left + (raster.left + raster.width) * sx,
          viewport.top + (raster.top + raster.height) * sy);
      int save = canvas.save();
      canvas.clipRect(viewport);
      canvas.drawBitmap(bitmap, null, destination, paint);
      canvas.restoreToCount(save);
    }
  }
}
