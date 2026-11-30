// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;
import android.graphics.Canvas;
import android.graphics.RectF;
import android.net.Uri;
import androidx.media3.datasource.DataSpec;
import java.io.File;
import java.lang.reflect.Field;

public final class MenuCanvasContract {
  private static int checks;
  private static void check(boolean ok,String why){checks++;if(!ok)throw new AssertionError(why);}
  public static void main(String[] args) throws Exception {
    File disc=new File(args[0]).getCanonicalFile();
    HdmvNavigationDataSource source=new HdmvNavigationDataSource(disc,(o,e)->{});
    HdmvNavigationDataSource other=new HdmvNavigationDataSource(disc,(o,e)->{});
    source.open(new DataSpec(Uri.fromFile(disc),0,-1));other.open(new DataSpec(Uri.fromFile(disc),0,-1));
    try {
      // Inject only synthetic pixels into a real JNI-owned session for this
      // drawing contract. Production uses pollMenuFrame; never this reflection.
      Field f=HdmvNavigationDataSource.class.getDeclaredField("session");f.setAccessible(true);
      HdmvNavigationSession s=(HdmvNavigationSession)f.get(source);
      HdmvMenuFrame frame=MenuFrameContract.synthetic(s,new int[]{2,1,2,1,0xffeb8080,0x80108080});
      HdmvMenuCanvas painter=new HdmvMenuCanvas();Canvas canvas=new Canvas();RectF view=new RectF(100,50,300,150);
      check(!painter.draw(canvas,view,10,5,other,frame,HdmvMenuFrame.Matrix.BT709),"foreign owner rejected");
      check(canvas.calls==0,"no foreign draw");
      check(painter.draw(canvas,view,10,5,source,frame,HdmvMenuFrame.Matrix.BT709),"submitted exact pixels");
      check(canvas.destination.left==140 && canvas.destination.top==70 && canvas.destination.right==180
          && canvas.destination.bottom==90,"video viewport mapping");
      check(canvas.bitmap.pixels[0]==0xffffffff && canvas.bitmap.pixels[1]==0x80000000,"actual color and alpha");
      var bitmap=canvas.bitmap;
      check(painter.draw(canvas,view,10,5,source,frame,HdmvMenuFrame.Matrix.BT709) && canvas.bitmap==bitmap,"reuse frame bitmap");
      try {painter.draw(canvas,view,3,5,source,frame,HdmvMenuFrame.Matrix.BT709);throw new AssertionError("invalid geometry accepted");}
      catch(IllegalArgumentException expected){checks++;}
      HdmvMenuFrame clear=MenuFrameContract.synthetic(s,new int[]{0,0,0,0});
      check(!painter.draw(canvas,view,10,5,source,frame,HdmvMenuFrame.Matrix.BT709),"superseded same-source frame not drawn");
      check(!painter.draw(canvas,view,10,5,source,clear,HdmvMenuFrame.Matrix.BT709),"clear not a visible menu");
      source.cancel();check(!painter.draw(canvas,view,10,5,source,frame,HdmvMenuFrame.Matrix.BT709),"retired frame not drawn");
      check(canvas.calls==2,"exact draw count");
    } finally {source.close();other.close();}
    System.out.println("PASS_HDMV_MENU_CANVAS_CONTRACT checks="+checks+" RECORDING_API_FIXTURE_NOT_ANDROID_DISPLAY");
  }
}
