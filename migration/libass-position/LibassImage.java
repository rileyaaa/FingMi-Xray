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

import java.util.Arrays;

/** One alpha bitmap returned by libass, positioned in the configured subtitle frame. */
/* package */ final class LibassImage {

  /** Image contains a character fill. */
  public static final int TYPE_CHARACTER = 0;

  /** Image contains a character outline. */
  public static final int TYPE_OUTLINE = 1;

  /** Image contains a character shadow. */
  public static final int TYPE_SHADOW = 2;

  public final int x;
  public final int y;
  public final int width;
  public final int height;

  /** libass RGBA color. The low byte stores inverted alpha. */
  public final int color;

  public final int type;

  private final byte[] bitmap;

  /* package */ LibassImage(
      int x, int y, int width, int height, int color, int type, byte[] bitmap) {
    this.x = x;
    this.y = y;
    this.width = width;
    this.height = height;
    this.color = color;
    this.type = type;
    this.bitmap = bitmap;
  }

  /* package */ LibassImage withY(int y) {
    return y == this.y ? this : new LibassImage(x, y, width, height, color, type, bitmap);
  }

  /** Returns a copy of the tightly packed {@code width * height} alpha bitmap. */
  public byte[] getBitmap() {
    return Arrays.copyOf(bitmap, bitmap.length);
  }

  /* package */ byte[] getBitmapInternal() {
    return bitmap;
  }
}
