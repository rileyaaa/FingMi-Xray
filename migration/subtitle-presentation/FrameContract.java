/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

public final class FrameContract {
  private static int checks;
  private static void check(boolean ok) {
    if (!ok) throw new AssertionError("frame check " + checks);
    checks++;
  }
  private static LibassImage image(int x, int y, int w, int h, int rgba, int... a) {
    byte[] bytes = new byte[a.length];
    for (int i = 0; i < a.length; i++) bytes[i] = (byte) a[i];
    return new LibassImage(x, y, w, h, rgba, LibassImage.TYPE_CHARACTER, bytes);
  }
  private static LibassFrame frame(LibassImage... images) { return new LibassFrame(1, images); }
  public static void main(String[] args) {
    LibassFramePresenter p = new LibassFramePresenter(100), s = new LibassFramePresenter(100);
    LibassFrame same = new LibassFrame(0, null);
    check(p.update(same, 8, 8) == null);
    LibassFramePresenter.Raster a = p.update(frame(image(-1, 1, 2, 1, 0xff000000, 255, 128)), 8, 8);
    check(a.left == 0 && a.top == 1 && a.width == 1 && a.height == 1);
    check(a.copyArgb()[0] == 0x80ff0000);
    int[] copy = a.copyArgb(); copy[0] = 0; check(a.copyArgb()[0] == 0x80ff0000);
    check(p.update(same, 8, 8) == a);
    LibassFramePresenter.Raster b = s.update(frame(image(2, 2, 1, 1, 0x0000ff00, 255)), 8, 8);
    check(b.copyArgb()[0] == 0xff0000ff); check(p.update(same, 8, 8) == a);
    check(p.update(frame(), 8, 8).width == 0); check(p.update(same, 8, 8) != null);
    check(s.update(same, 8, 8) == b); check(p.update(null, 8, 8) == null);
    check(p.update(same, 8, 8) == null); check(s.update(same, 7, 8) == null);
    check(s.update(same, 8, 8) == null);
    check(p.update(frame(image(100, 100, 1, 1, 0, 255)), 8, 8).width == 0);
    check(p.update(frame(image(1, 1, 1, 1, 0xffffffFF, 255)), 8, 8).copyArgb()[0] == 0);
    check(p.update(frame(image(0, 0, 1, 1, 0x00ff0080, 255)), 8, 8).copyArgb()[0] == 0x7f00ff00);
    check(p.update(frame(image(0, 0, 1, 1, 0xff000000, 255),
        image(0, 0, 1, 1, 0x0000ff00, 128)), 8, 8).copyArgb()[0] == 0xff7f0080);
    check(p.update(frame(image(0, 0, 1, 1, 0x0000ff00, 128),
        image(0, 0, 1, 1, 0xff000000, 255)), 8, 8).copyArgb()[0] == 0xffff0000);
    check(p.update(frame(image(Integer.MAX_VALUE, Integer.MAX_VALUE, 1, 1, 0, 255)), 8, 8).width == 0);
    check(p.update(frame(image(Integer.MIN_VALUE, Integer.MIN_VALUE, 1, 1, 0, 255)), 8, 8).width == 0);
    check(p.update(frame(image(0, 0, 2, 2, 0, 255)), 8, 8) == null);
    check(p.update(same, 8, 8) == null);
    check(p.update(frame(image(0, 0, 1, 1, 0, 255)), 11, 10) == null);
    check(p.update(frame(), 0, 8) == null);
    check(p.update(frame(), 8, 8) != null); p.clear(); check(p.update(same, 8, 8) == null);
    check(LibassFramePresenter.over(0x800000ff, 0xff0000, 128) == 0xc0aa0055);
    System.out.println("PASS_LIBASS_FRAME_PRESENTATION_CONTRACT " + checks);
  }
}
