// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import java.io.File;
import java.io.IOException;

public final class MenuFrameContract {
  private static int checks;
  private static void check(boolean ok, String why) { checks++; if (!ok) throw new AssertionError(why); }
  public static void main(String[] args) throws Exception {
    File disc = new File(args[0]).getCanonicalFile();
    try (HdmvNavigationSession s = new HdmvNavigationSession(disc);
         HdmvNavigationSession other = new HdmvNavigationSession(disc)) {
      s.updateSourceClock(90000);
      check(s.pollMenuFrame(90000) == null, "actual NOP disc cannot invent a menu frame");
      check(!s.sendPointer(90000, 0, 0, true), "no button on actual NOP disc");
      try { s.updateSourceClock(1L<<33); throw new AssertionError("clock wrap not explicit"); }
      catch (IllegalArgumentException expected) { checks++; }
      int[] raw={0,0,4,1,0xffeb8080,0x80108080,0x0050ffff,0xff5180f0};
      HdmvMenuFrame frame=synthetic(s,raw);raw[4]=0;
      check(frame.belongsTo(s) && !frame.belongsTo(other),"exact source owner");
      check(frame.hasVisiblePixels(),"actual alpha content");
      for (HdmvMenuFrame.Matrix m:HdmvMenuFrame.Matrix.values()) {
        int[] rgb=frame.toArgb(m);
        check(rgb[0]==0xffffffff && rgb[1]==0x80000000 && rgb[2]==0,"matrix white black alpha");
        check((rgb[3]>>>24)==255 && (rgb[3]&255)==255,"matrix chroma");
      }
      HdmvMenuFrame empty=synthetic(s,new int[]{0,0,0,0});
      check(!frame.belongsTo(s) && empty.belongsTo(s),"newer frame retires old same-session frame");
      check(!empty.hasVisiblePixels() && empty.toArgb(HdmvMenuFrame.Matrix.BT709).length==0,"clear frame");
      try { new HdmvMenuFrame(s,new int[]{0,0,2,2,1}); throw new AssertionError("malformed frame"); }
      catch (IllegalArgumentException expected) { checks++; }
      // Explicit close, then reject queued frames/late commands. Avoid try-with-resources lint.
      retired(s);
      check(!empty.belongsTo(s),"retired frame never current");
      try { s.pollMenuFrame(0); throw new AssertionError("retired native owner"); }
      catch (IOException expected) { check(expected.getMessage().contains("CLOSED"),"retired native poll"); }
    }
    System.out.println("PASS_HDMV_MENU_FRAME_CONTRACT checks="+checks+" ACTUAL_NOP_JNI_AND_SYNTHETIC_PIXELS_NOT_ANDROID");
  }
  @SuppressWarnings("unchecked")
  static HdmvMenuFrame synthetic(HdmvNavigationSession session, int[] raw) throws Exception {
    HdmvMenuFrame frame = new HdmvMenuFrame(session, raw);
    java.lang.reflect.Field f=HdmvNavigationSession.class.getDeclaredField("latestMenuFrame");
    f.setAccessible(true);
    ((java.util.concurrent.atomic.AtomicReference<HdmvMenuFrame>)f.get(session)).set(frame);
    return frame;
  }
  private static void retired(HdmvNavigationSession session) { session.close(); }
}
