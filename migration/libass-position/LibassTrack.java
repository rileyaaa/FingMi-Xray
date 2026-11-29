/*
 * Copyright (C) 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
package androidx.media3.exoplayer.libass;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Thread-safe owner of one isolated libass library, renderer and subtitle track. */
/* package */ final class LibassTrack implements AutoCloseable {

  /** Maximum size accepted for one embedded font. */
  public static final int MAX_FONT_BYTES = 32 * 1024 * 1024;

  /** Maximum total size accepted for embedded fonts on one media track. */
  public static final int MAX_TOTAL_FONT_BYTES = 128 * 1024 * 1024;

  private long nativeHandle;
  private long totalFontBytes;
  private boolean frameSizeSet;
  private final int maximumRenderPixels;
  private int frameWidth;
  private int frameHeight;
  private float bottomPositionFraction;
  private List<LibassImage> rawImages = Collections.emptyList();
  private boolean positionDirty;

  LibassTrack(
      String fontConfig,
      String fontsDirectory,
      String defaultFontFamily,
      boolean nativeAvailable) {
    this(new LibassConfiguration.Builder().setFontConfig(fontConfig)
        .setFontsDirectory(fontsDirectory).setDefaultFontFamily(defaultFontFamily).build(),
        nativeAvailable);
  }

  LibassTrack(LibassConfiguration configuration, boolean nativeAvailable) {
    checkState(nativeAvailable, "libmedia3ass is unavailable");
    maximumRenderPixels = configuration.maximumRenderPixels;
    nativeHandle = LibassNative.nativeCreate(configuration.fontConfig,
        configuration.fontsDirectory, configuration.defaultFontFamily);
    checkState(nativeHandle != 0, "Failed to create libass track");
    try {
      setCacheLimits(configuration.maximumGlyphCount, configuration.maximumBitmapCacheSizeMb);
    } catch (RuntimeException | Error e) {
      close();
      throw e;
    }
  }

  /** Adds one attachment font to this track's isolated libass library. */
  public synchronized void addFont(String name, byte[] data) {
    checkOpen();
    checkArgument(!name.isEmpty(), "Font name must not be empty");
    checkArgument(data.length <= MAX_FONT_BYTES, "Embedded font exceeds the per-font limit");
    checkArgument(
        totalFontBytes + data.length <= MAX_TOTAL_FONT_BYTES,
        "Embedded fonts exceed the per-track limit");
    if (data.length == 0) {
      return;
    }
    LibassNative.nativeAddFont(nativeHandle, name, data);
    totalFontBytes += data.length;
  }

  /** Processes a Matroska ASS/SSA CodecPrivate header. */
  public synchronized void processCodecPrivate(byte[] data, int offset, int length) {
    checkOpen();
    checkRange(data, offset, length);
    LibassNative.nativeProcessCodecPrivate(nativeHandle, data, offset, length);
  }

  /** Processes a complete ASS/SSA document or header. */
  public synchronized void processData(byte[] data, int offset, int length) {
    checkOpen();
    checkRange(data, offset, length);
    LibassNative.nativeProcessData(nativeHandle, data, offset, length);
  }

  /** Processes one Matroska ASS/SSA sample using Media3 microsecond timestamps. */
  public synchronized void processChunk(
      byte[] data, int offset, int length, long startTimeUs, long durationUs) {
    checkOpen();
    checkRange(data, offset, length);
    checkArgument(durationUs >= 0, "Duration must be non-negative");
    LibassNative.nativeProcessChunk(
        nativeHandle,
        data,
        offset,
        length,
        usToMs(startTimeUs),
        usToMs(durationUs));
  }

  /** Removes all currently buffered subtitle events while retaining headers and fonts. */
  public synchronized void flushEvents() {
    checkOpen();
    LibassNative.nativeFlushEvents(nativeHandle);
    rawImages = Collections.emptyList();
    positionDirty = true;
  }

  /** Sets the output frame size used to position rendered subtitle images. */
  public synchronized void setFrameSize(int width, int height) {
    checkOpen();
    checkArgument(width > 0 && height > 0, "Frame size must be positive");
    checkArgument((long) width * height <= maximumRenderPixels, "Render pixel limit");
    if (frameSizeSet && frameWidth == width && frameHeight == height) return;
    LibassNative.nativeSetFrameSize(nativeHandle, width, height);
    frameWidth = width;
    frameHeight = height;
    frameSizeSet = true;
    rawImages = Collections.emptyList();
    positionDirty = true;
  }

  /**
   * Moves the rendered overlay by a signed fraction of its height, matching
   * the fixed Media3 SubtitlePainter displacement convention. A positive
   * value moves upward; a negative value moves downward. The overlay clips
   * against its viewport. Native ASS script positioning itself is unchanged.
   */
  public synchronized void setBottomPositionFraction(float fraction) {
    checkOpen();
    checkArgument(Float.isFinite(fraction) && fraction >= -1f && fraction <= 1f,
        "Bottom position must be finite and between -1 and 1");
    if (bottomPositionFraction != fraction) {
      bottomPositionFraction = fraction;
      positionDirty = true;
    }
  }

  /** Sets the video storage size used for ASS script resolution scaling. */
  public synchronized void setStorageSize(int width, int height) {
    checkOpen();
    checkArgument(width > 0 && height > 0, "Storage size must be positive");
    LibassNative.nativeSetStorageSize(nativeHandle, width, height);
  }

  /** Sets the libass font scale. */
  public synchronized void setFontScale(float scale) {
    checkOpen();
    checkArgument(Float.isFinite(scale) && scale > 0, "Font scale must be finite and positive");
    LibassNative.nativeSetFontScale(nativeHandle, scale);
  }

  /** Sets libass glyph-count and bitmap-cache limits. Zero uses libass defaults. */
  public synchronized void setCacheLimits(
      int maximumGlyphCount, int maximumBitmapMegabytes) {
    checkOpen();
    checkArgument(
        maximumGlyphCount >= 0 && maximumBitmapMegabytes >= 0,
        "Cache limits must be non-negative");
    LibassNative.nativeSetCacheLimits(
        nativeHandle, maximumGlyphCount, maximumBitmapMegabytes);
  }

  /** Renders this track at a Media3 microsecond playback position. */
  public synchronized LibassFrame renderFrame(long positionUs) {
    checkOpen();
    checkState(frameSizeSet, "Frame size must be set before rendering");
    LibassFrame nativeFrame =
        LibassNative.nativeRenderFrame(nativeHandle, usToMs(Math.max(0, positionUs)));
    if (nativeFrame.changed) rawImages = nativeFrame.images;
    if (!nativeFrame.changed && !positionDirty) return nativeFrame;
    positionDirty = false;
    int dy = -(int) (frameHeight * bottomPositionFraction);
    List<LibassImage> shifted = new ArrayList<>(rawImages.size());
    for (LibassImage image : rawImages) {
      long y = (long) image.y + dy;
      // Omit fully clipped images; partially visible textures retain their
      // original bitmap and the GL viewport clips them at draw time.
      if ((long) y + image.height <= 0 || y >= frameHeight) continue;
      shifted.add(image.withY((int) y));
    }
    return new LibassFrame(1, shifted.toArray(new LibassImage[0]));
  }

  /** Releases all native track, renderer, font and library resources. */
  @Override
  public synchronized void close() {
    if (nativeHandle == 0) {
      return;
    }
    LibassNative.nativeRelease(nativeHandle);
    nativeHandle = 0;
    totalFontBytes = 0;
    frameSizeSet = false;
    rawImages = Collections.emptyList();
    positionDirty = false;
    frameWidth = frameHeight = 0;
  }

  // Exact fixed Media3 Util.usToMs semantics without initializing Android
  // framework utilities in the desktop JVM/JNI contract.
  private static long usToMs(long timeUs) {
    return timeUs == Long.MIN_VALUE || timeUs == Long.MIN_VALUE + 1
        ? timeUs : timeUs / 1000;
  }

  private static void checkArgument(boolean condition) {
    if (!condition) throw new IllegalArgumentException();
  }

  private static void checkArgument(boolean condition, String message) {
    if (!condition) throw new IllegalArgumentException(message);
  }

  private static void checkState(boolean condition, String message) {
    if (!condition) throw new IllegalStateException(message);
  }

  private void checkOpen() {
    checkState(nativeHandle != 0, "LibassTrack is closed");
  }

  private static void checkRange(byte[] data, int offset, int length) {
    checkArgument(offset >= 0 && length >= 0 && offset <= data.length - length);
  }
}
