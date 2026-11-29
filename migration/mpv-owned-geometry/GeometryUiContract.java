// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.ui;
import android.view.View;
import android.view.SurfaceView;
import android.widget.FrameLayout;
import androidx.media3.common.Player;
import androidx.media3.common.VideoGeometry;

public final class GeometryUiContract {
  static int checks;
  static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);checks++;}
  public static final class Backend implements Player,VideoGeometry.Output {
    SurfaceView osd;
    Object video;
    VideoGeometry wanted,receipt;
    Runnable wakeup;
    public void setOsdSurfaceView(SurfaceView s){osd=s;}
    public void clearOsdSurfaceView(SurfaceView s){if(osd==s)osd=null;}
    public void setVideoGeometry(Object v,Object s,VideoGeometry g,Runnable w){if(s!=osd)return;video=v;wanted=g;wakeup=w;}
    public boolean isVideoGeometrySubmitted(Object v,Object s,VideoGeometry g){return v==video&&s==osd&&g.equals(wanted)&&g.equals(receipt);}
  }
  public static final class Legacy implements Player {
    SurfaceView osd;
    public void setOsdSurfaceView(SurfaceView s){osd=s;}
    public void clearOsdSurfaceView(SurfaceView s){if(osd==s)osd=null;}
  }
  static boolean layout(SurfaceView s,int x,int y,int w,int h){FrameLayout.LayoutParams p=(FrameLayout.LayoutParams)s.getLayoutParams();return p.leftMargin==x&&p.topMargin==y&&p.width==w&&p.height==h;}
  public static void main(String[] args){
    FrameLayout root=new FrameLayout(null),content=new FrameLayout(null);
    root.layout(0,0,1920,1080);content.layout(320,180,1600,900);
    root.addView(content,new FrameLayout.LayoutParams(1280,720));
    View video=new View(null);content.addView(video,new FrameLayout.LayoutParams(1280,720));
    MpvOsdSurfaceBridge bridge=new MpvOsdSurfaceBridge(root,content);
    Backend a=new Backend(),b=new Backend();bridge.setPlayer(a);SurfaceView osd=a.osd;
    check(osd.getParent()==root&&layout(osd,320,180,1280,720),"legacy rectangle in independent layer");
    VideoGeometry g=VideoGeometry.fromView(1920,1080,320,180,1280,720,2,1,100,-50);
    VideoGeometry h=VideoGeometry.fromView(1920,1080,320,180,1280,720,1.5f,1,0,0);
    bridge.updateGeometry(video,g);check(a.wanted==g&&layout(osd,320,180,1280,720),"pending not full");
    Runnable stale=a.wakeup;a.receipt=g;stale.run();root.drain();
    check(a.osd==osd&&layout(osd,0,0,1920,1080),"confirmed full same OSD");
    bridge.updateGeometry(video,h);check(layout(osd,320,180,1280,720),"new geometry falls back");
    stale.run();root.drain();check(layout(osd,320,180,1280,720),"old callback not receipt");
    a.receipt=h;a.wakeup.run();root.drain();check(layout(osd,0,0,1920,1080),"new receipt full");
    a.receipt=null;a.wakeup.run();root.drain();check(layout(osd,320,180,1280,720),"lost receipt falls back");
    bridge.setPlayer(b);check(a.osd==null&&a.wanted==null&&osd.getParent()==null&&b.osd!=osd,"retire old binding");
    bridge.updateGeometry(video,g);stale.run();root.drain();check(layout(b.osd,320,180,1280,720),"old callback checks current binding");
    b.receipt=g;b.wakeup.run();root.drain();check(layout(b.osd,0,0,1920,1080),"new binding full");
    bridge.clearGeometry();check(b.wanted==null&&layout(b.osd,320,180,1280,720),"exit clears and restores");
    Legacy legacy=new Legacy();bridge.setPlayer(legacy);check(legacy.osd.getParent()==content&&!bridge.canDelegate(video),"legacy parent unchanged");
    bridge.setPlayer(null);check(legacy.osd==null&&root.getChildCount()==1,"clear removes OSD");
    System.out.println("PASS_OWNED_GEOMETRY_UI checks="+checks);
  }
}
