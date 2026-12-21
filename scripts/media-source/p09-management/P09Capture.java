package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.function.Supplier;

/** Called only by the exact existing WholeProof scope, with its stock-owned fullscreen witness. */
final class P09Capture {
    record Anchor(int window,Rect bounds) {}
    private static final String STOCK="com.fongmi.android.tv";
    private static boolean same(AccessibilityNodeInfo root,UiAutomation ui,int id){
        AccessibilityNodeInfo current=ui.getRootInActiveWindow();
        return current!=null&&id==current.getWindowId()&&root.equals(current)&&STOCK.contentEquals(current.getPackageName());
    }
    static String read(UiAutomation ui,Supplier<Anchor> proof) {
        Anchor start=proof.get();
        AccessibilityNodeInfo root=ui.getRootInActiveWindow();
        if(start==null||root==null||!same(root,ui,start.window()))return "P09_MGMT_PIXEL_SURFACE";
        Bitmap raw=ui.takeScreenshot();
        if(raw==null)return "P09_MGMT_PIXEL_SURFACE";
        Bitmap img=null;
        try {
            if(!start.equals(proof.get())||!same(root,ui,start.window()))return "P09_MGMT_PIXEL_OWNER";
            Rect r=start.bounds();
            int w=Math.min(r.width(),r.height()*16/9),h=w*9/16;
            if(w<320||h<180||r.left<0||r.top<0||r.right>raw.getWidth()||r.bottom>raw.getHeight()
                    ||raw.getWidth()>4096||raw.getHeight()>4096)return "P09_MGMT_PIXEL_GEOMETRY";
            int x0=r.centerX()-w/2,y0=r.centerY()-h/2;
            img=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
            if(img==null)return "P09_MGMT_PIXEL_SURFACE";
            final Bitmap canvas=img;
            var status=P09Optics.assess((x,y)->canvas.getPixel(x0+x*w/P09Optics.W,y0+y*h/P09Optics.H));
            if(!start.equals(proof.get())||!same(root,ui,start.window()))return "P09_MGMT_PIXEL_OWNER";
            if(status.sample()==null)return "P09_MGMT_PIXEL_"+status.refusal().name();
            var sample=status.sample();
            return "P09_MGMT_PIXEL_"+sample.second()+"_"+sample.kind().name();
        }finally{if(img!=null&&img!=raw)img.recycle();raw.recycle();}
    }
    private P09Capture(){}
}
