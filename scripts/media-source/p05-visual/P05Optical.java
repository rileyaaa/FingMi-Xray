package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.SystemClock;
import java.util.function.IntBinaryOperator;
import java.util.function.Supplier;

final class P05Optical {
    private P05Optical() {}
    record Region(Object root,Rect player) {}

    static String phase(IntBinaryOperator pixels,int screenW,int screenH,int x,int y,int right,int bottom){
        if(pixels==null || screenW<160 || screenH<90 || screenW>4096 || screenH>4096 ||
           x<0 || y<0 || right>screenW || bottom>screenH || right-x<160 || bottom-y<90)
            return FrameGrid.NONE;
        int ow=right-x,oh=bottom-y;
        int w=Math.min(ow,oh*16/9),h=Math.min(oh,ow*9/16);
        if(w<160||h<90)return FrameGrid.NONE;
        int l=x+(ow-w)/2,t=y+(oh-h)/2;
        return FrameGrid.phase((px,py)->pixels.applyAsInt(l+px*w/160,t+py*h/90),160,90);
    }

    static String sample(UiAutomation ui,Supplier<Region> census) throws InterruptedException {
        return P05Pair.run(new P05Pair.View(){
            @Override public Object owner(){return census.get();}
            @Override public P05Pair.Frame capture(Object seen) {
                Region owner=(Region)seen;
                long first=SystemClock.elapsedRealtime();
                Bitmap screen=ui.takeScreenshot();
                if(screen==null)return new P05Pair.Frame(P05Pair.CAPTURE,first,SystemClock.elapsedRealtime());
                try{
                    if(!owner.equals(census.get()))return new P05Pair.Frame(P05Pair.OWNER,first,SystemClock.elapsedRealtime());
                    if(screen.getWidth()>4096 || screen.getHeight()>4096)
                        return new P05Pair.Frame(P05Pair.CAPTURE,first,SystemClock.elapsedRealtime());
                    Bitmap pic=screen.getConfig()==Bitmap.Config.HARDWARE?screen.copy(Bitmap.Config.ARGB_8888,false):screen;
                    if(pic==null)return new P05Pair.Frame(P05Pair.CAPTURE,first,SystemClock.elapsedRealtime());
                    try{
                        Rect b=owner.player();
                        String code=phase(pic::getPixel,pic.getWidth(),pic.getHeight(),b.left,b.top,b.right,b.bottom);
                        if(!owner.equals(census.get()))code=P05Pair.OWNER;
                        return new P05Pair.Frame(code,first,SystemClock.elapsedRealtime());
                    }finally{if(pic!=screen)pic.recycle();}
                }finally{screen.recycle();}
            }
            @Override public void pause(long millis) throws InterruptedException {Thread.sleep(millis);}
        },SystemClock::elapsedRealtime);
    }
}
