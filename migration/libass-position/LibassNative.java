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


/* package */ final class LibassNative {

  public static native long nativeCreate(
      String fontConfig,
      String fontsDirectory,
      String defaultFontFamily);

  public static native void nativeRelease(long handle);

  public static native void nativeAddFont(long handle, String name, byte[] data);

  public static native void nativeProcessCodecPrivate(
      long handle, byte[] data, int offset, int length);

  public static native void nativeProcessData(long handle, byte[] data, int offset, int length);

  public static native void nativeProcessChunk(
      long handle,
      byte[] data,
      int offset,
      int length,
      long startTimeMs,
      long durationMs);

  public static native void nativeFlushEvents(long handle);

  public static native void nativeSetFrameSize(long handle, int width, int height);

  public static native void nativeSetStorageSize(long handle, int width, int height);

  public static native void nativeSetFontScale(long handle, float scale);

  public static native void nativeSetCacheLimits(
      long handle, int maximumGlyphCount, int maximumBitmapMegabytes);

  public static native LibassFrame nativeRenderFrame(long handle, long timeMs);

  private LibassNative() {}
}
