/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

/** UI tests supply deterministic frames; no JNI is claimed by this fixture. */
public final class LibassViewFrameFixture {
  private LibassViewFrameFixture() {}
  public static LibassFrame visible() {
    return new LibassFrame(1, new LibassImage[] {
        new LibassImage(1, 2, 2, 1, 0xff000000, LibassImage.TYPE_CHARACTER, new byte[] {(byte) 255, (byte) 128})
    });
  }
  public static LibassFrame empty() { return new LibassFrame(1, null); }
  public static LibassFrame unchanged() { return new LibassFrame(0, null); }
  public static LibassPlaybackSession.RenderFrames pair(LibassFrame first, LibassFrame second) {
    return new LibassPlaybackSession.RenderFrames(first, second);
  }
}
