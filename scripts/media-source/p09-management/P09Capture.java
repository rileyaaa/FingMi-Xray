package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.function.Supplier;

/** Read-only P09 self-target companion with its stock-owned fullscreen witness. */
final class P09Capture {
    record Anchor(int window,Rect bounds) {}
    private record Exposure(String label,long open,long close) {
        boolean captured(){return open>0&&close>=open&&close-open<=2100&&
            label.matches("P09_MGMT_PIXEL_(0|[1-9][0-9]{0,2})_(CLEAR|FULL|ONE|TOP_OFF)");}
        String wire(){return label+","+open+","+close;}
    }
    private static Exposure refuse(String reason){return new Exposure(reason,-1,-1);}
    private static final String STOCK="com.fongmi.android.tv";
    private static boolean same(AccessibilityNodeInfo root,UiAutomation ui,int id){
        AccessibilityNodeInfo current=ui.getRootInActiveWindow();
        return current!=null&&id==current.getWindowId()&&root.equals(current)&&STOCK.contentEquals(current.getPackageName());
    }
    static String read(UiAutomation ui,Supplier<Anchor> proof) {
        Anchor start=proof.get();
        AccessibilityNodeInfo root=ui.getRootInActiveWindow();
        if(start==null||root==null||!same(root,ui,start.window()))return "P09_MGMT_PIXEL_SURFACE";
        return expose(ui,proof,start,root,0,0).label();
    }
    // Both shutters use the same verified accessibility connection and
    // foreground root. Pictures never outlive this process or leave Android.
    static String pair(UiAutomation ui,Supplier<Anchor> proof) {
        return pair(ui,proof,0,0);
    }
    static String pair(UiAutomation ui,Supplier<Anchor> proof,long lo,long hi) {
        long ready=SystemClock.elapsedRealtime();
        boolean timed=lo!=0||hi!=0;
        if(timed&&(lo<=0||hi-lo<250||hi-lo>600||ready>hi||lo-ready>2800))
            return "P09_MGMT_PIXEL_SLOT";
        Anchor start=proof.get();
        AccessibilityNodeInfo root=ui.getRootInActiveWindow();
        if(start==null||root==null||!same(root,ui,start.window()))return "P09_MGMT_PIXEL_SURFACE";
        if(timed){
            long left=lo-SystemClock.elapsedRealtime();
            if(left>0)SystemClock.sleep(left);
        }
        var first=expose(ui,proof,start,root,lo,hi);
        if(!first.captured())return first.open()>0?"P09_MGMT_PIXEL_PAIR_TIME":first.label();
        long lag=SystemClock.elapsedRealtime()-first.close();
        if(lag>2100||lag<0)return "P09_MGMT_PIXEL_PAIR_TIME";
        if(lag<1050)SystemClock.sleep(1050-lag);
        if(!start.equals(proof.get())||!same(root,ui,start.window()))return "P09_MGMT_PIXEL_OWNER";
        var after=expose(ui,proof,start,root,0,0);
        if(!after.captured())return after.open()>0?"P09_MGMT_PIXEL_PAIR_TIME":after.label();
        long gap=after.open()-first.close();
        if(gap<400||gap>3000||after.close()-first.open()>4200)return "P09_MGMT_PIXEL_PAIR_TIME";
        return "P09_MGMT_PAIR;"+first.wire()+";"+after.wire();
    }
    private static Exposure expose(UiAutomation ui,Supplier<Anchor> proof,Anchor start,AccessibilityNodeInfo root,
                                   long lo,long hi) {
        if(!start.equals(proof.get())||!same(root,ui,start.window()))return refuse("P09_MGMT_PIXEL_OWNER");
        long begin=SystemClock.elapsedRealtime();
        if(lo!=0&&(begin<lo||begin>hi))return refuse("P09_MGMT_PIXEL_SLOT");
        Bitmap raw=ui.takeScreenshot();
        long end=SystemClock.elapsedRealtime();
        if(raw==null)return refuse("P09_MGMT_PIXEL_SURFACE");
        Bitmap img=null;
        try {
            if(!start.equals(proof.get())||!same(root,ui,start.window()))return refuse("P09_MGMT_PIXEL_OWNER");
            Rect r=start.bounds();
            int w=Math.min(r.width(),r.height()*16/9),h=w*9/16;
            if(w<320||h<180||r.left<0||r.top<0||r.right>raw.getWidth()||r.bottom>raw.getHeight()
                    ||raw.getWidth()>4096||raw.getHeight()>4096)return refuse("P09_MGMT_PIXEL_GEOMETRY");
            int x0=r.centerX()-w/2,y0=r.centerY()-h/2;
            img=raw.getConfig()==Bitmap.Config.HARDWARE?raw.copy(Bitmap.Config.ARGB_8888,false):raw;
            if(img==null)return refuse("P09_MGMT_PIXEL_SURFACE");
            final Bitmap canvas=img;
            var status=P09Optics.assess((x,y)->canvas.getPixel(x0+x*w/P09Optics.W,y0+y*h/P09Optics.H));
            if(!start.equals(proof.get())||!same(root,ui,start.window()))return refuse("P09_MGMT_PIXEL_OWNER");
            if(status.sample()==null)return refuse("P09_MGMT_PIXEL_"+status.refusal().name());
            var sample=status.sample();
            return new Exposure("P09_MGMT_PIXEL_"+sample.second()+"_"+sample.kind().name(),begin,end);
        }finally{if(img!=null&&img!=raw)img.recycle();raw.recycle();}
    }
    private P09Capture(){}
}
