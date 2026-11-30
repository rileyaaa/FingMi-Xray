// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

/** Immutable interactive graphics frame. Native pixels retain the disc Y/Cr/Cb matrix. */
public final class HdmvMenuFrame {
  public enum Matrix { BT601, BT709 }
  public final int x, y, width, height;
  private final int[] pixels;
  private final HdmvNavigationSession owner;
  HdmvMenuFrame(HdmvNavigationSession owner, int[] raw) {
    this.owner = java.util.Objects.requireNonNull(owner);
    if (raw.length < 4 || raw[0] < 0 || raw[1] < 0 || raw[2] < 0 || raw[3] < 0
        || (long) raw[2] * raw[3] != raw.length - 4 || raw.length - 4 > 1920 * 1080
        || (raw[2] == 0) != (raw[3] == 0)) throw new IllegalArgumentException("invalid IG frame");
    x=raw[0]; y=raw[1]; width=raw[2]; height=raw[3];
    pixels=raw.clone();
  }
  boolean belongsTo(HdmvNavigationSession session) { return owner == session && owner.isCurrentMenuFrame(this); }
  public boolean hasVisiblePixels() {
    for (int i=4; i<pixels.length; i++) if ((pixels[i] >>> 24) != 0) return true;
    return false;
  }
  /** Straight-alpha matrix-converted RGB channel values for Bitmap.setPixels; explicit limited-range matrix. */
  public int[] toArgb(Matrix matrix) {
    if (matrix == null) throw new NullPointerException("matrix");
    final double kr = matrix == Matrix.BT601 ? .299 : .2126;
    final double kb = matrix == Matrix.BT601 ? .114 : .0722;
    final double kg = 1 - kr - kb;
    int[] out = new int[pixels.length-4];
    for (int i=0; i<out.length; i++) {
      int value=pixels[i+4], a=value>>>24;
      if (a==0) continue;
      double l=((value>>>16 & 255)-16)*255.0/219;
      double cr=((value>>>8 & 255)-128)*255.0/224;
      double cb=((value & 255)-128)*255.0/224;
      int r=channel(l+2*(1-kr)*cr), b=channel(l+2*(1-kb)*cb);
      int g=channel(l-2*kr*(1-kr)/kg*cr-2*kb*(1-kb)/kg*cb);
      out[i]=(a<<24)|(r<<16)|(g<<8)|b;
    }
    return out;
  }
  private static int channel(double value) { return (int)Math.max(0,Math.min(255,Math.round(value))); }
}
