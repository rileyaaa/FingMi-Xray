// SPDX-License-Identifier: GPL-3.0-only
package android.graphics;
public final class Paint {
  public static final int FILTER_BITMAP_FLAG=2;
  public Paint(int flags) { if(flags!=FILTER_BITMAP_FLAG)throw new AssertionError("paint flags"); }
}
